# Copyright 2015 Therp BV <https://therp.nl>
# © 2018 Pieter Paulussen <pieter_paulussen@me.com>
# © 2021 Stefan Rijnhart <stefan@opener.amsterdam>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import io

from PIL import Image

from odoo.fields import Command
from odoo.tools import human_size, mute_logger

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

from .common import AuditLogRuleCommon


class AuditlogCommon:
    """Base case with basic log creation tests"""

    # Ensure that test cases that inherit from this class run the methods
    # that it provides.
    allow_inherited_tests_method = True

    def test_LogCreation(self):
        """First test, caching some data."""
        self.groups_rule.set_to_confirmed()
        group = self.env["res.groups"].create({"name": "testgroup1"})
        self.assertEqual(
            self.env["auditlog.log"].search_count(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", group.id),
                ]
            ),
            1,
        )

    def test_LogCreation2(self):
        """Second test, using cached data of the first one."""

        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        testgroup2 = self.env["res.groups"].create({"name": "testgroup2"})
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", testgroup2.id),
                ]
            ).ensure_one()
        )

    def test_LogCreation3(self):
        """Third test, two groups, the latter being the parent of the former.
        Then we remove it right after (with Command.delete) to test the creation
        of a 'write' log with a deleted resource (so with no text
        representation).
        """

        self.groups_rule.set_to_confirmed()
        auditlog_log = self.env["auditlog.log"]
        testgroup3 = self.env["res.groups"].create({"name": "testgroup3"})
        testgroup4 = self.env["res.groups"].create({"name": "testgroup4"})
        testgroup5 = self.env["res.groups"].create(
            {
                "name": "testgroup5",
                "implied_ids": [
                    Command.link(testgroup3.id),
                    Command.link(testgroup4.id),
                ],
            }
        )
        testgroup5.write({"implied_ids": [Command.delete(testgroup3.id)]})
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", testgroup3.id),
                ]
            ).ensure_one()
        )
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", testgroup5.id),
                ]
            ).ensure_one()
        )
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "write"),
                    ("res_id", "=", testgroup5.id),
                ]
            ).ensure_one()
        )

    def test_LogCreation4(self):
        """Fourth test, create several records at once (with create multi
        feature starting from Odoo 12) and check that the same number of logs
        has been generated.
        """

        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        groups_vals = [
            {"name": "testgroup1"},
            {"name": "testgroup3"},
            {"name": "testgroup2"},
        ]
        groups = self.env["res.groups"].create(groups_vals)
        # Ensure that the recordset returns is in the same order
        # than list of vals
        expected_names = ["testgroup1", "testgroup3", "testgroup2"]
        self.assertEqual(groups.mapped("name"), expected_names)

        logs = auditlog_log.search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "create"),
                ("res_id", "in", groups.ids),
            ]
        )
        self.assertEqual(len(logs), len(groups))

    def test_LogCreation5(self):
        """Fifth test, create a record and check that the same number of logs
        has been generated. And then delete it, check that it has created log
        with 0 fields updated.
        """
        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        testgroup5 = self.env["res.groups"].create({"name": "testgroup5"})
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", testgroup5.id),
                ]
            ).ensure_one()
        )
        testgroup5.unlink()
        log_record = auditlog_log.search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "unlink"),
                ("res_id", "=", testgroup5.id),
            ]
        ).ensure_one()
        self.assertTrue(log_record)
        if not self.groups_rule.capture_record:
            self.assertEqual(len(log_record.line_ids), 0)

    def test_LogCreation6(self):
        """Six test, create a record and check that the same number of logs
        has been generated. And then delete it, check that it has created log
        with x fields updated as per rule
        """
        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        testgroup6 = self.env["res.groups"].create({"name": "testgroup6"})
        self.assertTrue(
            auditlog_log.search(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "create"),
                    ("res_id", "=", testgroup6.id),
                ]
            ).ensure_one()
        )
        testgroup6.unlink()
        log_record = auditlog_log.search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "unlink"),
                ("res_id", "=", testgroup6.id),
            ]
        ).ensure_one()
        self.assertTrue(log_record)
        if self.groups_rule.capture_record:
            self.assertTrue(len(log_record.line_ids) > 0)

    def test_LogCreation7(self):
        """Seventh test: multi-create with different M2O values.

        Check that creation goes as planned (no error coming from ``deepcopy``)
        """
        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        cat = self.env["ir.module.category"].create({"name": "Test Category"})
        privilege = self.env["res.groups.privilege"].create(
            {"name": "Test Privilege", "category_id": cat.id},
        )
        groups_vals = [
            {"name": "testgroup1"},
            {"name": "testgroup3", "privilege_id": self.env["res.groups.privilege"]},
            {"name": "testgroup2", "privilege_id": False},
            {"name": "testgroup4", "privilege_id": privilege.id},
        ]
        groups = self.env["res.groups"].create(groups_vals)

        # Ensure ``privilege_id`` field has the correct values
        expected_ids = [False, False, False, privilege.id]
        self.assertEqual([g.privilege_id.id for g in groups], expected_ids)

        # Ensure the correct number of logs have been created
        logs = auditlog_log.search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "create"),
                ("res_id", "in", groups.ids),
            ]
        )
        self.assertEqual(len(logs), len(groups))

    def test_LogUpdate(self):
        """Tests write results with different M2O values."""
        self.groups_rule.set_to_confirmed()
        testgroup3 = self.env["res.groups"].create({"name": "testgroup3"})
        testgroup4 = self.env["res.groups"].create({"name": "testgroup4"})
        group = self.env["res.groups"].create(
            {
                "name": "testgroup1",
                "implied_ids": [
                    Command.link(testgroup3.id),
                    Command.link(testgroup4.id),
                ],
            }
        )
        cat = self.env["ir.module.category"].create({"name": "Test Category"})
        privilege = self.env["res.groups.privilege"].create(
            {"name": "Test Privilege", "category_id": cat.id},
        )
        group.write(
            {
                "name": "Testgroup1",
                "privilege_id": False,
            }
        )
        log1 = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "write"),
                ("res_id", "=", group.id),
            ]
        )
        self.assertEqual(len(log1), 1)
        group.write({"name": "Testgroup2", "privilege_id": privilege.id})
        log2 = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "write"),
                ("res_id", "=", group.id),
                ("id", "not in", log1.ids),
            ]
        )
        self.assertEqual(len(log2), 1)
        group.write({"name": "Testgroup3", "privilege_id": False})
        log3 = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "write"),
                ("res_id", "=", group.id),
                ("id", "not in", (log1 + log2).ids),
            ]
        )
        self.assertEqual(len(log3), 1)

    def test_LogDelete(self):
        """Tests unlink results"""
        self.groups_rule.set_to_confirmed()
        group = self.env["res.groups"].create({"name": "testgroup1"})
        group.unlink()
        self.assertEqual(
            self.env["auditlog.log"].search_count(
                [
                    ("model_id", "=", self.groups_model_id),
                    ("method", "=", "unlink"),
                    ("res_id", "=", group.id),
                ]
            ),
            1,
        )


