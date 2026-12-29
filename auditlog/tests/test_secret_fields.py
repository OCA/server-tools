# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo.exceptions import AccessDenied
from odoo.tests import new_test_user, tagged

from ..models.rule import SECRET_NAME_PATTERN
from .common import AuditLogRuleCommon

OLD_SECRET = "Old-Secret-1234"
NEW_SECRET = "New-Secret-5678"


@tagged("-at_install", "post_install")
class TestAuditlogSecretFields(AuditLogRuleCommon):
    """Secrets are never logged, even if the rule does not exclude them"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env,
            login="auditlog_secret",
            groups="base.group_user",
            password=OLD_SECRET,
        )

    def setUp(self):
        super().setUp()
        self.old_lines = self.env["auditlog.log.line"].search([])

    def _subscribe_rule(self, model, log_type, **vals):
        rule = self.create_rule(
            {
                "name": f"testrule for {model}",
                "model_id": self.env["ir.model"]._get_id(model),
                "log_type": log_type,
                **vals,
            }
        )
        rule.subscribe()
        return rule

    def _get_logs(self, record, method):
        return self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.env["ir.model"]._get_id(record._name)),
                ("method", "=", method),
                ("res_id", "=", record.id),
            ]
        )

    def _get_line(self, log, field_name):
        return log.line_ids.filtered(lambda line: line.field_name == field_name)

    def _assert_no_secret(self, *secret_fields):
        """Neither the field nor the text of a secret is in any log line"""
        lines = self.env["auditlog.log.line"].search([]) - self.old_lines
        self.assertFalse(set(secret_fields) & set(lines.mapped("field_name")))
        for line in lines:
            for fname in ("old_value", "new_value", "old_value_text", "new_value_text"):
                self.assertNotIn(OLD_SECRET, line[fname] or "")
                self.assertNotIn(NEW_SECRET, line[fname] or "")

    def _assert_password(self, user, password):
        credential = {"login": user.login, "password": password, "type": "password"}
        try:
            user.with_user(user)._check_credentials(credential, {"interactive": True})
        except AccessDenied:
            self.fail("The user cannot authenticate with the password")

    def test_password_change_fast(self):
        self._subscribe_rule("res.users", "fast")
        self.user.write({"password": NEW_SECRET, "signature": "My signature"})
        log = self._get_logs(self.user, "write")
        self.assertEqual(len(log), 1)
        self.assertIn("My signature", self._get_line(log, "signature").new_value)
        self._assert_no_secret("password")

    def test_password_change_alone_fast(self):
        self._subscribe_rule("res.users", "fast")
        self.user.write({"password": NEW_SECRET})
        self.assertFalse(self._get_logs(self.user, "write"))
        self._assert_password(self.user, NEW_SECRET)

    def test_password_change_by_normal_user_fast(self):
        self._subscribe_rule("res.users", "fast")
        users = self.env["res.users"].with_user(self.user)
        self.assertTrue(users.change_password(OLD_SECRET, NEW_SECRET))
        self._assert_no_secret("password")
        self._assert_password(self.user, NEW_SECRET)

    def test_user_creation_fast(self):
        self._subscribe_rule("res.users", "fast")
        user = self.env["res.users"].create(
            {
                "name": "Created user",
                "login": "auditlog_created",
                "password": NEW_SECRET,
            }
        )
        log = self._get_logs(user, "create")
        self.assertEqual(self._get_line(log, "login").new_value, "auditlog_created")
        self._assert_no_secret("password")
        self._assert_password(user, NEW_SECRET)

    def test_stored_secret_full(self):
        self._subscribe_rule("ir.mail_server", "full", capture_record=True)
        server = self.env["ir.mail_server"].create(
            {
                "name": "Test server",
                "smtp_host": "localhost",
                "smtp_pass": OLD_SECRET,
            }
        )
        server.write({"name": "Renamed server", "smtp_pass": NEW_SECRET})
        self.assertEqual(server.smtp_pass, NEW_SECRET)
        logs = [self._get_logs(server, method) for method in ("create", "write")]
        server.unlink()
        logs.append(self._get_logs(server, "unlink"))
        # Other modules can write on the server again, so there can be several logs
        for log in logs:
            self.assertTrue(self._get_line(log, "name"))
        # mail_environment stores the password in server_env_defaults
        self._assert_no_secret("smtp_pass", "server_env_defaults")

    def test_stored_secret_fast(self):
        self._subscribe_rule("ir.mail_server", "fast")
        server = self.env["ir.mail_server"].create(
            {"name": "Test server", "smtp_host": "localhost", "smtp_pass": OLD_SECRET}
        )
        server.write({"name": "Renamed server", "smtp_pass": NEW_SECRET})
        self.assertEqual(server.smtp_pass, NEW_SECRET)
        self.assertTrue(self._get_logs(server, "create"))
        self.assertTrue(self._get_logs(server, "write"))
        self._assert_no_secret("smtp_pass", "server_env_defaults")

    def test_read(self):
        server = self.env["ir.mail_server"].create(
            {
                "name": "Test server",
                "smtp_host": "localhost",
                "smtp_user": "user",
                "smtp_pass": OLD_SECRET,
            }
        )
        self._subscribe_rule("ir.mail_server", "full", log_read=True)
        values = server.read(["name", "smtp_pass"])
        self.assertEqual(values[0]["smtp_pass"], OLD_SECRET)
        log = self._get_logs(server, "read")
        self.assertEqual(self._get_line(log, "name").old_value, "Test server")
        self._assert_no_secret("smtp_pass")

    def test_secret_names(self):
        for name in ("smtp_pass", "pem_key", "client_key", "credential"):
            self.assertTrue(SECRET_NAME_PATTERN.search(name), name)
        for name in ("credential_identifier", "inalterable_hash", "private_email"):
            self.assertFalse(SECRET_NAME_PATTERN.search(name), name)
