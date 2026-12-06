# Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import json

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user

from odoo.addons.security_visualizer.models.security_analyzer import (
    MAX_MATRIX_USERS,
    OPERATIONS,
    SecurityAnalyzer,
)


class TestSecurityAnalyzer(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.main_company = cls.env.ref("base.main_company")
        cls.company_b = cls.env["res.company"].create({"name": "SV Company B"})

        cls.admin_user = new_test_user(
            cls.env, login="sv_admin", groups="base.group_user,base.group_system"
        )
        cls.internal_user = new_test_user(
            cls.env, login="sv_internal", groups="base.group_user"
        )
        cls.portal_user = new_test_user(
            cls.env, login="sv_portal", groups="base.group_portal"
        )
        cls.company_a_user = new_test_user(
            cls.env,
            login="sv_company_a",
            groups="base.group_user",
            company_id=cls.main_company.id,
            company_ids=[(6, 0, cls.main_company.ids)],
        )

        # Two permissions on the same model, in two different groups: one
        # covers "unlink" (``d``), the other one only "read" (``r``), with a
        # domain. Permissions are additive. A restriction (no group) applies
        # to every user.
        cls.category_model = cls.env["ir.model"]._get("res.partner.category")
        cls.group_grant = cls.env["res.groups"].create({"name": "SV Grants unlink"})
        cls.group_other = cls.env["res.groups"].create({"name": "SV Does not grant"})
        cls.perm_grant, cls.perm_other = cls.env["ir.access"].create(
            [
                {
                    "name": "sv grants unlink",
                    "model_id": cls.category_model.id,
                    "group_id": cls.group_grant.id,
                    "operation": "d",
                },
                {
                    "name": "sv does not grant",
                    "model_id": cls.category_model.id,
                    "group_id": cls.group_other.id,
                    "operation": "r",
                    "domain": "[('name', '!=', 'sv hidden')]",
                },
            ]
        )
        cls.restriction = cls.env["ir.access"].create(
            {
                "name": "sv restriction",
                "model_id": cls.category_model.id,
                "operation": "r",
                "domain": "[('name', '!=', 'sv forbidden')]",
            }
        )
        cls.user_both = new_test_user(
            cls.env, login="sv_both_groups", groups="base.group_user"
        )
        cls.user_both.group_ids |= cls.group_grant | cls.group_other
        cls.user_other_only = new_test_user(
            cls.env, login="sv_other_group", groups="base.group_user"
        )
        cls.user_other_only.group_ids |= cls.group_other

        cls.partner_a = cls.env["res.partner"].create(
            {"name": "SV Partner A", "company_id": cls.main_company.id}
        )
        cls.partner_b = cls.env["res.partner"].create(
            {"name": "SV Partner B", "company_id": cls.company_b.id}
        )
        cls.ir_partner = cls.env["ir.model"]._get("res.partner")

    def setUp(self):
        super().setUp()
        self.analyzer = self.env["security.analyzer"].with_user(self.admin_user)
        self.analyzer_internal = self.env["security.analyzer"].with_user(
            self.internal_user
        )

    def _engine_allows(self, user, model_name, operation):
        """Ground truth: what Odoo itself decides for the model-level access.

        ``has_access`` on an empty recordset only evaluates the model-level
        permissions.
        """
        return bool(self.env[model_name].with_user(user).browse().has_access(operation))

    # ------------------------------------------------------------------
    # Authorization of the public (RPC reachable) methods
    # ------------------------------------------------------------------

    def test_public_methods_reject_non_admin(self):
        user = self.internal_user
        calls = {
            "analyze_model_access": ("res.partner", user.id, "read"),
            "analyze_record_rules": ("res.partner", user.id, "read"),
            "simulate_user_access": (user.id, "res.partner", self.partner_a.id),
            "explain_access_decision": ("res.partner", user.id),
            "analyze_crud_summary": ("res.partner", user.id),
            "get_access_overview": ("res.partner", user.id),
            "get_access_matrix": ([user.id], [self.ir_partner.id]),
            "get_user_accessible_models": (user.id,),
            "analyze_multicompany_access": ("res.partner", user.id),
            "get_company_access_matrix": (user.id,),
            "analyze_user_roles": (user.id,),
            "analyze_model_access_with_roles": ("res.partner", user.id),
            "explain_access_decision_with_roles": ("res.partner", user.id),
        }
        # A new public method must be added here (and so be protected).
        public_methods = {
            name
            for name, value in vars(SecurityAnalyzer).items()
            if not name.startswith("_") and callable(value)
        }
        self.assertEqual(public_methods, set(calls))

        for name, args in calls.items():
            with self.subTest(method=name), self.assertRaises(AccessError):
                getattr(self.analyzer_internal, name)(*args)

    def test_public_methods_reject_portal_user(self):
        analyzer = self.env["security.analyzer"].with_user(self.portal_user)
        with self.assertRaises(AccessError):
            analyzer.analyze_model_access("res.partner", self.portal_user.id, "read")

    def test_admin_can_use_public_methods(self):
        result = self.analyzer.analyze_model_access(
            "res.partner", self.internal_user.id, "read"
        )
        self.assertTrue(result["has_access"])

    # ------------------------------------------------------------------
    # Input validation
    # ------------------------------------------------------------------

    def test_invalid_input_is_rejected(self):
        uid = self.internal_user.id
        with self.assertRaises(UserError):
            self.analyzer.analyze_model_access("res.partner", uid, "drop")
        with self.assertRaises(UserError):
            self.analyzer.analyze_model_access("not.a.model", uid, "read")
        with self.assertRaises(UserError):
            self.analyzer.analyze_model_access("res.partner", 999999999, "read")
        with self.assertRaises(UserError):
            self.analyzer.analyze_model_access("res.partner", "1; DROP", "read")
        with self.assertRaises(UserError):
            self.analyzer.get_access_overview("res.partner", uid, "abc")
        with self.assertRaises(UserError):
            self.analyzer.get_access_matrix(["x"], [self.ir_partner.id])

    # ------------------------------------------------------------------
    # Model access: the analyzer must agree with Odoo's own access check
    # ------------------------------------------------------------------

    def test_model_access_verdicts_match_odoo(self):
        model_names = [
            "res.partner",
            "res.partner.category",
            # inherits from res.partner: the parent permissions matter too
            "res.users",
            "ir.cron",
            "ir.access",
            "ir.ui.view",
            "security.visualizer.analysis",
        ]
        users = (
            self.internal_user
            | self.portal_user
            | self.admin_user
            | self.user_both
            | self.user_other_only
        )
        for model_name in model_names:
            for user in users:
                for operation in OPERATIONS:
                    with self.subTest(model=model_name, user=user.login, op=operation):
                        result = self.analyzer.analyze_model_access(
                            model_name, user.id, operation
                        )
                        self.assertEqual(
                            result["has_access"],
                            self._engine_allows(user, model_name, operation),
                        )

    def test_analyze_model_access_denied(self):
        # Scheduled actions can only be changed by administrators
        self.assertFalse(self._engine_allows(self.internal_user, "ir.cron", "write"))
        result = self.analyzer.analyze_model_access(
            "ir.cron", self.internal_user.id, "write"
        )
        self.assertFalse(result["has_access"])
        self.assertIn(
            result["reason"], ("not_granted", "no_applicable_rule", "no_rule_defined")
        )
        self.assertFalse(result["granting_rules"])

    def test_analyze_model_access_allowed(self):
        result = self.analyzer.analyze_model_access(
            "res.partner", self.internal_user.id, "read"
        )
        self.assertTrue(result["has_access"])
        self.assertEqual(result["reason"], "granted")
        self.assertTrue(result["granting_rules"])
        for rule in result["granting_rules"]:
            self.assertTrue(rule["grants_access"])
            self.assertEqual(rule["kind"], "permission")

    def test_superuser_is_always_allowed(self):
        result = self.analyzer.analyze_model_access(
            "ir.cron", self.env.ref("base.user_root").id, "unlink"
        )
        self.assertTrue(result["has_access"])
        self.assertEqual(result["reason"], "implicit_superuser")

    # ------------------------------------------------------------------
    # Permissions are additive, a non granting entry is not a denial
    # ------------------------------------------------------------------

    def test_permissions_are_additive_not_conflicting(self):
        """One permission covers unlink, the other one does not: still allowed."""
        result = self.analyzer.analyze_model_access(
            "res.partner.category", self.user_both.id, "unlink"
        )
        self.assertTrue(result["has_access"])
        granting = {r["name"] for r in result["granting_rules"]}
        non_granting = {r["name"] for r in result["non_granting_rules"]}
        self.assertIn("sv grants unlink", granting)
        self.assertIn("sv does not grant", non_granting)
        self.assertNotIn("sv does not grant", granting)

        summary = self.analyzer.analyze_crud_summary(
            "res.partner.category", self.user_both.id
        )
        unlink = summary["operations"]["unlink"]
        self.assertTrue(unlink["allowed"])
        self.assertEqual(unlink["reason"], "granted")
        self.assertIn(
            "sv does not grant", [g["rule_name"] for g in unlink["non_granting_groups"]]
        )
        # Informative note, but never reported as a conflict
        self.assertTrue(summary["additive_note"])
        for legacy_key in ("conflicts_detected", "conflict_details"):
            self.assertNotIn(legacy_key, summary)
        for row in summary["summary_table"]:
            self.assertNotIn("has_conflict", row)

    def test_no_covering_permission_means_denied(self):
        """Without any permission covering the operation, access is denied."""
        result = self.analyzer.analyze_model_access(
            "res.partner.category", self.user_other_only.id, "unlink"
        )
        engine = self._engine_allows(
            self.user_other_only, "res.partner.category", "unlink"
        )
        self.assertEqual(result["has_access"], engine)
        self.assertIn(
            "sv does not grant", [r["name"] for r in result["non_granting_rules"]]
        )
        self.assertNotIn(
            "sv grants unlink", [r["name"] for r in result["granting_rules"]]
        )
        if not result["has_access"]:
            self.assertEqual(result["reason"], "not_granted")

    def test_restriction_is_not_a_permission(self):
        """A restriction never grants access, whatever its domain."""
        for user in (self.user_both, self.user_other_only, self.internal_user):
            result = self.analyzer.analyze_model_access(
                "res.partner.category", user.id, "read"
            )
            granting = {r["name"] for r in result["granting_rules"]}
            non_granting = {r["name"] for r in result["non_granting_rules"]}
            self.assertNotIn("sv restriction", granting)
            self.assertNotIn("sv restriction", non_granting)

    def test_analyze_crud_summary(self):
        result = self.analyzer.analyze_crud_summary(
            "res.partner", self.internal_user.id
        )
        rows = result["summary_table"]
        self.assertEqual([r["operation"] for r in rows], list(OPERATIONS))
        for row in rows:
            engine = self._engine_allows(
                self.internal_user, "res.partner", row["operation"]
            )
            self.assertEqual(row["allowed"], engine)
            self.assertEqual(
                row["allowed"], result["operations"][row["operation"]]["allowed"]
            )
            self.assertEqual(row["granting_count"] > 0, row["allowed"])

    # ------------------------------------------------------------------
    # Record level: permission domains (OR) and restrictions (AND)
    # ------------------------------------------------------------------

    def test_record_conditions_split_permissions_and_restrictions(self):
        result = self.analyzer.analyze_record_rules(
            "res.partner.category", self.user_both.id, "read"
        )
        self.assertEqual(
            result["rules"], result["restrictions"] + result["permissions"]
        )
        self.assertTrue(all(r["kind"] == "restriction" for r in result["restrictions"]))
        self.assertTrue(all(r["kind"] == "permission" for r in result["permissions"]))
        self.assertTrue(all(r["applies_to_user"] for r in result["rules"]))
        self.assertTrue(all(r["covers_operation"] for r in result["rules"]))

        restrictions = {r["name"]: r for r in result["restrictions"]}
        permissions = {r["name"]: r for r in result["permissions"]}
        # The restriction applies to everybody, with its domain
        self.assertIn("sv restriction", restrictions)
        self.assertIn("sv forbidden", restrictions["sv restriction"]["domain"])
        # The permission of the user's group is listed, the one not covering
        # reading is not
        self.assertIn("sv does not grant", permissions)
        self.assertIn("sv hidden", permissions["sv does not grant"]["domain"])
        self.assertNotIn("sv grants unlink", permissions)

    def test_record_conditions_depend_on_the_user_groups(self):
        # user_other_only is not in group_grant: only "unlink" differs
        read = self.analyzer.analyze_record_rules(
            "res.partner.category", self.internal_user.id, "read"
        )
        self.assertNotIn("sv does not grant", {r["name"] for r in read["permissions"]})
        self.assertIn("sv restriction", {r["name"] for r in read["restrictions"]})

        unlink = self.analyzer.analyze_record_rules(
            "res.partner.category", self.user_both.id, "unlink"
        )
        self.assertIn("sv grants unlink", {r["name"] for r in unlink["permissions"]})
        # The restriction of the fixture only covers reading
        self.assertNotIn("sv restriction", {r["name"] for r in unlink["restrictions"]})

    def test_inactive_entries_are_ignored(self):
        self.restriction.active = False
        result = self.analyzer.analyze_record_rules(
            "res.partner.category", self.user_both.id, "read"
        )
        self.assertNotIn("sv restriction", {r["name"] for r in result["restrictions"]})

    def test_explain_access_decision_denied_at_model_level(self):
        self.assertFalse(self._engine_allows(self.internal_user, "ir.cron", "write"))
        result = self.analyzer.explain_access_decision(
            "ir.cron", self.internal_user.id, operation="write"
        )
        self.assertEqual(result["final_verdict"], "denied")
        self.assertFalse(result["model_access"]["has_access"])

    def test_explain_access_decision_conditional_without_record(self):
        # A restriction applies on reading: the records depend on its domain
        result = self.analyzer.explain_access_decision(
            "res.partner.category", self.user_both.id, operation="read"
        )
        self.assertEqual(result["final_verdict"], "conditional")

    def test_explain_access_decision_with_record(self):
        result = self.analyzer.explain_access_decision(
            "res.partner", self.internal_user.id, self.partner_a.id, "read"
        )
        self.assertEqual(result["final_verdict"], "allowed")
        self.assertTrue(result["simulation"]["has_access"])

    def test_simulate_user_access_no_record(self):
        result = self.analyzer.simulate_user_access(
            self.internal_user.id, "res.partner", 999999999, "read"
        )
        self.assertFalse(result["has_access"])
        self.assertEqual(result["error"], "record_not_found")

    def test_simulate_user_access_uses_target_user_companies(self):
        """The simulation depends on the target user, not on the admin's context."""
        allowed = self.analyzer.simulate_user_access(
            self.company_a_user.id, "res.partner", self.partner_a.id, "read"
        )
        self.assertTrue(allowed["has_access"])
        other_company = self.analyzer.simulate_user_access(
            self.company_a_user.id, "res.partner", self.partner_b.id, "read"
        )
        self.assertFalse(other_company["has_access"])
        self.assertEqual(other_company["error"], "record_rule_denied")

    # ------------------------------------------------------------------
    # Matrix
    # ------------------------------------------------------------------

    def test_access_matrix_is_empty_without_filters(self):
        uid, model_id = self.internal_user.id, self.ir_partner.id
        for args in ((), ([uid], None), (None, [model_id])):
            with self.subTest(args=args):
                result = self.analyzer.get_access_matrix(*args)
                self.assertEqual(result["cells"], {})

    def test_access_matrix_cells_match_odoo(self):
        users = self.internal_user | self.portal_user
        result = self.analyzer.get_access_matrix(
            users.ids, [self.ir_partner.id], ["read", "unlink"]
        )
        self.assertEqual(result["operations"], ["read", "unlink"])
        self.assertEqual(len(result["users"]), 2)
        self.assertEqual(len(result["cells"]), 4)
        for user in users:
            for operation in ("read", "unlink"):
                cell = result["cells"][f"{user.id},{self.ir_partner.id},{operation}"]
                self.assertEqual(
                    cell["has_access"],
                    self._engine_allows(user, "res.partner", operation),
                )

    def test_access_matrix_is_bounded(self):
        with self.assertRaises(UserError):
            self.analyzer.get_access_matrix(
                list(range(1, MAX_MATRIX_USERS + 2)), [self.ir_partner.id]
            )

    def test_get_user_accessible_models(self):
        uid = self.internal_user.id
        readable = {r["model"] for r in self.analyzer.get_user_accessible_models(uid)}
        self.assertIn("res.partner", readable)
        unlinkable = {
            r["model"] for r in self.analyzer.get_user_accessible_models(uid, "unlink")
        }
        self.assertNotIn("ir.cron", unlinkable)
        # Permissions of a group only count for the users of that group
        both = {
            r["model"]
            for r in self.analyzer.get_user_accessible_models(
                self.user_both.id, "unlink"
            )
        }
        self.assertIn("res.partner.category", both)

    # ------------------------------------------------------------------
    # Company specific access
    # ------------------------------------------------------------------

    def test_company_access_matrix_is_company_specific(self):
        matrix = self.analyzer.get_company_access_matrix(
            self.company_a_user.id,
            company_ids=[self.main_company.id, self.company_b.id],
            model_names=["res.partner"],
        )
        key = "%s,%s"
        cell_a = matrix["cells"][key % (self.main_company.id, self.ir_partner.id)]
        cell_b = matrix["cells"][key % (self.company_b.id, self.ir_partner.id)]

        # Company the user belongs to: its records are visible
        self.assertTrue(cell_a["company_allowed"])
        self.assertTrue(cell_a["acl_granted"])
        self.assertGreaterEqual(cell_a["visible_count"], 1)
        self.assertTrue(cell_a["has_access"])

        # Company the user does not belong to: records exist but are not
        # reachable, and the two cells are NOT computed with the same result
        self.assertFalse(cell_b["company_allowed"])
        self.assertGreaterEqual(cell_b["record_count"], 1)
        self.assertEqual(cell_b["visible_count"], 0)
        self.assertFalse(cell_b["has_access"])
        self.assertEqual(cell_b["verdict"], "denied")
        self.assertEqual(cell_b["reason"], "company_not_allowed")

    def test_company_access_matrix_unknown_model(self):
        with self.assertRaises(UserError):
            self.analyzer.get_company_access_matrix(
                self.company_a_user.id, model_names=["not.a.model"]
            )

    def test_analyze_multicompany_access(self):
        result = self.analyzer.analyze_multicompany_access(
            "res.partner", self.company_a_user.id, "read"
        )
        self.assertTrue(result["has_company_field"])
        self.assertEqual(
            [c["id"] for c in result["user_companies"]], self.main_company.ids
        )
        self.assertTrue(result["explanation"])
        # Company related entries are access entries, with their kind
        for rule in result["company_rules"]:
            self.assertIn(rule["kind"], ("permission", "restriction"))
            self.assertTrue(
                "company_id" in rule["domain"] or "company_ids" in rule["domain"]
            )

    # ------------------------------------------------------------------
    # Roles (optional dependency)
    # ------------------------------------------------------------------

    def test_analyze_user_roles(self):
        result = self.analyzer.analyze_user_roles(self.internal_user.id)
        if self.analyzer._is_base_user_role_installed():
            self.assertTrue(result["module_installed"])
        else:
            self.assertFalse(result["module_installed"])
            self.assertEqual(result["roles"], [])

    def test_analyze_model_access_with_roles(self):
        result = self.analyzer.analyze_model_access_with_roles(
            "res.partner", self.internal_user.id, "read"
        )
        self.assertTrue(result["has_access"])
        self.assertIn("module_installed", result["role_analysis"])

    # ------------------------------------------------------------------
    # Wizard
    # ------------------------------------------------------------------

    def test_wizard_analysis(self):
        wizard = (
            self.env["security.visualizer.analysis"]
            .with_user(self.admin_user)
            .create(
                {
                    "target_user_id": self.internal_user.id,
                    "target_model_id": self.ir_partner.id,
                    "operation": "read",
                }
            )
        )
        wizard.action_analyze()
        result = json.loads(wizard.analysis_result)
        self.assertTrue(result["model_access"]["has_access"])
        # ``has_access`` is a model method since Odoo 18: the field is named
        # ``access_allowed`` so that it does not shadow it.
        self.assertTrue(wizard.access_allowed)
        self.assertTrue(callable(wizard.has_access))
        self.assertIn("security_analysis_summary", wizard.analysis_summary_html)

    def test_wizard_summary_escapes_html(self):
        wizard = (
            self.env["security.visualizer.analysis"]
            .with_user(self.admin_user)
            .create(
                {
                    "target_user_id": self.internal_user.id,
                    "target_model_id": self.ir_partner.id,
                }
            )
        )
        wizard.analysis_result = json.dumps(
            {
                "verdict_explanation": "<script>alert(1)</script>",
                "record_rules": {
                    "explanation": "x",
                    "rules": [{"name": "<b>name</b>", "domain": "<i>domain</i>"}],
                },
            }
        )
        html = str(wizard.analysis_summary_html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>name</b>", html)
        self.assertNotIn("<i>domain</i>", html)
        self.assertIn("&lt;script&gt;", html)
