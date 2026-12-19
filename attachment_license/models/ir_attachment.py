# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    license_id = fields.Many2one(
        "attachment.license",
        ondelete="restrict",
        index="btree_not_null",
    )
    license_author = fields.Char(
        string="Author",
        help="Author or rights holder of the content, as it is to be credited.",
    )
    license_source_url = fields.Char(
        string="Source",
        help="Where the content comes from, e.g. the page it was taken from.",
    )
    ai_content = fields.Selection(
        [("generated", "Generated with AI"), ("edited", "Edited with AI")],
        string="AI Content",
        help="Whether the content was generated or changed with AI. Empty: "
        "not made with AI, or unknown.",
    )
    ai_tool = fields.Char(
        string="AI Tool", help="The AI tool or model the content was made with."
    )
    license_credit_text = fields.Char(
        string="Credit Line",
        compute="_compute_license_credit_text",
        help="Author, license and AI note, to show next to the content.",
    )

    @api.depends("license_author", "license_id", "ai_content")
    def _compute_license_credit_text(self):
        ai_labels = dict(self._fields["ai_content"]._description_selection(self.env))
        for attachment in self:
            parts = [
                attachment.license_author
                and self.env._("© %s", attachment.license_author),
                attachment.license_id.short_name,
                ai_labels.get(attachment.ai_content),
            ]
            attachment.license_credit_text = " · ".join(filter(None, parts))

    @api.model
    def _get_license_fields(self):
        """The fields that describe the license and origin of the content,
        which travel with it (e.g. to a resized copy)."""
        return [
            "license_id",
            "license_author",
            "license_source_url",
            "ai_content",
            "ai_tool",
        ]

    def _copy_license_to(self, attachments, overwrite=False):
        """Copy the license fields of self to `attachments`; only the empty
        ones, unless `overwrite`."""
        self.ensure_one()
        values = {
            name: self._fields[name].convert_to_write(self[name], self)
            for name in self._get_license_fields()
        }
        for attachment in attachments:
            missing = {
                name: value
                for name, value in values.items()
                if value and (overwrite or not attachment[name])
            }
            if missing:
                attachment.write(missing)
