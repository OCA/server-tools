# Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import json

from markupsafe import Markup

from odoo import api, fields, models


class SecurityVisualizerAnalysis(models.TransientModel):
    """Transient model for storing analysis sessions (temporary)"""

    _name = "security.visualizer.analysis"
    _description = "Security Analysis Session"

    # Analysis parameters
    target_user_id = fields.Many2one("res.users", required=True)
    target_model_id = fields.Many2one("ir.model", required=True)
    target_record_id = fields.Integer("Record ID")
    operation = fields.Selection(
        [
            ("read", "Read"),
            ("write", "Write"),
            ("create", "Create"),
            ("unlink", "Delete"),
        ],
        default="read",
        required=True,
    )

    # Results (computed/stored as JSON)
    analysis_result = fields.Text("Analysis Result (JSON)", readonly=True)
    access_allowed = fields.Boolean(
        compute="_compute_access_allowed",
        store=False,
    )
    analysis_summary_html = fields.Html("Analysis Summary", compute="_compute_summary")

    @api.depends("analysis_result")
    def _compute_access_allowed(self):
        """Extract has_access from JSON result"""
        for record in self:
            if record.analysis_result:
                try:
                    result = json.loads(record.analysis_result)
                    record.access_allowed = result.get("final_verdict") == "allowed"
                except ValueError:
                    record.access_allowed = False
            else:
                record.access_allowed = False

    @api.depends("analysis_result")
    def _compute_summary(self):
        """Generate HTML summary from JSON result.

        Rule names and domains are data entered by users: every value is
        escaped by ``Markup`` formatting before being put in the HTML.
        """
        for record in self:
            if not record.analysis_result:
                record.analysis_summary_html = Markup("<p>%s</p>") % self.env._(
                    "No analysis performed yet."
                )
                continue

            try:
                result = json.loads(record.analysis_result)
            except ValueError as e:
                record.analysis_summary_html = Markup("<p>%s</p>") % (
                    self.env._("Error parsing analysis: %s", e)
                )
                continue

            parts = [
                Markup('<div class="security_analysis_summary"><h3>%s</h3>')
                % result.get("verdict_explanation", "")
            ]

            model_access = result.get("model_access")
            if model_access:
                parts.append(
                    Markup("<h4>%s</h4><p>%s</p>")
                    % (self.env._("Model Access:"), model_access.get("explanation", ""))
                )

            record_rules = result.get("record_rules")
            if record_rules:
                parts.append(
                    Markup("<h4>%s</h4><p>%s</p>")
                    % (
                        self.env._("Record-Level Conditions:"),
                        record_rules.get("explanation", ""),
                    )
                )
                if record_rules.get("rules"):
                    parts.append(Markup("<ul>"))
                    for rule in record_rules["rules"]:
                        parts.append(
                            Markup("<li><strong>%s</strong>: %s</li>")
                            % (rule["name"], rule["domain"])
                        )
                    parts.append(Markup("</ul>"))

            parts.append(Markup("</div>"))
            record.analysis_summary_html = Markup("").join(parts)

    def action_analyze(self):
        """Perform the analysis and store results"""
        self.ensure_one()

        analyzer = self.env["security.analyzer"]
        model_name = self.target_model_id.model

        if self.target_record_id:
            result = analyzer.explain_access_decision(
                model_name,
                self.target_user_id.id,
                self.target_record_id,
                self.operation,
            )
        else:
            # Just model and rules analysis, no specific record
            model_access = analyzer.analyze_model_access(
                model_name, self.target_user_id.id, self.operation
            )
            record_rules = analyzer.analyze_record_rules(
                model_name, self.target_user_id.id, self.operation
            )
            result = {
                "model_access": model_access,
                "record_rules": record_rules,
                "final_verdict": "allowed" if model_access["has_access"] else "denied",
                "verdict_explanation": model_access["explanation"],
            }

        self.analysis_result = json.dumps(result, indent=2)

        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def action_open_analyzer(self):
        """Open the analyzer form (called from menu)"""
        return {
            "name": self.env._("Security Analyzer"),
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_operation": "read",
            },
        }
