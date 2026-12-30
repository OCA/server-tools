# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import secrets

from odoo import models


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def _sign_token(self, pid):
        """Never sign without a token.

        The hash of an empty token is always the same one, so it would not expire.
        Visitors who are not logged in only sign to check a hash they were given,
        which must neither succeed nor create a token.
        """
        if isinstance(self, self.env.registry["portal.mixin"]):
            self.ensure_one()
            if not self.sudo().access_token:
                if self.env.user._is_public():
                    return secrets.token_hex(32)
                self.sudo()._portal_ensure_token()
        return super()._sign_token(pid)
