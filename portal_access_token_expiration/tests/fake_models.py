# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FakePortalDocument(models.Model):
    _name = "fake.portal.document"
    _inherit = ["portal.mixin", "mail.thread"]
    _description = "Fake Portal Document"

    name = fields.Char()

    def _compute_access_url(self):
        res = super()._compute_access_url()
        for record in self:
            record.access_url = f"/my/fake/{record.id}"
        return res