class TestAuditlogFull(AuditLogRuleCommon, AuditlogCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.groups_model_id = cls.env.ref("base.model_res_groups").id
        cls.groups_rule = cls.create_rule(
            {
                "name": "testrule for groups",
                "model_id": cls.groups_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "full",
            }
        )

    def test_create_and_write_with_pending_writes(self):
        """Log a creation and a write while another record has unflushed values.

        Taking the snapshot of a record reads all of its fields, and reading a
        relational field (here ``menu_access``) runs a query that flushes the
        model on the other side of the relation. The values to flush must not
        be looked up in the disposable cache, as they only live in the real
        one, and they must still reach the database afterwards.
        """
        self.groups_rule.set_to_confirmed()
        menu = self.env["ir.ui.menu"].create({"name": "testmenu", "sequence": 1})
        self.env.flush_all()
        # Leave a value in the cache that is not written to the database yet
        menu.sequence = 2
        field = menu._fields["sequence"]
        self.assertIn(menu.id, self.env.transaction.field_dirty.get(field, ()))
        group = self.env["res.groups"].create({"name": "testgroup created"})
        # Still pending for the write
        self.assertIn(menu.id, self.env.transaction.field_dirty.get(field, ()))
        group.write({"name": "testgroup written"})
        for method in ("create", "write"):
            self.assertEqual(
                self.env["auditlog.log"].search_count(
                    [
                        ("model_id", "=", self.groups_model_id),
                        ("method", "=", method),
                        ("res_id", "=", group.id),
                    ]
                ),
                1,
            )
        self.env.flush_all()
        self.env.cr.execute("SELECT sequence FROM ir_ui_menu WHERE id = %s", [menu.id])
        self.assertEqual(self.env.cr.fetchone()[0], 2)


class TestAuditlogExportData(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.groups_model_id = cls.env.ref("base.model_res_groups").id
        cls.groups_rule = cls.env["auditlog.rule"].create(
            {
                "name": "testrule for groups",
                "model_id": cls.groups_model_id,
                "log_export_data": True,
            }
        )

    def test_LogExport(self):
        self.groups_rule.set_to_confirmed()

        auditlog_log = self.env["auditlog.log"]
        self.env["res.groups"].search([]).export_data(["name"])
        created_log = auditlog_log.search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "export_data"),
            ]
        ).ensure_one()
        self.assertTrue(created_log)
        action = created_log.show_res_ids()
        domain = action["domain"]  # [('id', 'in', [1, 2, ...])]
        self.assertIsInstance(domain, list)
        self.assertIsInstance(domain[0][2], list)


