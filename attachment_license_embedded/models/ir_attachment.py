# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import io
import logging
import re

from lxml import etree
from PIL import Image, IptcImagePlugin

from odoo import api, models

_logger = logging.getLogger(__name__)

NO_EXTRACT_CONTEXT_KEY = "attachment_license_no_extract"

# IPTC digital source types (https://cv.iptc.org/newscodes/digitalsourcetype/)
# that mean the content was made, or changed, with generative AI.
AI_GENERATED_SOURCE_TYPES = {"trainedAlgorithmicMedia"}
AI_EDITED_SOURCE_TYPES = {"compositeWithTrainedAlgorithmicMedia"}

EXIF_ARTIST = 0x013B
EXIF_COPYRIGHT = 0x8298
IPTC_BYLINE = (2, 80)
IPTC_COPYRIGHT_NOTICE = (2, 116)

XMP_NS = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "dc": "http://purl.org/dc/elements/1.1/",
    "xmpRights": "http://ns.adobe.com/xap/1.0/rights/",
    "cc": "http://creativecommons.org/ns#",
    "Iptc4xmpExt": "http://iptc.org/std/Iptc4xmpExt/2008-02-29/",
}
RDF_RESOURCE = f"{{{XMP_NS['rdf']}}}resource"
XMP_APP1_PREFIX = b"http://ns.adobe.com/xap/1.0/\x00"

COPYRIGHT_PREFIX_RE = re.compile(r"^\s*(©|\(c\)|copyright)\s*", re.IGNORECASE)


def _clean_text(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if isinstance(value, list | tuple):
        value = ", ".join(_clean_text(item) for item in value if item)
    value = (value or "").replace("\x00", "").strip()
    return COPYRIGHT_PREFIX_RE.sub("", value).strip()


def _read_exif_iptc_author(image):
    """The author named in the EXIF or IPTC metadata of a Pillow image."""
    exif = image.getexif()
    iptc = IptcImagePlugin.getiptcinfo(image) or {}
    return (
        _clean_text(exif.get(EXIF_ARTIST))
        or _clean_text(iptc.get(IPTC_BYLINE))
        or _clean_text(exif.get(EXIF_COPYRIGHT))
        or _clean_text(iptc.get(IPTC_COPYRIGHT_NOTICE))
    )


def _read_xmp(image):
    """(author, license URL, IPTC digital source type) from the XMP packet
    of a Pillow image; False for what it does not say."""
    xmp = image.info.get("xmp") or image.info.get("XML:com.adobe.xmp")
    if not xmp:
        # Pillow < 11 keeps the XMP packet of a JPEG only in its APP1 segment
        for marker, segment in getattr(image, "applist", None) or []:
            if marker == "APP1" and segment.startswith(XMP_APP1_PREFIX):
                xmp = segment[len(XMP_APP1_PREFIX) :]
                break
    if not xmp:
        return False, False, False
    if isinstance(xmp, str):
        xmp = xmp.encode()
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, recover=True, huge_tree=False
    )
    start = xmp.find(b"<x:xmpmeta")
    root = etree.fromstring(xmp[start:] if start >= 0 else xmp, parser)
    if root is None:
        return False, False, False

    def value(prefix, name):
        tag = f"{{{XMP_NS[prefix]}}}{name}"
        for node in root.iter(tag):
            if node.get(RDF_RESOURCE):
                return node.get(RDF_RESOURCE)
            items = [
                item.text.strip()
                for item in node.iter(f"{{{XMP_NS['rdf']}}}li")
                if item.text and item.text.strip()
            ]
            if items:
                return ", ".join(items)
            if node.text and node.text.strip():
                return node.text.strip()
        for node in root.iter(f"{{{XMP_NS['rdf']}}}Description"):
            if node.get(tag):
                return node.get(tag)
        return False

    return (
        _clean_text(value("dc", "creator")) or _clean_text(value("dc", "rights")),
        value("xmpRights", "WebStatement") or value("cc", "license"),
        value("Iptc4xmpExt", "DigitalSourceType"),
    )


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.model
    def _get_license_reset_fields(self):
        """The fields that describe the stored bytes rather than the work
        (e.g. the state of an embedded signature): they are emptied, or read
        again from the new content, when the content of the attachment is
        replaced. Copying them to a derived attachment with
        `_copy_license_to` keeps them as information about the source."""
        return []

    @api.model
    def _license_ai_content_from_source_type(self, source_type):
        """`ai_content` for an IPTC digital source type (code or URI)."""
        code = (source_type or "").rstrip("/").rsplit("/", 1)[-1]
        if code in AI_GENERATED_SOURCE_TYPES:
            return "generated"
        if code in AI_EDITED_SOURCE_TYPES:
            return "edited"
        return False

    @api.model
    def _license_extract_metadata(self, content, mimetype=None):
        """License values found in the metadata embedded in `content` (the
        bytes of an image): EXIF, IPTC and XMP, XMP first. Modules add other
        formats (e.g. C2PA Content Credentials). Only keys with a value are
        returned.
        """
        author = license_url = source_type = False
        try:
            with Image.open(io.BytesIO(content)) as image:
                author = _read_exif_iptc_author(image)
                xmp_author, license_url, source_type = _read_xmp(image)
                author = xmp_author or author
        except Exception as error:  # noqa: BLE001 (any unreadable image)
            _logger.debug("No image metadata read: %s", error)
        values = {
            "license_author": author,
            "license_id": self.env["attachment.license"]._find_by_url(license_url).id,
            "ai_content": self._license_ai_content_from_source_type(source_type),
        }
        return {key: value for key, value in values.items() if value}

    @api.model
    def _license_content_from_vals(self, vals):
        """The bytes and mimetype of an image in create/write values, before
        Odoo resizes it (which drops the embedded metadata)."""
        if vals.get("type") == "url":
            return None, None
        raw = vals.get("raw") or vals.get("db_datas")
        if not raw:
            return None, None
        raw = self._fields["raw"].convert_to_cache(raw, self)
        if not raw:
            return None, None
        mimetype = vals.get("mimetype") or raw.mimetype
        if not mimetype or not mimetype.startswith("image/") or "svg" in mimetype:
            return None, None
        return raw.content, mimetype

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(NO_EXTRACT_CONTEXT_KEY):
            for vals in vals_list:
                content, mimetype = self._license_content_from_vals(vals)
                if content:
                    for key, value in self._license_extract_metadata(
                        content, mimetype
                    ).items():
                        vals.setdefault(key, value)
        return super().create(vals_list)

    def write(self, vals):
        found = {}
        if vals.keys() & {"raw", "db_datas"} and not self.env.context.get(
            NO_EXTRACT_CONTEXT_KEY
        ):
            content, mimetype = self._license_content_from_vals(vals)
            found = self._license_extract_metadata(content, mimetype) if content else {}
            vals = dict(vals)
            for name in self._get_license_reset_fields():
                vals.setdefault(name, found.pop(name, False))
        result = super().write(vals)
        if found:
            for attachment in self:
                missing = {
                    key: value
                    for key, value in found.items()
                    if key not in vals and not attachment[key]
                }
                if missing:
                    attachment.with_context(**{NO_EXTRACT_CONTEXT_KEY: True}).write(
                        missing
                    )
        return result
