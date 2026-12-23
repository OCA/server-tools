# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests.common import tagged
from odoo.tools import SQL, sql

from .common import Common, environment


# Use post_install to get all models loaded more info: odoo/odoo#13458
@tagged("post_install", "-at_install")
class TestCleanupPurgeLineTable(Common):
    @staticmethod
    def _cleanup_table(table_name):
        with environment() as env:
            env.cr.execute(SQL("DROP TABLE IF EXISTS %s", SQL.identifier(table_name)))

    def _create_fixture_table(self, env, table_name):
        env.cr.execute(SQL("CREATE TABLE %s (test int)", SQL.identifier(table_name)))
        self.addCleanup(self._cleanup_table, table_name)

    def _purge_fixture_table(self, env, table_name, found=None):
        wizard_model = env["cleanup.purge.wizard.table"]
        if found is None:
            found = wizard_model.find()
        lines = [line for line in found if line[2]["name"] == table_name]
        self.assertEqual(len(lines), 1, "The fixture table should be found by find()")
        # Supplying explicit lines avoids the all-orphans default_get().
        wizard = wizard_model.create({"purge_line_ids": lines})
        self.assertEqual(wizard.purge_line_ids.mapped("name"), [table_name])
        wizard.purge_all()

    def test_empty_table(self):
        with environment() as env:
            self._create_fixture_table(env, "database_cleanup_test")
            self._create_fixture_table(env, "database_cleanup_test_unrelated")
            self._purge_fixture_table(env, "database_cleanup_test")
            self.assertFalse(sql.table_exists(env.cr, "database_cleanup_test"))
            self.assertTrue(sql.table_exists(env.cr, "database_cleanup_test_unrelated"))

    def test_blacklist(self):
        """A table mentioned in the blacklist is not purged"""
        with environment() as env:
            if not sql.table_exists(env.cr, "endpoint_route"):
                self._create_fixture_table(env, "endpoint_route")
            self._create_fixture_table(env, "database_cleanup_test_blacklist")
            found = env["cleanup.purge.wizard.table"].find()
            self.assertNotIn("endpoint_route", [line[2]["name"] for line in found])
            self._purge_fixture_table(
                env, "database_cleanup_test_blacklist", found=found
            )
            self.assertFalse(
                sql.table_exists(env.cr, "database_cleanup_test_blacklist")
            )
            self.assertTrue(sql.table_exists(env.cr, "endpoint_route"))
