# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class RotatingTokenRule(models.Model):
    _name = "rotating.token.rule"
    _description = "Access Token Lifetime of a Model"
    _rec_name = "model_id"

    model_id = fields.Many2one(
        "ir.model", string="Model", required=True, ondelete="cascade"
    )
    lifetime = fields.Float(
        string="Lifetime (days)",
        required=True,
        default=30.0,
        help="Zero means the links of this model never expire.",
    )

    _sql_constraints = [
        ("model_unique", "unique(model_id)", "This model already has a lifetime."),
        ("lifetime_positive", "CHECK(lifetime >= 0)", "The lifetime is negative."),
    ]

    @api.constrains("model_id")
    def _check_model_id(self):
        Token = self.env["rotating.token"]
        portal_models = [model._name for model in Token._get_portal_models()]
        if any(rule.model_id.model not in portal_models for rule in self):
            raise ValidationError(_("Only models shared in the portal can be used."))

    @api.model
    def _get_rule(self, model_name):
        return self.search([("model_id.model", "=", model_name)], limit=1)

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        rules._apply_to_shared_links()
        return rules

    def write(self, vals):
        result = super().write(vals)
        self._apply_to_shared_links()
        return result

    def _apply_to_shared_links(self):
        companies = self.env["res.company"].sudo().search([])
        self.env["rotating.token"].sudo()._apply_lifetime(companies)