class TestAuditlogFast(AuditLogRuleCommon, AuditlogCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.groups_model_id = cls.env.ref("base.model_res_groups").id
        cls.groups_rule = cls.create_rule(
            {
                "name": "testrule for groups",
                "model_id": cls.groups_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "fast",
            }
        )


class TestFieldRemoval(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Create a test model to remove
        cls.test_model = (
            cls.env["ir.model"]
            .sudo()
            .create(
                [{"name": "x_test_model", "model": "x_test.model", "state": "manual"}]
            )
        )

        # Create a test model field to remove
        cls.test_field = (
            cls.env["ir.model.fields"]
            .sudo()
            .create(
                [
                    {
                        "name": "x_test_field",
                        "field_description": "x_Test Field",
                        "model_id": cls.test_model.id,
                        "ttype": "char",
                        "state": "manual",
                    }
                ]
            )
        )
        # Setup auditlog rule
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "test.model",
                "model_id": cls.test_model.id,
                "log_type": "fast",
                "log_read": False,
                "log_create": True,
                "log_write": True,
                "log_unlink": False,
            }
        )

    def setUp(self):
        super().setUp()
        self.auditlog_rule.set_to_confirmed()
        # Trigger log creation
        rec = self.env["x_test.model"].create({"x_test_field": "test value"})
        rec.write({"x_test_field": "test value 2"})

        self.logs = self.env["auditlog.log"].search(
            [("res_id", "=", rec.id), ("model_id", "=", self.test_model.id)]
        )

    def assert_values(self):
        """Assert that the denormalized field and model info is present
        on the auditlog records"""
        self.logs.invalidate_recordset()
        self.assertEqual(self.logs[0].model_name, "x_test_model")
        self.assertEqual(self.logs[0].model_model, "x_test.model")

        log_lines = self.logs.mapped("line_ids")
        self.assertEqual(len(log_lines), 2)
        self.assertEqual(log_lines[0].field_name, "x_test_field")
        self.assertEqual(log_lines[0].field_description, "x_Test Field")

        self.auditlog_rule.invalidate_recordset()
        self.assertEqual(self.auditlog_rule.model_name, "x_test_model")
        self.assertEqual(self.auditlog_rule.model_model, "x_test.model")

    def test_01_field_and_model_removal(self):
        """Test field and model removal to check auditlog line persistence"""
        self.assert_values()

        # Remove the field
        with mute_logger("odoo.api"):  # Mute 'Too many iterations for flushing fields'
            self.test_field.with_context(**{MODULE_UNINSTALL_FLAG: True}).unlink()
        self.assert_values()
        # The field should not be linked
        self.assertFalse(self.logs.mapped("line_ids.field_id"))

        # Remove the model
        with mute_logger("odoo.api"):  # Mute 'Too many iterations for flushing fields'
            self.test_model.with_context(**{MODULE_UNINSTALL_FLAG: True}).unlink()
        self.assert_values()

        # The model should not be linked
        self.assertFalse(self.logs.mapped("model_id"))
        # Assert rule values
        self.assertFalse(self.auditlog_rule.model_id)


