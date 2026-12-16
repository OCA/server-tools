# Copyright 2026 Kobros-Tech Ltd (http://kobros-tech.com).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

{
    "name": "Permissions & Access Rule Visualizer",
    "version": "18.0.1.0.0",
    "category": "Tools",
    "summary": "Visualize and debug Odoo security rules and access permissions",
    "author": "Kobros-Tech, Odoo Community Association (OCA)",
    "maintainers": ["kobros-tech"],
    "website": "https://github.com/OCA/server-tools",
    "license": "AGPL-3",
    "depends": [
        "base",
        "web",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/security_visualizer_views.xml",
        "views/security_visualizer_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "security_visualizer/static/src/**/*",
        ],
        "web.assets_unit_tests": [
            "security_visualizer/static/tests/**/*",
        ],
    },
    "installable": True,
    "application": True,
    "auto_install": False,
}
