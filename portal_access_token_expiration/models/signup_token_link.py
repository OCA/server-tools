# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError


class SignupTokenLink(models.Model):
    _name = "signup.token.link"
    _description = "Invitation and Password Reset Link"
    _auto = False
    _order = "partner_id, id"
    _rec_name = "partner_id"

    partner_id = fields.Many2one("res.partner", string="Contact", readonly=True)
    signup_type = fields.Char(
        string="Link Type", compute="_compute_signup_type", readonly=True
    )
    expiration = fields.Datetime(
        string="Expiration Date", compute="_compute_expiration"
    )
    state = fields.Selection(
        [("active", "Active"), ("expired", "Expired")], readonly=True
    )

    def _check_manager(self):
        if not self.env.user.has_group(
            "portal_access_token_expiration.group_rotating_token_manager"
        ):
            raise AccessError(_("You are not allowed to manage signup links."))

    def _compute_signup_type(self):
        for link in self:
            link.signup_type = link.partner_id.sudo().signup_type

    def _compute_expiration(self):
        for link in self:
            link.expiration = link.partner_id.sudo().signup_expiration

    # This read-only SQL view forwards expiration changes to res.partner.
    # pylint: disable=method-required-super
    def write(self, vals):
        self._check_manager()
        if set(vals) != {"expiration"}:
            raise UserError(_("Only the expiration date can be changed."))
        for link in self:
            if link.state != "active":
                raise UserError(_("Only active links can be changed."))
            link.partner_id.sudo().write({"signup_expiration": vals["expiration"]})
        return True

    def action_revoke(self):
        self._check_manager()
        for link in self:
            partner = link.partner_id.sudo()
            if partner.signup_token:
                partner.signup_cancel()
        return {"type": "ir.actions.client", "tag": "reload"}