class TestAuditlogFullCaptureRecord(AuditLogRuleCommon, AuditlogCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.groups_model_id = cls.env.ref("base.model_res_groups").id
        cls.groups_rule = cls.create_rule(
            {
                "name": "testrule for groups with capture unlink record",
                "model_id": cls.groups_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "full",
                "capture_record": True,
            }
        )


class AuditLogRuleTestForUserFields(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # get Contact model id
        cls.contact_model_id = (
            cls.env["ir.model"].search([("model", "=", "res.partner")]).id
        )

        # get phone field id
        cls.fields_to_exclude_ids = (
            cls.env["ir.model.fields"]
            .search([("model", "=", "res.partner"), ("name", "=", "phone")])
            .id
        )

        # get user id
        cls.user = (
            cls.env["res.users"]
            .with_context(no_reset_password=True, tracking_disable=True)
            .create(
                {
                    "name": "Test User",
                    "login": "testuser",
                    "group_ids": [
                        Command.link(cls.env.ref("base.group_user").id),
                        Command.link(cls.env.ref("base.group_partner_manager").id),
                    ],
                }
            )
        )
        cls.user_2 = (
            cls.env["res.users"]
            .with_context(no_reset_password=True, tracking_disable=True)
            .create(
                {
                    "name": "Test User2",
                    "login": "testuser2",
                    "group_ids": [
                        Command.link(cls.env.ref("base.group_user").id),
                        Command.link(cls.env.ref("base.group_partner_manager").id),
                    ],
                }
            )
        )

        cls.users_to_exclude_ids = cls.user.id

        # creating auditlog.rule
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "testrule 01",
                "model_id": cls.contact_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "full",
                "capture_record": True,
            }
        )

        # Updating phone in fields_to_exclude_ids
        cls.auditlog_rule.fields_to_exclude_ids = [[4, cls.fields_to_exclude_ids]]

        # Updating users_to_exclude_ids
        cls.auditlog_rule.users_to_exclude_ids = [[4, cls.users_to_exclude_ids]]

        cls.auditlog_log = cls.env["auditlog.log"]

    def setUp(self):
        super().setUp()
        # Subscribe auditlog.rule
        self.auditlog_rule.set_to_confirmed()

        # Creating new res.partner
        self.testpartner1 = (
            self.env["res.partner"]
            .with_context(tracking_disable=True)
            .create(
                {
                    "name": "testpartner1",
                    "phone": "123",
                }
            )
        )

        # Creating new res.partner from excluded user
        self.testpartner2 = (
            self.env["res.partner"]
            .with_context(tracking_disable=True)
            .with_user(self.user.id)
            .create(
                {
                    "name": "testpartner2",
                }
            )
        )

    def test_01_AuditlogFull_field_exclude_create_log(self):
        # Checking log is created for testpartner1
        create_log_record = self.auditlog_log.search(
            [
                ("model_id", "=", self.auditlog_rule.model_id.id),
                ("method", "=", "create"),
                ("res_id", "=", self.testpartner1.id),
            ]
        ).ensure_one()
        self.assertTrue(create_log_record)
        field_names = create_log_record.line_ids.mapped("field_name")

        # Checking log lines not created for phone
        self.assertTrue("phone" not in field_names)

    def test_02_AuditlogFull_field_exclude_write_log(self):
        # Checking fields_to_exclude_ids
        self.testpartner1.with_context(tracking_disable=True).write(
            {"phone": "1234567890", "name": "abc"}
        )
        # Checking log is created for testpartner1
        write_log_record = self.auditlog_log.search(
            [
                ("model_id", "=", self.auditlog_rule.model_id.id),
                ("method", "=", "write"),
                ("res_id", "=", self.testpartner1.id),
            ]
        ).ensure_one()
        self.assertTrue(write_log_record)
        field_names = write_log_record.line_ids.mapped("field_name")

        # Checking log lines not created for phone
        self.assertTrue("phone" not in field_names)

    def test_03_AuditlogFull_user_exclude_write_log(self):
        # Update email with excluded user
        partner = self.testpartner1.with_user(self.user.id).with_context(
            tracking_disable=True
        )
        partner.email = "vendor@mail.com"

        # Checking write log not created
        with self.assertRaises(ValueError):
            self.auditlog_log.search(
                [
                    ("model_id", "=", self.auditlog_rule.model_id.id),
                    ("method", "=", "write"),
                    ("res_id", "=", partner.id),
                    ("user_id", "=", self.user.id),
                ]
            ).ensure_one()

    def test_04_AuditlogFull_user_exclude_create_log(self):
        # Checking create log not created for testpartner2
        with self.assertRaises(ValueError):
            self.auditlog_log.search(
                [
                    ("model_id", "=", self.auditlog_rule.model_id.id),
                    ("method", "=", "create"),
                    ("res_id", "=", self.testpartner2.id),
                ]
            ).ensure_one()

    def test_05_AuditlogFull_user_exclude_unlink_log(self):
        # Removing testpartner2 from excluded user
        self.testpartner2.with_user(self.user).unlink()

        # Checking delete log not created for testpartner2
        with self.assertRaises(ValueError):
            self.auditlog_log.search(
                [
                    ("model_id", "=", self.auditlog_rule.model_id.id),
                    ("method", "=", "unlink"),
                    ("res_id", "=", self.testpartner2.id),
                ]
            ).ensure_one()

    def test_06_AuditlogFull_unlink_log(self):
        # Removing testpartner1 with user_2
        self.testpartner1.with_user(self.user_2).unlink()
        delete_log_record = self.auditlog_log.search(
            [
                ("model_id", "=", self.auditlog_rule.model_id.id),
                ("method", "=", "unlink"),
                ("res_id", "=", self.testpartner1.id),
                ("user_id", "=", self.user_2.id),
            ]
        ).ensure_one()

        # Checking log lines are created
        self.assertTrue(delete_log_record)


