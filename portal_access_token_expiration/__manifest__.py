# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Portal Access Token Expiration",
    "summary": "Expire and revoke portal links and invitations sent by email",
    "version": "18.0.1.0.0",
    "category": "Tools",
    "website": "https://github.com/OCA/server-tools",
    "author": "APSL-Nagarro, Odoo Community Association (OCA)",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["auth_signup", "base_setup", "portal"],
    "data": [
        "data/cron_data.xml",
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/res_config_settings_views.xml",
        "views/rotating_token_views.xml",
        "views/rotating_token_rule_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
