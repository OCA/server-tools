# Copyright 2015 Therp BV <https://therp.nl>
# © 2018 Pieter Paulussen <pieter_paulussen@me.com>
# © 2021 Stefan Rijnhart <stefan@opener.amsterdam>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG
from odoo.addons.base.models.res_users import name_boolean_group

from .common import AuditLogRuleCommon


class AuditlogCommon:
    """Base case with basic log creation tests"""

    # Ensure that test cases that inherit from this class run the methods
    # that it provides.
    allow_inherited_tests_method = True

    def test_LogCreation(self):
        """First test, caching some data."""
        self.groups_rule.subscribe()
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

        self.groups_rule.subscribe()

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
        Then we remove it right after (with (2, X) tuple) to test the creation
        of a 'write' log with a deleted resource (so with no text
        representation).
        """

        self.groups_rule.subscribe()
        auditlog_log = self.env["auditlog.log"]
        testgroup3 = self.env["res.groups"].create({"name": "testgroup3"})
        testgroup4 = self.env["res.groups"].create({"name": "testgroup4"})
        testgroup5 = self.env["res.groups"].create(
            {
                "name": "testgroup5",
                "implied_ids": [(4, testgroup3.id), (4, testgroup4.id)],
            }
        )
        testgroup5.write({"implied_ids": [(2, testgroup3.id)]})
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

        self.groups_rule.subscribe()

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
        self.groups_rule.subscribe()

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
        self.groups_rule.subscribe()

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
        self.groups_rule.subscribe()

        auditlog_log = self.env["auditlog.log"]
        cat = self.env["ir.module.category"].create({"name": "Test Category"})
        groups_vals = [
            {"name": "testgroup1"},
            {"name": "testgroup3", "category_id": cat.browse()},
            {"name": "testgroup2", "category_id": False},
            {"name": "testgroup4", "category_id": cat.id},
        ]
        groups = self.env["res.groups"].create(groups_vals)

        # Ensure ``category_id`` field has the correct values
        expected_ids = [False, False, False, cat.id]
        self.assertEqual([g.category_id.id for g in groups], expected_ids)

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
        self.groups_rule.subscribe()
        testgroup3 = self.env["res.groups"].create({"name": "testgroup3"})
        testgroup4 = self.env["res.groups"].create({"name": "testgroup4"})
        group = self.env["res.groups"].create(
            {
                "name": "testgroup1",
                "implied_ids": [(4, testgroup3.id), (4, testgroup4.id)],
            }
        )
        cat = self.env["ir.module.category"].create({"name": "Test Category"})
        group.write(
            {
                "name": "Testgroup1",
                "category_id": False,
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
        group.write({"name": "Testgroup2", "category_id": cat.id})
        log2 = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.groups_model_id),
                ("method", "=", "write"),
                ("res_id", "=", group.id),
                ("id", "not in", log1.ids),
            ]
        )
        self.assertEqual(len(log2), 1)
        group.write({"name": "Testgroup3", "category_id": False})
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
        self.groups_rule.subscribe()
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


@tagged("-at_install", "post_install")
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


@tagged("-at_install", "post_install")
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
        self.groups_rule.subscribe()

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


@tagged("-at_install", "post_install")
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


@tagged("-at_install", "post_install")
class TestAuditlogFastWriteEmptyValue(AuditLogRuleCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_model = cls.env["ir.model"].search([("model", "=", "res.partner")])
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "test.model_res_partner",
                "model_id": cls.test_model.id,
                "log_type": "fast",
                "log_read": False,
                "log_create": False,
                "log_write": True,
                "log_unlink": False,
            }
        )
        cls.test_record = (
            cls.env["res.partner"]
            .with_context(tracking_disable=True)
            .create(
                {
                    "name": "testpartner3",
                    "phone": "123",
                }
            )
        )

    def setUp(self):
        super().setUp()
        self.auditlog_rule.subscribe()

    def assert_has_one_log_line_with_empty_values(self):
        logs = self.env["auditlog.log"].search(
            [
                ("res_id", "=", self.test_record.id),
                ("model_id", "=", self.test_model.id),
            ]
        )
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].model_name, "Contact")
        self.assertEqual(logs[0].model_model, "res.partner")
        log_lines = logs.mapped("line_ids")
        self.assertEqual(len(log_lines), 1)
        self.assertEqual(log_lines[0].field_name, "phone")
        self.assertFalse(log_lines[0].old_value)
        self.assertFalse(log_lines[0].old_value_text)
        self.assertFalse(log_lines[0].new_value)
        self.assertFalse(log_lines[0].new_value_text)

    def test_when_removing_field_value_a_log_line_is_created(self):
        self.test_record.write({"phone": False})
        self.assert_has_one_log_line_with_empty_values()

    def test_when_using_none_field_value_a_log_line_is_created(self):
        self.test_record.write({"phone": None})
        self.assert_has_one_log_line_with_empty_values()

    def test_when_archiving_record_a_log_line_is_created(self):
        self.test_record.write({"active": False})
        logs = self.env["auditlog.log"].search(
            [
                ("res_id", "=", self.test_record.id),
                ("model_id", "=", self.test_model.id),
            ]
        )
        self.assertEqual(len(logs), 1)
        log_lines = logs.mapped("line_ids")
        active_line = log_lines.filtered(lambda line: line.field_name == "active")
        self.assertEqual(len(active_line), 1)
        self.assertFalse(active_line[0].new_value)


@tagged("-at_install", "post_install")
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
        self.auditlog_rule.subscribe()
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
        with mute_logger(
            # 'Too many iterations for flushing fields'
            "odoo.api",
            # 'The following fields were force-deleted .* x_name',
            "odoo.addons.base.models.ir_model",
        ):
            self.test_model.with_context(**{MODULE_UNINSTALL_FLAG: True}).unlink()
        self.assert_values()

        # The model should not be linked
        self.assertFalse(self.logs.mapped("model_id"))
        # Assert rule values
        self.assertFalse(self.auditlog_rule.model_id)


@tagged("-at_install", "post_install")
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


@tagged("-at_install", "post_install")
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
        self.auditlog_rule.subscribe()

        # Creating new partners to trigger log creation (or not)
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


@tagged("-at_install", "post_install")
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
        self.auditlog_rule.subscribe()

    def test_01_AuditlogFull_field_group_write_log(self):
        """Change group and check successfully created log"""
        self.user.with_context(tracking_disable=True).write(
            {"groups_id": [(4, self.group.id)]}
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

    def test_02_AuditlogFull_field_group_write_log(self):
        """Change group and check successfully created log, but using reified fields"""
        fname = name_boolean_group(self.group.id)

        self.user.with_context(tracking_disable=True).write(
            {
                fname: True,
            }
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


@tagged("-at_install", "post_install")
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
        self.auditlog_rule.subscribe()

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


@tagged("-at_install", "post_install")
class AuditlogFullInheritsCreate(AuditLogRuleCommon):
    """A full rule on an ``_inherits`` model must survive the create.

    On those models Odoo can return the values list built by the ORM instead
    of a recordset, while ``create_full`` needs a recordset to read the new
    values and to write the log.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_model_id = cls.env["ir.model"].search([("model", "=", "res.users")]).id
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "testrule users create full",
                "model_id": cls.user_model_id,
                "log_create": True,
                "log_type": "full",
            }
        )

    def test_01_AuditlogFull_inherits_create_log(self):
        self.auditlog_rule.subscribe()
        user = (
            self.env["res.users"]
            .with_context(no_reset_password=True, tracking_disable=True)
            .create({"name": "Inherits User", "login": "inherits_user"})
        )
        create_log = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.user_model_id),
                ("method", "=", "create"),
                ("res_id", "=", user.id),
            ]
        )
        self.assertTrue(create_log)


