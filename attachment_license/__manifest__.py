# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

{
    "name": "Attachment License",
    "summary": "License, author and AI origin of attachments such as images",
    "version": "20.0.1.0.0",
    "category": "Tools",
    "website": "https://github.com/OCA/server-tools",
    "author": "mytime.click, Odoo Community Association (OCA)",
    "development_status": "Beta",
    "maintainers": ["weinni2000"],
    "license": "LGPL-3",
    "installable": True,
    "depends": ["base"],
    "data": [
        "security/ir.access.csv",
        "data/attachment_license_data.xml",
        "views/attachment_license_views.xml",
        "views/ir_attachment_views.xml",
    ],
}
