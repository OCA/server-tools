# Copyright 2026 Opener B.V. <https://opener.amsterdam>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


class TestModelAuditlogRule(BaseCommon):
    _test_user_groups = ("base.group_user", "auditlog.group_auditlog_manager")

    def test_model_required(self):
        """Model is required, but not as a field property."""
        model_id = self.env.ref("base.model_res_groups").id
        # Test create
        with (
            self.assertRaisesRegex(
                UserError,
                "No model defined to create line",
            ),
            self.env.cr.savepoint(),
        ):
            self.env["auditlog.rule"].create(
                {
                    "name": "Test rule",
                },
            )
        rule = (
            self.env["auditlog.rule"]
            .sudo()
            .create(
                {
                    "name": "Test rule",
                    "model_id": model_id,
                },
            )
        )
        # Test write
        with (
            self.assertRaisesRegex(
                UserError,
                "'model_id' cannot be empty",
            ),
            self.env.cr.savepoint(),
        ):
            rule.model_id = False


@tagged("post_install", "-at_install")
class TestModelAuditlogRuleRegistry(BaseCommon):
    def test_rule_changes_invalidate_registry(self):
        """Confirming or resetting a rule signals the registry change so
        that other workers reload it on commit."""
        self.assertTrue(self.env.registry.ready)
        rule = (
            self.env["auditlog.rule"]
            .sudo()
            .create(
                {
                    "name": "Test registry rule",
                    "model_id": self.env.ref("base.model_res_partner_category").id,
                    "log_create": True,
                    "log_write": True,
                    "log_unlink": True,
                }
            )
        )
        transaction = self.env.transaction
        counter = transaction._registry_invalidated
        rule.set_to_confirmed()
        self.assertGreater(transaction._registry_invalidated, counter)
        counter = transaction._registry_invalidated
        rule.set_to_draft()
        self.assertGreater(transaction._registry_invalidated, counter)
