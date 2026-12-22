# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


class TestAuditlogRuleAccess(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.auditlog_manager = new_test_user(
            cls.env,
            login="auditlog_manager",
            groups="base.group_user,auditlog.group_auditlog_manager",
        )

    def test_manager_manages_rule_lifecycle(self):
        """An auditlog manager without admin rights can confirm, reset and
        delete a rule, including the "View logs" action it creates."""
        rule = (
            self.env["auditlog.rule"]
            .with_user(self.auditlog_manager)
            .create(
                {
                    "name": "Test access rule",
                    "model_id": self.env.ref("base.model_res_partner_category").id,
                    "log_write": True,
                }
            )
        )
        rule.set_to_confirmed()
        action = rule.sudo().action_id
        self.assertTrue(action)
        rule.set_to_draft()
        self.assertEqual(rule.state, "draft")
        self.assertFalse(action.exists())
        rule.set_to_confirmed()
        action = rule.sudo().action_id
        rule.unlink()
        self.assertFalse(action.exists())
