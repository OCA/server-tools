# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _authenticate(cls, endpoint):
        """Rotate expired links before Odoo 15 controllers validate them.

        Tokens are validated in many places (portal pages, ``/mail/view``, chatter,
        attachments...), so they are expired here instead of in each of them.
        """
        auth_method = super()._authenticate(endpoint)
        Token = request.env["rotating.token"].sudo()
        if Token.search(Token._get_expired_domain(), limit=1):
            Token._rotate_expired_tokens()
        return auth_method
