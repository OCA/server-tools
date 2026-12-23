# Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import logging

from odoo import api, models
from odoo.exceptions import AccessError, MissingError, UserError

_logger = logging.getLogger(__name__)

OPERATIONS = ("create", "read", "write", "unlink")

# ``ir.access.operation`` holds a subset of the letters "crud"
OPERATION_LETTER = {"create": "c", "read": "r", "write": "u", "unlink": "d"}

# Hard limits so that a single RPC cannot ask the server for a huge matrix.
MAX_MATRIX_USERS = 50
MAX_MATRIX_MODELS = 100

# Models inspected by the company access matrix when none are requested.
DEFAULT_COMPANY_MODELS = (
    "sale.order",
    "purchase.order",
    "account.move",
    "stock.picking",
    "project.project",
    "hr.employee",
)


class SecurityAnalyzer(models.AbstractModel):
    """Core security analysis logic.

    Odoo 20 replaced ``ir.model.access`` and ``ir.rule`` by ``ir.access``:

    * an access WITH a group is a *permission*: the users of the group (and of
      the groups implying it) may perform the operations on the records
      matching its domain (no domain: all the records);
    * an access WITHOUT a group is a *restriction* applying to every user.

    A user can perform an operation on a record if one permission applying to
    the user allows it (permissions are OR-ed) AND every restriction allows it
    (restrictions are AND-ed). Without any permission there is no access: the
    absence of restriction does not grant anything.

    SECURITY: ACLs and menu visibility do not protect public methods of an
    abstract model, they can be called by any authenticated user through RPC.
    Every public method (no leading underscore) therefore starts with
    ``_check_analyzer_access()`` and only works for Settings administrators.
    The analysis relies on ``sudo()`` to read the security configuration, so
    this guard must never be removed or bypassed.
    """

    _name = "security.analyzer"
    _description = "Security Analysis Logic"

    # ------------------------------------------------------------------
    # Guards and input validation
    # ------------------------------------------------------------------

    @api.model
    def _check_analyzer_access(self):
        """Only Settings administrators may inspect the security setup."""
        if not self.env.is_system():
            raise AccessError(
                self.env._(
                    "Only Settings administrators can use the security analyzer."
                )
            )

    @api.model
    def _check_operation(self, operation):
        if operation not in OPERATIONS:
            raise UserError(
                self.env._(
                    "Invalid operation '%(operation)s'. Expected one of: %(allowed)s.",
                    operation=operation,
                    allowed=", ".join(OPERATIONS),
                )
            )
        return operation

    @api.model
    def _get_model_name(self, model_name):
        if not isinstance(model_name, str) or model_name not in self.env:
            raise UserError(self.env._("Unknown model '%s'.", model_name))
        return model_name

    @api.model
    def _get_user(self, user_id):
        if not isinstance(user_id, int) or isinstance(user_id, bool):
            raise UserError(self.env._("Invalid user id."))
        user = self.env["res.users"].browse(user_id).exists()
        if not user:
            raise UserError(self.env._("User %s does not exist.", user_id))
        return user

    @api.model
    def _get_record_id(self, record_id):
        if not record_id:
            return None
        if not isinstance(record_id, int) or isinstance(record_id, bool):
            raise UserError(self.env._("Invalid record id."))
        if record_id < 0:
            raise UserError(self.env._("Invalid record id."))
        return record_id

    @api.model
    def _clean_ids(self, ids):
        if not ids:
            return []
        if not isinstance(ids, list | tuple) or not all(
            isinstance(i, int) and not isinstance(i, bool) for i in ids
        ):
            raise UserError(self.env._("Expected a list of record ids."))
        return list(ids)

    @api.model
    def _is_base_user_role_installed(self):
        """Check if base_user_role module is installed"""
        return "res.users.role" in self.env

    # ------------------------------------------------------------------
    # ir.access entries
    # ------------------------------------------------------------------

    @api.model
    def _get_access_entries(self, model_name):
        """Active ``ir.access`` entries of a model (inactive ones are ignored)."""
        return (
            self.env["ir.access"].sudo().search([("model_id.model", "=", model_name)])
        )

    @api.model
    def _is_superuser(self, user):
        """Odoo does not evaluate ``ir.access`` for the superuser."""
        return user == self.env.ref("base.user_root")

    @api.model
    def _access_entry_info(self, access, user_group_ids, operation):
        """Describe an ``ir.access`` entry for ``operation`` and a user.

        ``user_group_ids`` are the groups of the user, implied groups included.
        """
        group = access.group_id
        return {
            "id": access.id,
            "name": access.name,
            "model": access.model_id.model,
            "kind": "permission" if group else "restriction",
            "group": group.display_name
            if group
            else self.env._("All users (restriction)"),
            "group_id": group.id if group else False,
            "operation": access.operation,
            "domain": (access.domain or "").strip(),
            "covers_operation": OPERATION_LETTER[operation] in access.operation,
            "applies_to_user": not group or group.id in user_group_ids,
        }

    @api.model
    def _analyze_model_access(self, model_name, user, operation, entries=None):
        """Model-level access: does the user hold a permission for the operation?

        Domains are not evaluated here, only record-level analysis does: a
        permission with a domain still gives access to the model. Permissions
        are additive, a permission not covering the operation never revokes
        what another one grants. Models inheriting from parent models
        (``_inherits``) also require the access on their parents.
        """
        if entries is None:
            entries = self._get_access_entries(model_name)
        user_group_ids = set(user.all_group_ids.ids)

        access_entries = []
        granting_rules = []
        non_granting_rules = []
        for access in entries:
            info = self._access_entry_info(access, user_group_ids, operation)
            info["grants_access"] = (
                info["kind"] == "permission"
                and info["applies_to_user"]
                and info["covers_operation"]
            )
            access_entries.append(info)
            if info["grants_access"]:
                granting_rules.append(info)
            elif info["kind"] == "permission" and info["applies_to_user"]:
                non_granting_rules.append(info)

        values = {"user": user.name, "operation": operation, "model": model_name}
        parent_denied = None
        if self._is_superuser(user):
            has_access = True
            reason = "implicit_superuser"
            explanation = self.env._(
                "User '%(user)s' is the superuser: access rights are not checked.",
                **values,
            )
        elif granting_rules:
            has_access = True
            reason = "granted"
            explanation = self.env._(
                "User '%(user)s' has %(operation)s access to model"
                " '%(model)s' via %(count)d permission(s).",
                **values,
                count=len(granting_rules),
            )
            for parent_model in self.env[model_name]._inherits:
                parent = self._analyze_model_access(parent_model, user, operation)
                if not parent["has_access"]:
                    parent_denied = parent_model
                    break
            if parent_denied:
                has_access = False
                reason = "parent_model_denied"
                explanation = self.env._(
                    "User '%(user)s' does NOT have %(operation)s access to model"
                    " '%(model)s': the model inherits from '%(parent)s' and the"
                    " user has no %(operation)s access to it.",
                    **values,
                    parent=parent_denied,
                )
        else:
            has_access = False
            if non_granting_rules:
                reason = "not_granted"
                explanation = self.env._(
                    "User '%(user)s' does NOT have %(operation)s access to model"
                    " '%(model)s': none of the %(count)d permission(s) applying to"
                    " the user covers it.",
                    **values,
                    count=len(non_granting_rules),
                )
            elif any(e["kind"] == "permission" for e in access_entries):
                reason = "no_applicable_rule"
                explanation = self.env._(
                    "User '%(user)s' does NOT have %(operation)s access to model"
                    " '%(model)s': none of the permissions defined for this model"
                    " applies to the user's groups.",
                    **values,
                )
            else:
                reason = "no_rule_defined"
                explanation = self.env._(
                    "User '%(user)s' does NOT have %(operation)s access to model"
                    " '%(model)s': no permission is defined for this model.",
                    **values,
                )

        return {
            "has_access": has_access,
            "reason": reason,
            "access_entries": access_entries,
            "granting_rules": granting_rules,
            "non_granting_rules": non_granting_rules,
            "explanation": explanation,
            "operation": operation,
            "user": user.name,
            "model": model_name,
        }

    @api.model
    def analyze_model_access(self, model_name, user_id, operation="read"):
        """Analyze the permissions (``ir.access``) of a user on a model.

        Args:
            model_name (str): Technical model name (e.g., 'sale.order')
            user_id (int): User ID to check
            operation (str): One of 'read', 'write', 'create', 'unlink'

        Returns:
            dict: {
                'has_access': bool,
                'reason': str,
                'access_entries': every entry of the model, flagged with
                    'applies_to_user' and 'grants_access',
                'granting_rules': permissions applying to the user that
                    cover the operation,
                'non_granting_rules': permissions applying to the user that
                    do NOT cover it (they do not revoke anything),
                'explanation': str,
                'operation': str,
            }
        """
        self._check_analyzer_access()
        self._check_operation(operation)
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        return self._analyze_model_access(model_name, user, operation)

    # ------------------------------------------------------------------
    # Record level: domains of permissions (OR) and restrictions (AND)
    # ------------------------------------------------------------------

    @api.model
    def _analyze_record_rules(self, model_name, user, operation):
        user_group_ids = set(user.all_group_ids.ids)
        permissions = []
        restrictions = []
        for access in self._get_access_entries(model_name):
            info = self._access_entry_info(access, user_group_ids, operation)
            if not info["covers_operation"] or not info["applies_to_user"]:
                continue
            if info["kind"] == "restriction":
                restrictions.append(info)
            else:
                permissions.append(info)

        explanation_parts = []
        if restrictions:
            explanation_parts.append(
                self.env._(
                    "%d restriction(s) apply to every user"
                    " (ALL must be satisfied - AND logic)",
                    len(restrictions),
                )
            )
        if permissions:
            explanation_parts.append(
                self.env._(
                    "%d permission(s) apply through the user's groups (ANY one"
                    " satisfied is enough - OR logic, a permission without"
                    " domain covers all the records)",
                    len(permissions),
                )
            )
        if not restrictions and not permissions:
            explanation_parts.append(
                self.env._("No access entry applies to this model and operation")
            )

        return {
            "rules": restrictions + permissions,
            "restrictions": restrictions,
            "permissions": permissions,
            "explanation": ". ".join(explanation_parts) + ".",
            "user": user.name,
            "model": model_name,
            "operation": operation,
        }

    @api.model
    def analyze_record_rules(self, model_name, user_id, operation="read"):
        """Analyze the record-level conditions of a user on a model.

        Returns:
            dict: {
                'rules': every entry applying to the user for the operation,
                'restrictions': entries without group (AND logic),
                'permissions': entries of the user's groups, each one with an
                    optional domain (OR logic),
                'explanation': str
            }
        """
        self._check_analyzer_access()
        self._check_operation(operation)
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        return self._analyze_record_rules(model_name, user, operation)

    # ------------------------------------------------------------------
    # Simulation on a real record
    # ------------------------------------------------------------------

    @api.model
    def _simulate_user_access(self, user, model_name, record_id, operation):
        try:
            record = self.env[model_name].browse(record_id).exists()
            if not record:
                return {
                    "has_access": False,
                    "explanation": self.env._(
                        "Record ID %(record_id)d does not exist in model '%(model)s'",
                        record_id=record_id,
                        model=model_name,
                    ),
                    "error": "record_not_found",
                }

            # Simulate as the target user. The companies allowed in the
            # context of the administrator running the analysis must not leak
            # into the simulation, the target user's own companies are used.
            record_as_user = record.with_user(user).with_context(
                allowed_company_ids=user.company_ids.ids
            )

            # ``has_access`` on an empty recordset only evaluates the
            # model-level permissions, ``check_access`` then evaluates
            # permissions and restrictions on the record itself.
            if not record_as_user.browse().has_access(operation):
                return {
                    "has_access": False,
                    "explanation": self.env._(
                        "Model-level access denied for the '%s' operation.", operation
                    ),
                    "error": "model_access_denied",
                }

            try:
                record_as_user.check_access(operation)
            except AccessError as e:
                return {
                    "has_access": False,
                    "explanation": self.env._("Record-level access denied: %s", str(e)),
                    "error": "record_rule_denied",
                }
            return {
                "has_access": True,
                "explanation": self.env._(
                    "User '%(user)s' has %(operation)s access"
                    " to record #%(record_id)d of model '%(model)s'",
                    user=user.name,
                    operation=operation,
                    record_id=record_id,
                    model=model_name,
                ),
                "error": None,
            }
        except (UserError, MissingError, ValueError) as e:
            _logger.warning("Error simulating user access: %s", e)
            return {
                "has_access": False,
                "explanation": self.env._("Simulation error: %s", str(e)),
                "error": "simulation_error",
            }

    @api.model
    def simulate_user_access(self, user_id, model_name, record_id, operation="read"):
        """Simulate access check for a specific user and record (read-only)."""
        self._check_analyzer_access()
        self._check_operation(operation)
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        record_id = self._get_record_id(record_id)
        if not record_id:
            raise UserError(self.env._("A record id is required for the simulation."))
        return self._simulate_user_access(user, model_name, record_id, operation)

    # ------------------------------------------------------------------
    # Aggregated explanations
    # ------------------------------------------------------------------

    @api.model
    def explain_access_decision(
        self, model_name, user_id, record_id=None, operation="read"
    ):
        """Comprehensive explanation of an access decision.

        Args:
            model_name (str): Technical model name
            user_id (int): User ID
            record_id (int, optional): Specific record ID to check
            operation (str): Operation to check

        Returns:
            dict: Complete analysis with step-by-step explanation
        """
        self._check_analyzer_access()
        self._check_operation(operation)
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        record_id = self._get_record_id(record_id)

        model_access = self._analyze_model_access(model_name, user, operation)
        record_rules = self._analyze_record_rules(model_name, user, operation)
        simulation_result = None
        if record_id:
            simulation_result = self._simulate_user_access(
                user, model_name, record_id, operation
            )

        # Without any permission without domain, or with a restriction, the
        # records of the user depend on domains.
        has_unconditional_permission = any(
            not permission["domain"] for permission in record_rules["permissions"]
        )
        has_conditions = bool(
            record_rules["restrictions"] or not has_unconditional_permission
        )

        if not model_access["has_access"]:
            final_verdict = "denied"
            verdict_explanation = self.env._(
                "Access DENIED: User lacks model-level %s permission", operation
            )
        elif has_conditions:
            if simulation_result:
                final_verdict = (
                    "allowed" if simulation_result["has_access"] else "denied"
                )
                verdict_explanation = simulation_result["explanation"]
            else:
                final_verdict = "conditional"
                verdict_explanation = self.env._(
                    "Model access granted, but domains apply. Specific records"
                    " may be filtered."
                )
        else:
            final_verdict = "allowed"
            verdict_explanation = self.env._(
                "Access ALLOWED: User has model permission and no domain"
                " restricts the records"
            )

        return {
            "model_access": model_access,
            "record_rules": record_rules,
            "simulation": simulation_result,
            "final_verdict": final_verdict,
            "verdict_explanation": verdict_explanation,
            "steps": [
                {
                    "step": 1,
                    "title": self.env._("Model-Level Access (permissions)"),
                    "result": self.env._("Allowed")
                    if model_access["has_access"]
                    else self.env._("Denied"),
                    "details": model_access["explanation"],
                },
                {
                    "step": 2,
                    "title": self.env._("Record-Level Conditions"),
                    "result": self.env._("No entries")
                    if not record_rules["rules"]
                    else self.env._("%d entries apply", len(record_rules["rules"])),
                    "details": record_rules["explanation"],
                },
            ],
        }

    @api.model
    def _crud_summary(self, user, model_name):
        entries = self._get_access_entries(model_name)
        labels = {
            "create": self.env._("Create"),
            "read": self.env._("Read"),
            "write": self.env._("Write/Update"),
            "unlink": self.env._("Delete"),
        }
        operations = {}
        summary_table = []
        has_non_granting_alongside_granting = False

        for operation in OPERATIONS:
            analysis = self._analyze_model_access(model_name, user, operation, entries)
            granting = [
                {"name": r["group"], "rule_name": r["name"]}
                for r in analysis["granting_rules"]
            ]
            non_granting = [
                {"name": r["group"], "rule_name": r["name"]}
                for r in analysis["non_granting_rules"]
            ]
            if granting and non_granting:
                has_non_granting_alongside_granting = True
            operations[operation] = {
                "allowed": analysis["has_access"],
                "reason": analysis["reason"],
                "granting_groups": granting,
                "non_granting_groups": non_granting,
                "explanation": analysis["explanation"],
            }
            summary_table.append(
                {
                    "operation": operation,
                    "operation_display": labels[operation],
                    "allowed": analysis["has_access"],
                    "reason": analysis["reason"],
                    "granting_count": len(granting),
                    "non_granting_count": len(non_granting),
                    "verdict": self.env._("Allowed")
                    if analysis["has_access"]
                    else self.env._("Denied"),
                }
            )

        additive_note = False
        if has_non_granting_alongside_granting:
            additive_note = self.env._(
                "Some permissions applying to this user do not cover every"
                " operation. This is not a conflict: permissions are additive, a"
                " permission that does not cover an operation never revokes what"
                " another one grants."
            )

        return {
            "user": user.name,
            "user_id": user.id,
            "model": model_name,
            "operations": operations,
            "summary_table": summary_table,
            "additive_note": additive_note,
            "odoo_logic_explanation": self.env._(
                "Odoo Access Control Logic (ir.access):\n"
                "1. Permissions (entries with a group) are additive. An operation"
                " is allowed if at least one permission applying to the user,"
                " through one of the user's groups, covers it. Without any"
                " permission there is no access.\n"
                "2. On records, the domains of the permissions use OR logic (any"
                " one can grant, no domain means all records) and the"
                " restrictions (entries without group) use AND logic: all of"
                " them must be satisfied, in addition to the permissions."
            ),
        }

    @api.model
    def analyze_crud_summary(self, model_name, user_id):
        """Permission verdict for the four CRUD operations of a model.

        For each operation, the permissions applying to the user are split in
        those that cover it and those that do not. The user is allowed as soon
        as one covers it, the others are only reported for information, they
        are not conflicts.
        """
        self._check_analyzer_access()
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        return self._crud_summary(user, model_name)

    @api.model
    def get_access_overview(self, model_name, user_id, record_id=None):
        """Everything the analyzer screen needs, in a single round trip.

        Returns:
            dict: {
                'crud_summary': see analyze_crud_summary(),
                'record_rules_per_op': {operation: analyze_record_rules()},
                'simulations': {operation: simulate_user_access()} or None
                    when no record id is given,
            }
        """
        self._check_analyzer_access()
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        record_id = self._get_record_id(record_id)

        simulations = None
        if record_id:
            simulations = {
                op: self._simulate_user_access(user, model_name, record_id, op)
                for op in OPERATIONS
            }
        return {
            "crud_summary": self._crud_summary(user, model_name),
            "record_rules_per_op": {
                op: self._analyze_record_rules(model_name, user, op)
                for op in OPERATIONS
            },
            "simulations": simulations,
        }

    # ------------------------------------------------------------------
    # Matrices and listings
    # ------------------------------------------------------------------

    @api.model
    def get_access_matrix(self, user_ids=None, model_ids=None, operations=None):
        """Generate access matrix for multiple users and models.

        Args:
            user_ids (list, optional): List of user IDs.
                If None or empty, return empty matrix.
            model_ids (list, optional): List of ir.model IDs.
                If None or empty, return empty matrix.
            operations (list, optional): List of operations.
                Default: ['create', 'read', 'write', 'unlink']

        Returns:
            dict: Matrix data structure for visualization
        """
        self._check_analyzer_access()
        operations = list(operations) if operations else list(OPERATIONS)
        for operation in operations:
            self._check_operation(operation)

        user_ids = self._clean_ids(user_ids)
        model_ids = self._clean_ids(model_ids)
        if len(user_ids) > MAX_MATRIX_USERS or len(model_ids) > MAX_MATRIX_MODELS:
            raise UserError(
                self.env._(
                    "The access matrix is limited to %(users)d users and"
                    " %(models)d models.",
                    users=MAX_MATRIX_USERS,
                    models=MAX_MATRIX_MODELS,
                )
            )

        users = self.env["res.users"].browse(user_ids).exists()
        ir_models = self.env["ir.model"].browse(model_ids).exists()

        matrix = {
            "users": [{"id": u.id, "name": u.name, "login": u.login} for u in users],
            "models": [
                {"id": m.id, "name": m.name, "model": m.model} for m in ir_models
            ],
            "operations": operations,
            "cells": {},  # Key: "user_id,model_id,operation" -> cell dict
        }

        for ir_model in ir_models:
            if ir_model.model not in self.env:
                continue
            # The entries do not depend on the user: read them once per model
            entries = self._get_access_entries(ir_model.model)
            for user in users:
                for operation in operations:
                    analysis = self._analyze_model_access(
                        ir_model.model, user, operation, entries
                    )
                    key = f"{user.id},{ir_model.id},{operation}"
                    matrix["cells"][key] = {
                        "has_access": analysis["has_access"],
                        "reason": analysis["reason"],
                        "rule_count": sum(
                            1
                            for e in analysis["access_entries"]
                            if e["applies_to_user"]
                        ),
                    }
        return matrix

    @api.model
    def get_user_accessible_models(self, user_id, operation="read"):
        """List all models a user can access through permissions.

        Returns:
            list: List of accessible model names with details
        """
        self._check_analyzer_access()
        self._check_operation(operation)
        user = self._get_user(user_id)
        user_group_ids = set(user.all_group_ids.ids)
        letter = OPERATION_LETTER[operation]

        accessible_models = {}
        for access in self.env["ir.access"].sudo().search([("group_id", "!=", False)]):
            if letter not in access.operation:
                continue
            if access.group_id.id not in user_group_ids:
                continue
            model_name = access.model_id.model
            if model_name not in accessible_models:
                accessible_models[model_name] = {
                    "model": model_name,
                    "name": access.model_id.name,
                    "access_rules": [],
                }
            accessible_models[model_name]["access_rules"].append(access.name)

        return list(accessible_models.values())

    # ------------------------------------------------------------------
    # Multi-company
    # ------------------------------------------------------------------

    @api.model
    def _analyze_multicompany_access(self, user, model_name, operation):
        user_companies = user.company_ids
        current_company = user.company_id
        has_company_field = "company_id" in self.env[model_name]._fields
        user_group_ids = set(user.all_group_ids.ids)

        # Heuristic: an entry is considered company related when its domain
        # mentions the company.
        company_rules = []
        for access in self._get_access_entries(model_name):
            info = self._access_entry_info(access, user_group_ids, operation)
            if not info["covers_operation"] or not info["applies_to_user"]:
                continue
            domain = info["domain"]
            if "company_id" not in domain and "company_ids" not in domain:
                continue
            company_rules.append(info)

        companies = [
            {"id": c.id, "name": c.name, "is_current": c.id == current_company.id}
            for c in user_companies
        ]
        return {
            "user": user.name,
            "user_id": user.id,
            "model": model_name,
            "operation": operation,
            "has_company_field": has_company_field,
            "user_companies": companies,
            "current_company": {"id": current_company.id, "name": current_company.name},
            "company_rules": company_rules,
            "accessible_companies": companies if has_company_field else [],
            "explanation": self._generate_multicompany_explanation(
                user, model_name, has_company_field, company_rules, user_companies
            ),
        }

    @api.model
    def analyze_multicompany_access(self, model_name, user_id, operation="read"):
        """Analyze multi-company security for a user on a model.

        Returns:
            dict: Multi-company analysis with company-specific entries
        """
        self._check_analyzer_access()
        self._check_operation(operation)
        model_name = self._get_model_name(model_name)
        user = self._get_user(user_id)
        return self._analyze_multicompany_access(user, model_name, operation)

    @api.model
    def _generate_multicompany_explanation(
        self, user, model_name, has_company_field, company_rules, user_companies
    ):
        """Generate human-readable explanation of multi-company access"""
        parts = [
            self.env._(
                "User '%(user)s' belongs to %(count)d company/companies.",
                user=user.name,
                count=len(user_companies),
            )
        ]
        if not has_company_field:
            parts.append(
                self.env._(
                    "Model '%s' does not have a company_id field"
                    " (company-independent).",
                    model_name,
                )
            )
        elif company_rules:
            parts.append(
                self.env._(
                    "Model '%(model)s' has a company_id field and %(count)d"
                    " company-related access entry(ies) apply, so access to its"
                    " records is restricted by company.",
                    model=model_name,
                    count=len(company_rules),
                )
            )
        else:
            parts.append(
                self.env._(
                    "Model '%s' has a company_id field but no company-related"
                    " access entry applies to this user: records are not"
                    " restricted by company.",
                    model_name,
                )
            )
        return " ".join(parts)

    @api.model
    def _analyze_company_cell(self, user, company, model_name, company_rules):
        """Company-specific access of a user to the records of ONE company.

        Counts the records of the company that exist and the ones the user
        really sees (permissions + restrictions), with ``company`` as the only
        active company.
        """
        company_allowed = company in user.company_ids
        access = self._analyze_model_access(model_name, user, "read")
        cell = {
            "has_access": False,
            "verdict": "denied",
            "reason": "",
            "company_allowed": company_allowed,
            "acl_granted": access["has_access"],
            "company_rules": company_rules,
            "record_count": 0,
            "visible_count": 0,
        }
        domain = [("company_id", "=", company.id)]
        try:
            model = self.env[model_name].with_context(active_test=False)
            cell["record_count"] = model.sudo().search_count(domain)
            if not company_allowed:
                cell["reason"] = "company_not_allowed"
                return cell
            if not access["has_access"]:
                cell["reason"] = "no_acl"
                return cell
            as_user = model.with_user(user).with_context(
                allowed_company_ids=[company.id]
            )
            cell["visible_count"] = as_user.search_count(domain)
        except (AccessError, UserError, ValueError) as e:
            _logger.warning("Company access analysis failed for %s: %s", model_name, e)
            cell["reason"] = "error"
            cell["error"] = str(e)
            return cell

        total, visible = cell["record_count"], cell["visible_count"]
        if visible == total:
            cell["verdict"] = "allowed"
            cell["reason"] = "no_records" if not total else "all_visible"
        elif visible:
            cell["verdict"] = "partial"
            cell["reason"] = "record_rules"
        else:
            cell["verdict"] = "denied"
            cell["reason"] = "record_rules"
        cell["has_access"] = cell["verdict"] != "denied"
        return cell

    @api.model
    def get_company_access_matrix(self, user_id, company_ids=None, model_names=None):
        """Generate the company-specific read access of a user.

        For each (company, model) cell the user's membership of the company,
        the read permission and the restrictions are evaluated, and the
        records of that company are counted both as they exist and as the
        user sees them. ``has_access`` is therefore about records of that
        company, not only about the user belonging to it.

        Args:
            user_id (int): User ID
            company_ids (list, optional): Companies to analyze
                (default: the user's companies)
            model_names (list, optional): Models to analyze
                (default: a list of common multi-company models)

        Returns:
            dict: Matrix data showing access per company
        """
        self._check_analyzer_access()
        user = self._get_user(user_id)
        company_ids = self._clean_ids(company_ids)
        if company_ids:
            companies = self.env["res.company"].browse(company_ids).exists()
        else:
            companies = user.company_ids

        if model_names:
            model_names = [self._get_model_name(name) for name in model_names]
        else:
            # Defaults belong to optional apps: skip the ones not installed
            model_names = [name for name in DEFAULT_COMPANY_MODELS if name in self.env]

        models_with_company = []
        for model_name in model_names:
            if "company_id" not in self.env[model_name]._fields:
                continue
            ir_model = (
                self.env["ir.model"]
                .sudo()
                .search([("model", "=", model_name)], limit=1)
            )
            if ir_model:
                models_with_company.append(
                    {"id": ir_model.id, "name": ir_model.name, "model": model_name}
                )

        matrix = {
            "user": {"id": user.id, "name": user.name},
            "companies": [{"id": c.id, "name": c.name} for c in companies],
            "models": models_with_company,
            "cells": {},  # Key: "company_id,model_id" -> cell dict
        }
        for model_dict in models_with_company:
            company_rules = len(
                self._analyze_multicompany_access(user, model_dict["model"], "read")[
                    "company_rules"
                ]
            )
            for company in companies:
                key = f"{company.id},{model_dict['id']}"
                matrix["cells"][key] = self._analyze_company_cell(
                    user, company, model_dict["model"], company_rules
                )
        return matrix

    # ------------------------------------------------------------------
    # Roles (optional, requires base_user_role)
    # ------------------------------------------------------------------

    @api.model
    def analyze_user_roles(self, user_id):
        """Analyze user's roles if base_user_role module is installed.

        Returns:
            dict: Role analysis with groups granted by each role
        """
        self._check_analyzer_access()
        if not self._is_base_user_role_installed():
            return {
                "module_installed": False,
                "roles": [],
                "role_count": 0,
                "explanation": self.env._(
                    "Module 'base_user_role' is not installed."
                    " Install it to use role-based access"
                    " analysis."
                ),
            }

        user = self._get_user(user_id)
        user_roles = (
            self.env["res.users.role"]
            .sudo()
            .search([("line_ids.user_id", "=", user.id)])
        )

        roles_data = []
        all_groups_from_roles = self.env["res.groups"]
        for role in user_roles:
            role_groups = role.group_id + role.implied_ids
            all_groups_from_roles |= role_groups
            roles_data.append(
                {
                    "id": role.id,
                    "name": role.name,
                    "groups": [
                        {"id": g.id, "name": g.display_name} for g in role_groups
                    ],
                    "group_count": len(role_groups),
                }
            )

        # Groups granted directly (not through roles)
        direct_groups = user.group_ids - all_groups_from_roles

        return {
            "module_installed": True,
            "user": user.name,
            "user_id": user.id,
            "roles": roles_data,
            "role_count": len(user_roles),
            "groups_from_roles": [
                {"id": g.id, "name": g.display_name} for g in all_groups_from_roles
            ],
            "direct_groups": [
                {"id": g.id, "name": g.display_name} for g in direct_groups
            ],
            "total_groups": len(user.all_group_ids),
            "explanation": self._generate_role_explanation(
                user, user_roles, all_groups_from_roles, direct_groups
            ),
        }

    @api.model
    def _generate_role_explanation(self, user, roles, groups_from_roles, direct_groups):
        """Generate human-readable explanation of role-based access"""
        explanation_parts = []

        if roles:
            explanation_parts.append(
                self.env._(
                    "User '%(user)s' has %(count)d role(s) assigned.",
                    user=user.name,
                    count=len(roles),
                )
            )
            explanation_parts.append(
                self.env._(
                    "These roles grant %(count)d group(s) in total.",
                    count=len(groups_from_roles),
                )
            )
        else:
            explanation_parts.append(
                self.env._("User '%(user)s' has no roles assigned.", user=user.name)
            )

        if direct_groups:
            explanation_parts.append(
                self.env._(
                    "Additionally, user has %(count)d group(s)"
                    " assigned directly (not through roles).",
                    count=len(direct_groups),
                )
            )

        explanation_parts.append(
            self.env._(
                "Total effective groups: %(count)d", count=len(user.all_group_ids)
            )
        )
        return " ".join(explanation_parts)

    @api.model
    def analyze_model_access_with_roles(self, model_name, user_id, operation="read"):
        """Extended model access analysis that includes role information."""
        base_analysis = self.analyze_model_access(model_name, user_id, operation)

        if not self._is_base_user_role_installed():
            base_analysis["role_analysis"] = {
                "module_installed": False,
                "roles_granting_access": [],
            }
            return base_analysis

        user = self._get_user(user_id)
        user_roles = (
            self.env["res.users.role"]
            .sudo()
            .search([("line_ids.user_id", "=", user.id)])
        )

        roles_granting_access = []
        for role in user_roles:
            role_group_ids = (role.group_id + role.implied_ids).ids
            for rule in base_analysis["granting_rules"]:
                if (
                    rule["group_id"]
                    and rule["group_id"] in role_group_ids
                    and role.id not in [r["id"] for r in roles_granting_access]
                ):
                    roles_granting_access.append(
                        {
                            "id": role.id,
                            "name": role.name,
                            "grants_via_group": rule["group"],
                        }
                    )

        base_analysis["role_analysis"] = {
            "module_installed": True,
            "roles_granting_access": roles_granting_access,
            "explanation": self._generate_role_access_explanation(
                roles_granting_access, base_analysis["has_access"]
            ),
        }
        return base_analysis

    @api.model
    def _generate_role_access_explanation(self, roles_granting_access, has_access):
        """Generate explanation of role-based access grants"""
        if not has_access:
            return self.env._(
                "User does not have access (no roles grant the required permission)."
            )
        if not roles_granting_access:
            return self.env._(
                "Access granted through direct group membership (not via roles)."
            )
        return self.env._(
            "Access granted through %(count)d role(s): %(roles)s",
            count=len(roles_granting_access),
            roles=", ".join(r["name"] for r in roles_granting_access),
        )

    @api.model
    def explain_access_decision_with_roles(
        self, model_name, user_id, record_id=None, operation="read"
    ):
        """Comprehensive explanation including role information."""
        explanation = self.explain_access_decision(
            model_name, user_id, record_id, operation
        )

        if self._is_base_user_role_installed():
            role_analysis = self.analyze_user_roles(user_id)
            model_access_with_roles = self.analyze_model_access_with_roles(
                model_name, user_id, operation
            )

            explanation["role_analysis"] = role_analysis
            explanation["model_access"]["role_details"] = model_access_with_roles.get(
                "role_analysis", {}
            )

            if role_analysis["role_count"] > 0:
                explanation["steps"].insert(
                    0,
                    {
                        "step": 0,
                        "title": self.env._("User Roles"),
                        "result": self.env._(
                            "%d roles assigned", role_analysis["role_count"]
                        ),
                        "details": role_analysis["explanation"],
                    },
                )
        return explanation