class AuditLogRuleTestForUserModel(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # get User model id
        cls.user_model_id = cls.env["ir.model"].search([("model", "=", "res.users")]).id

        # creating auditlog.rule
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "testrule 01",
                "model_id": cls.user_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "full",
                "capture_record": True,
            }
        )

        # Create user id
        cls.user = (
            cls.env["res.users"]
            .with_context(no_reset_password=True, tracking_disable=True)
            .create(
                {
                    "name": "Test User",
                    "login": "testuser",
                }
            )
        )
        cls.group = cls.env.ref("auditlog.group_auditlog_manager")

        cls.auditlog_log = cls.env["auditlog.log"]

    def setUp(self):
        super().setUp()
        # Subscribe auditlog.rule
        self.auditlog_rule.set_to_confirmed()

    def test_01_AuditlogFull_field_group_write_log(self):
        """Change group and check successfully created log"""
        self.user.with_context(tracking_disable=True).write(
            {"group_ids": [Command.link(self.group.id)]}
        )
        # Checking log is created for testpartner1
        write_log_record = self.auditlog_log.search(
            [
                ("model_id", "=", self.auditlog_rule.model_id.id),
                ("method", "=", "write"),
                ("res_id", "=", self.user.id),
            ]
        ).ensure_one()
        self.assertTrue(write_log_record)


class AuditlogFast_excluded_fields(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # get Contact model id
        cls.contact_model_id = (
            cls.env["ir.model"].search([("model", "=", "res.partner")]).id
        )

        # get phone field id
        cls.fields_to_exclude_ids = (
            cls.env["ir.model.fields"]
            .search([("model", "=", "res.partner"), ("name", "=", "phone")])
            .id
        )
        # creating auditlog.rule
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "testrule 01",
                "model_id": cls.contact_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "fast",
                "capture_record": True,
            }
        )

        # Updating phone in fields_to_exclude_ids
        cls.auditlog_rule.fields_to_exclude_ids = [[4, cls.fields_to_exclude_ids]]

        cls.auditlog_log = cls.env["auditlog.log"]

        # Creating new res.partner
        cls.testpartner1 = (
            cls.env["res.partner"]
            .with_context(tracking_disable=True)
            .create(
                {
                    "name": "testpartner1",
                    "phone": "123",
                }
            )
        )

    def setUp(self):
        super().setUp()
        # Subscribe auditlog.rule
        self.auditlog_rule.set_to_confirmed()

    def test_01_AuditlogFast_field_exclude_write_log(self):
        # Checking fields_to_exclude_ids
        self.testpartner1.with_context(tracking_disable=True).write(
            {
                "phone": "1234567890",
            }
        )
        # Checking log is created for testpartner1
        self.assertFalse(
            self.auditlog_log.search(
                [
                    ("model_id", "=", self.auditlog_rule.model_id.id),
                    ("method", "=", "write"),
                    ("res_id", "=", self.testpartner1.id),
                ]
            )
        )


