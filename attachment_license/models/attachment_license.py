# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import re

from odoo import api, fields, models

URL_PREFIX_RE = re.compile(r"^(https?://)?(www\.)?", re.IGNORECASE)
# Creative Commons links point to a deed or the legal code of the license,
# often in a language: https://creativecommons.org/licenses/by/4.0/deed.de
URL_SUFFIX_RE = re.compile(r"/(deed(\.[\w-]+)?|legalcode(\.[\w-]+)?)?/*$")


def _normalize_url(url):
    url = URL_PREFIX_RE.sub("", (url or "").strip())
    return URL_SUFFIX_RE.sub("", url.split("?")[0].split("#")[0]).lower()


class AttachmentLicense(models.Model):
    _name = "attachment.license"
    _description = "Attachment License"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    short_name = fields.Char(
        required=True,
        translate=True,
        help="Shown in the credit line of the attachment, e.g. CC BY 4.0.",
    )
    code = fields.Char(
        required=True,
        help="SPDX identifier of the license, e.g. CC-BY-4.0; "
        "LicenseRef-<name> for a license without one.",
    )
    url = fields.Char(string="URL", help="Text of the license.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    attribution_required = fields.Boolean(
        default=True, help="The author must be named where the work is used."
    )
    commercial_use = fields.Boolean(
        default=True, help="The work may be used for commercial purposes."
    )
    derivatives_allowed = fields.Boolean(
        default=True, help="The work may be changed, e.g. cropped or edited."
    )
    description = fields.Text(translate=True)

    _code_uniq = models.Constraint(
        "UNIQUE(code)", "The code of a license must be unique."
    )

    @api.model
    def _find_by_url(self, url):
        """The license whose text is at `url` (a link to the license, as
        embedded image metadata gives it), an empty recordset if none."""
        normalized = _normalize_url(url)
        if not normalized:
            return self.browse()
        licenses = self.search([("url", "!=", False)])
        return licenses.filtered(lambda lic: _normalize_url(lic.url) == normalized)[:1]
