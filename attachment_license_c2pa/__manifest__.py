# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

{
    "name": "Attachment License C2PA",
    "summary": "Read C2PA Content Credentials of images: AI origin, author, signer",
    "version": "20.0.1.0.0",
    "category": "Tools",
    "website": "https://github.com/OCA/server-tools",
    "author": "mytime.click, Odoo Community Association (OCA)",
    "development_status": "Beta",
    "maintainers": ["weinni2000"],
    "license": "LGPL-3",
    "installable": True,
    "depends": ["attachment_license_embedded"],
    "external_dependencies": {"python": ["c2pa-python"]},
    "data": ["views/ir_attachment_views.xml"],
}
