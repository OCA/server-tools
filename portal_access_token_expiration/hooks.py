# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """Revoke the links shared before the module was installed."""
    env["rotating.token"]._revoke_all_links()
