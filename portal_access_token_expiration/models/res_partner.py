# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

INVITATION_LIFETIME_DAYS = 6.0


class ResPartner(models.Model):
    _inherit = "res.partner"

    def signup_prepare(self, signup_type="signup", expiration=False):
        """Give Odoo 15's stored signup tokens the configured lifetime."""
        if expiration:
            return super().signup_prepare(
                signup_type=signup_type, expiration=expiration
            )

        Token = self.env["rotating.token"].sudo()
        for partner in self:
            # Match Odoo's behavior: keep an existing valid invitation/reset
            # token instead of silently issuing a fresh link on every call.
            if partner.signup_valid:
                continue
            lifetime = Token._get_lifetime(
                "res.partner", Token._get_company_for(partner)
            )
            lifetime = min(
                lifetime if lifetime > 0.0 else INVITATION_LIFETIME_DAYS,
                INVITATION_LIFETIME_DAYS,
            )
            token_expiration = Token._get_expiration_in(lifetime)
            super(ResPartner, partner).signup_prepare(
                signup_type=signup_type, expiration=token_expiration
            )
        return True
