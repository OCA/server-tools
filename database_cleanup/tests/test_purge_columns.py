# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo.tests.common import tagged
from odoo.tools import sql

from .common import Common, environment


# Use post_install to get all models loaded more info: odoo/odoo#13458
@tagged("post_install", "-at_install")
class TestCleanupPurgeLineColumn(Common):
    @staticmethod
    def _cleanup_columns():
        with environment() as env:
            env.cr.execute(
                "ALTER TABLE res_partner "
                "DROP COLUMN IF EXISTS database_cleanup_test, "
                "DROP COLUMN IF EXISTS database_cleanup_test_unrelated"
            )

    def test_empty_column(self):
        with environment() as env:
            env.cr.execute(
                "ALTER TABLE res_partner "
                "ADD COLUMN database_cleanup_test int, "
                "ADD COLUMN database_cleanup_test_unrelated int"
            )
            # purge() commits DDL, so remove test fixtures even if an assertion fails.
            self.addCleanup(self._cleanup_columns)
            # We need use a model that is not blocked (Avoid use res.users)
            partner_model = env["ir.model"].search(
                [("model", "=", "res.partner")], limit=1
            )
            wizard_model = env["cleanup.purge.wizard.column"]
            result = wizard_model.find()
            found_column_names = [line[2]["name"] for line in result]
            self.assertIn("database_cleanup_test", found_column_names)
            self.assertIn("database_cleanup_test_unrelated", found_column_names)
            # Supplying explicit lines avoids the all-orphans default_get().
            wizard = wizard_model.create(
                {
                    "purge_line_ids": [
                        (
                            0,
                            0,
                            {
                                "model_id": partner_model.id,
                                "name": "database_cleanup_test",
                            },
                        )
                    ]
                }
            )
            self.assertEqual(
                [(line.model_id.id, line.name) for line in wizard.purge_line_ids],
                [(partner_model.id, "database_cleanup_test")],
            )
            wizard.purge_all()
            self.assertFalse(
                sql.column_exists(env.cr, "res_partner", "database_cleanup_test")
            )
            self.assertTrue(
                sql.column_exists(
                    env.cr, "res_partner", "database_cleanup_test_unrelated"
                )
            )
