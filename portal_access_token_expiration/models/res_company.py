# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    rotating_token_life = fields.Float(
        string="Default Token Lifetime",
        default=30.0,
        help="Lifetime, in days, of the rotating tokens. "
        "Zero means tokens never expire.",
    )

    def write(self, vals):
        result = super().write(vals)
        if vals.get("rotating_token_life", 0.0) > 0.0:
            self.env["rotating.token"].sudo()._apply_lifetime(self)
        return result

    @api.constrains("rotating_token_life")
    def _check_rotating_token_life(self):
        if any(company.rotating_token_life < 0.0 for company in self):
            raise ValidationError(_("The default token lifetime cannot be negative."))
