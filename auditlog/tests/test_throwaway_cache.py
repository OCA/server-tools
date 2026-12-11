# Copyright 2026 360ERP (<https://www.360erp.com>)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import common
from odoo.tools import SQL

from ..models.auditlog_rule import ThrowAwayCache


class TestThrowAwayCache(common.TransactionCase):
    """The transaction is left intact by a ``ThrowAwayCache``.

    Environments keep the containers of the transaction they first see in
    cached properties (``env._protected``, ``env._field_dirty``), and are
    reused for the same user and context. The tests that create an environment
    within the ``ThrowAwayCache`` use a context key of their own, so that this
    environment is a new one.
    """

    def test_protected_fields_are_restored(self):
        """The fields protected by an ongoing create/write stay protected."""
        industry = self.env["res.partner.industry"].create(
            {"name": "Throwaway", "full_name": "Throwaway cache"}
        )
        field = industry._fields["full_name"]
        with self.env.protecting([field], industry):
            with ThrowAwayCache(self.env):
                self.assertFalse(self.env.is_protected(field, industry))
            self.assertTrue(self.env.is_protected(field, industry))

    def test_dirty_fields_in_and_after_block(self):
        """Envs made before and in the block see the dirty fields in place."""
        partner = self.env["res.partner"].create({"name": "Before"})
        old_env_partner = partner.with_context(throwaway_test="old")
        old_env_partner.flush_recordset()
        partner.name = "Pending"
        name_field = partner._fields["name"]
        # Without a pending write the test would pass on broken code
        self.assertIn(partner.id, self.env.transaction.field_dirty.get(name_field, ()))
        with ThrowAwayCache(self.env):
            # The flush in the search must not look for "Pending" in the
            # throwaway cache
            old_env_partner.search([("name", "=", "Pending")])
            new_env_partner = partner.with_context(throwaway_test="new")
            new_env_partner.flush_recordset()
        self.env.flush_all()
        # The write must mark the field dirty where the next flush looks
        new_env_partner.name = "After"
        self.env.flush_all()
        self.assertEqual(
            self.env.execute_query(
                SQL("SELECT name FROM res_partner WHERE id = %s", partner.id)
            ),
            [("After",)],
        )
