# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from psycopg2 import ProgrammingError

from odoo.fields import Command
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .common import Common, environment


# Use post_install to get all models loaded more info: odoo/odoo#13458
@tagged("post_install", "-at_install")
class TestCleanupPurgeLineColumn(Common):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with environment() as env:
            # create an orphaned column
            env.cr.execute(
                "alter table res_partner add column database_cleanup_test int"
            )

    def test_empty_column(self):
        with environment() as env:
            # We need use a model that is not blocked (Avoid use res.users)
            partner_model = env["ir.model"].search(
                [("model", "=", "res.partner")], limit=1
            )
            wizard = env["cleanup.purge.wizard.column"].create({})
            result = wizard.find()
            self.assertTrue(result, "find() should return at least one orphaned column")
            found_column_names = [line[2]["name"] for line in result]
            self.assertIn(
                "database_cleanup_test",
                found_column_names,
                "The test orphaned column should be found by find()",
            )
            line_vals = {
                "model_id": partner_model.id,
                "name": "database_cleanup_test",
            }
            wizard.write(
                {"purge_line_ids": [Command.clear(), Command.create(line_vals)]}
            )
            self.assertEqual(
                [(line.model_id.id, line.name) for line in wizard.purge_line_ids],
                [(partner_model.id, "database_cleanup_test")],
            )
            wizard.purge_all()
            # must be removed by the wizard
            with self.assertRaises(ProgrammingError):
                with env.registry.cursor() as cr:
                    with mute_logger("odoo.sql_db"):
                        cr.execute("select database_cleanup_test from res_partner")