@tagged("-at_install", "post_install")
class AuditlogFullExcludedFields(AuditLogRuleCommon):
    """A full rule must not read the fields it excludes.

    ``full`` rules read every stored field of the record to snapshot the old
    and new values. A field the rule excludes does not need that read, and
    some fields cannot be converted to a read value at all (many2one holding
    a non-record object), which made the whole write fail.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contact_model_id = (
            cls.env["ir.model"].search([("model", "=", "res.partner")]).id
        )
        cls.phone_field = cls.env["ir.model.fields"].search(
            [("model", "=", "res.partner"), ("name", "=", "phone")]
        )
        cls.auditlog_rule = cls.create_rule(
            {
                "name": "testrule partner full with excluded fields",
                "model_id": cls.contact_model_id,
                "log_create": True,
                "log_write": True,
                "log_type": "full",
                "fields_to_exclude_ids": [(4, cls.phone_field.id)],
            }
        )

    def test_01_get_auditlog_fields_honours_fields_to_exclude(self):
        fields = self.env["auditlog.rule"].get_auditlog_fields(self.env["res.partner"])
        self.assertNotIn("phone", fields)
        self.assertIn("name", fields)

    def test_02_AuditlogFull_excluded_field_write_log(self):
        self.auditlog_rule.subscribe()
        partner = (
            self.env["res.partner"]
            .with_context(tracking_disable=True)
            .create({"name": "excluded fields partner", "phone": "123"})
        )
        partner.with_context(tracking_disable=True).write({"phone": "1234567890"})
        write_logs = self.env["auditlog.log"].search(
            [
                ("model_id", "=", self.contact_model_id),
                ("method", "=", "write"),
                ("res_id", "=", partner.id),
            ]
        )
        self.assertNotIn("phone", write_logs.line_ids.field_id.mapped("name"))
