# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import SUPERUSER_ID, api


def post_init_hook(cr, registry):
    """Revoke the links shared before the module was installed."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["rotating.token"]._revoke_all_links()
