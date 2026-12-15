# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.fields import Command
from odoo.tests.common import tagged
from odoo.tools import sql

from .common import Common, environment


# Use post_install to get all models loaded more info: odoo/odoo#13458
@tagged("post_install", "-at_install")
class TestCleanupPurgeLineTable(Common):
    def test_empty_table(self):
        with environment() as env:
            # create an orphaned table
            env.cr.execute("create table database_cleanup_test (test int)")
            try:
                wizard = env["cleanup.purge.wizard.table"].create({})
                found_tables = wizard.purge_line_ids.mapped("name")
                self.assertIn("database_cleanup_test", found_tables)
                unrelated_lines = wizard.purge_line_ids.filtered(
                    lambda line: line.name != "database_cleanup_test"
                )
                if unrelated_lines:
                    commands = [Command.delete(line.id) for line in unrelated_lines]
                    wizard.write({"purge_line_ids": commands})
                self.assertEqual(
                    wizard.purge_line_ids.mapped("name"),
                    ["database_cleanup_test"],
                )
                wizard.purge_all()
                self.assertFalse(sql.table_exists(env.cr, "database_cleanup_test"))
            finally:
                if sql.table_exists(env.cr, "database_cleanup_test"):
                    env.cr.execute("drop table database_cleanup_test")

    def test_blacklist(self):
        """A table mentioned in the blacklist is not purged"""
        with environment() as env:
            created_endpoint_route = not sql.table_exists(env.cr, "endpoint_route")
            env.cr.execute(
                "create table if not exists database_cleanup_test_blacklist (test int)"
            )
            env.cr.execute("create table if not exists endpoint_route (test int)")
            try:
                wizard = env["cleanup.purge.wizard.table"].create({})
                found_tables = wizard.purge_line_ids.mapped("name")
                self.assertIn("database_cleanup_test_blacklist", found_tables)
                self.assertNotIn("endpoint_route", found_tables)
                unrelated_lines = wizard.purge_line_ids.filtered(
                    lambda line: line.name != "database_cleanup_test_blacklist"
                )
                if unrelated_lines:
                    commands = [Command.delete(line.id) for line in unrelated_lines]
                    wizard.write({"purge_line_ids": commands})
                self.assertEqual(
                    wizard.purge_line_ids.mapped("name"),
                    ["database_cleanup_test_blacklist"],
                )
                wizard.purge_all()
                self.assertFalse(
                    sql.table_exists(env.cr, "database_cleanup_test_blacklist")
                )
                self.assertTrue(sql.table_exists(env.cr, "endpoint_route"))
            finally:
                if sql.table_exists(env.cr, "database_cleanup_test_blacklist"):
                    env.cr.execute("drop table database_cleanup_test_blacklist")
                endpoint_exists = sql.table_exists(env.cr, "endpoint_route")
                if created_endpoint_route and endpoint_exists:
                    env.cr.execute("drop table endpoint_route")
