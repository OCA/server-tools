# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from psycopg2.errors import ReadOnlySqlTransaction

from odoo import SUPERUSER_ID, models
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """Rotate the expired tokens before any controller gets to check them.

        Tokens are validated in many places (portal pages, ``/mail/view``, chatter,
        attachments...), so they are expired here instead of in each of them.
        """
        res = super()._pre_dispatch(rule, args)
        Token = request.env["rotating.token"].with_user(SUPERUSER_ID)
        if Token.search_count(Token._get_expired_domain(), limit=1):
            if request.env.cr.readonly:
                # Odoo then runs the request again with a read/write cursor. Raised
                # here so that the failed update is not logged as an error.
                raise ReadOnlySqlTransaction("Expired access tokens must be renewed")
            Token._rotate_expired_tokens()
        return res
