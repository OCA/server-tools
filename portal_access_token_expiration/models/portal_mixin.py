# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import uuid

from odoo import models


class PortalMixin(models.AbstractModel):
    _inherit = "portal.mixin"

    def _portal_ensure_token(self):
        self.ensure_one()
        record = self.sudo()
        Token = self.env["rotating.token"].sudo()
        token = Token.search(
            [
                ("res_model", "=", self._name),
                ("res_id", "=", self.id),
                ("state", "=", "active"),
            ],
            limit=1,
        )
        expired = token and token.is_expired()
        if expired:
            token._close("expired")
        elif token and not record.access_token:
            token._close("revoked")
        if expired or not record.access_token:
            record.write({"access_token": str(uuid.uuid4())})
            token = Token
        if not token or token.state != "active":
            # A link that is not tracked yet keeps working until its lifetime
            # elapses, instead of being broken at once.
            Token.create(
                {
                    "res_model": self._name,
                    "res_id": self.id,
                    "expiration": Token._get_expiration_for(self),
                }
            )
        return record.access_token

    def get_access_action(self, access_uid=None):
        """Do not create a token for a visitor who is not logged in.

        Odoo builds the share URL while sending such visitor to the login page,
        for instance after following an expired link. That would start the
        lifetime of a token nobody has received.
        """
        self.ensure_one()
        if (
            not access_uid
            and self.env.user._is_public()
            and not self.sudo().access_token
        ):
            return {
                "type": "ir.actions.act_url",
                "url": self.access_url,
                "target": "self",
                "res_id": self.id,
            }
        return super().get_access_action(access_uid=access_uid)

    def unlink(self):
        self.env["rotating.token"].sudo().search(
            [("res_model", "=", self._name), ("res_id", "in", self.ids)]
        )._close("revoked")
        return super().unlink()