class TestAuditlogBinaryFields(AuditLogRuleCommon):
    """Binary fields are logged with their size instead of their content.

    Storing the raw bytes of a binary field in the Text columns of
    ``auditlog.log.line`` raises ``UnicodeDecodeError`` for any content
    that is not valid UTF-8 (e.g. zlib-compressed data), which made
    create, read, write and unlink fail on audited records holding binary
    data.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.attachment_model_id = cls.env.ref("base.model_ir_attachment").id
        cls.attachment_rule = cls.create_rule(
            {
                "name": "testrule for attachments",
                "model_id": cls.attachment_model_id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_unlink": True,
                "log_type": "full",
                "capture_record": True,
            }
        )
        cls.partner_rule = cls.create_rule(
            {
                "name": "testrule for partners",
                "model_id": cls.env.ref("base.model_res_partner").id,
                "log_read": True,
                "log_create": True,
                "log_write": True,
                "log_type": "full",
            }
        )

    def _get_binary_line(self, record, field_name, method):
        log = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.env["ir.model"]._get_id(record._name)),
                ("method", "=", method),
                ("res_id", "=", record.id),
            ]
        )
        self.assertEqual(len(log), 1)
        return log.line_ids.filtered(lambda line: line.field_name == field_name)

    def test_binary_field_logged_with_size(self):
        self.attachment_rule.set_to_confirmed()
        attachment = (
            self.env["ir.attachment"]
            .with_context(tracking_disable=True)
            .create({"name": "blob.bin", "db_datas": b"\x78\x9c\x00\x01binary"})
        )
        line = self._get_binary_line(attachment, "db_datas", "create")
        self.assertEqual(line.new_value_text, "10 bytes")
        # A write of the binary field only is logged too
        attachment.write({"db_datas": b"\x78\x9c\x00\x02binary!!"})
        line = self._get_binary_line(attachment, "db_datas", "write")
        self.assertEqual(
            (line.old_value_text, line.new_value_text), ("10 bytes", "12 bytes")
        )
        # Records returned by an audited create do not log their reads
        self.env["ir.attachment"].browse(attachment.id).read(["db_datas"])
        line = self._get_binary_line(attachment, "db_datas", "read")
        self.assertEqual(line.old_value_text, "12 bytes")
        attachment.unlink()
        line = self._get_binary_line(attachment, "db_datas", "unlink")
        self.assertEqual(line.old_value_text, "12 bytes")

    def _make_png(self, width):
        with io.BytesIO() as output:
            Image.new("RGB", (width, 1), "red").save(output, format="PNG")
            return output.getvalue()

    def _get_image_size(self, partner):
        attachment = self.env["ir.attachment"].search(
            [
                ("res_model", "=", "res.partner"),
                ("res_field", "=", "image_1920"),
                ("res_id", "=", partner.id),
            ]
        )
        return human_size(attachment.file_size)

    def test_attachment_binary_field_logged_with_size(self):
        """Fields stored as attachments are read as base64 and logged decoded."""
        self.partner_rule.set_to_confirmed()
        partner = self.env["res.partner"].create(
            {"name": "binary", "image_1920": base64.b64encode(self._make_png(1))}
        )
        created_size = self._get_image_size(partner)
        line = self._get_binary_line(partner, "image_1920", "create")
        self.assertEqual(line.new_value_text, created_size)
        partner.write({"image_1920": base64.b64encode(self._make_png(64))})
        written_size = self._get_image_size(partner)
        self.assertNotEqual(written_size, created_size)
        line = self._get_binary_line(partner, "image_1920", "write")
        self.assertEqual(
            (line.old_value_text, line.new_value_text), (created_size, written_size)
        )
        # The size of the content, not of its base64 encoding
        self.env["res.partner"].browse(partner.id).read(["image_1920"])
        line = self._get_binary_line(partner, "image_1920", "read")
        self.assertEqual(line.old_value_text, written_size)
