# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# Changing this parameter invalidates the signup tokens sent before
SIGNUP_KEY_PARAM = "portal_access_token_expiration.signup_key"


class ResPartner(models.Model):
    _inherit = "res.partner"

    def _get_login_date(self):
        """Mix the revocation key into the signup tokens.

        These are signed and not stored. Cancelling one is not enough, as it
        would be valid again as soon as the partner is invited once more.
        """
        login_date = super()._get_login_date()
        key = self.env["ir.config_parameter"].sudo().get_param(SIGNUP_KEY_PARAM)
        return f"{login_date}-{key}" if key else login_date
