# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import io
import struct

from PIL import Image

from odoo.tests import TransactionCase, tagged

XMP_TEMPLATE = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:dc="http://purl.org/dc/elements/1.1/"
    xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/"
    xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/"
    xmpRights:WebStatement="{license_url}"
    Iptc4xmpExt:DigitalSourceType="{source_type}">
   <dc:creator><rdf:Seq><rdf:li>{creator}</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>"""
SOURCE_TYPE_URI = "http://cv.iptc.org/newscodes/digitalsourcetype/"


def add_xmp(jpeg, xmp):
    """Insert an XMP packet (APP1 segment) after the start of a JPEG; Pillow
    only writes one itself since version 11."""
    payload = b"http://ns.adobe.com/xap/1.0/\x00" + xmp.encode()
    return (
        jpeg[:2]
        + b"\xff\xe1"
        + struct.pack(">H", len(payload) + 2)
        + payload
        + jpeg[2:]
    )


def make_image(size=(64, 48), fmt="JPEG", artist=None, xmp=None):
    image = Image.new("RGB", size, (200, 30, 30))
    options = {}
    if artist:
        exif = Image.Exif()
        # EXIF text is ASCII: Pillow writes "?" for other characters
        exif[0x013B] = artist
        options["exif"] = exif
    buffer = io.BytesIO()
    image.save(buffer, fmt, **options)
    content = buffer.getvalue()
    return add_xmp(content, xmp) if xmp else content


@tagged("post_install", "-at_install")
class TestAttachmentLicenseEmbedded(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attachment = cls.env["ir.attachment"]
        cls.cc_by = cls.env.ref("attachment_license.license_cc_by_4")

    def _create(self, raw, **vals):
        return self.Attachment.create({"name": "picture.jpg", "raw": raw, **vals})

    def test_exif_artist(self):
        attachment = self._create(make_image(artist="(c) Max Muster"))
        self.assertEqual(attachment.license_author, "Max Muster")

    def test_xmp(self):
        xmp = XMP_TEMPLATE.format(
            license_url="https://creativecommons.org/licenses/by/4.0/deed.de",
            source_type=SOURCE_TYPE_URI + "trainedAlgorithmicMedia",
            creator="Jane Doe",
        )
        attachment = self._create(make_image(xmp=xmp))
        self.assertEqual(attachment.license_author, "Jane Doe")
        self.assertEqual(attachment.license_id, self.cc_by)
        self.assertEqual(attachment.ai_content, "generated")

    def test_xmp_edited(self):
        xmp = XMP_TEMPLATE.format(
            license_url="",
            source_type=SOURCE_TYPE_URI + "compositeWithTrainedAlgorithmicMedia",
            creator="Jane Doe",
        )
        attachment = self._create(make_image(xmp=xmp))
        self.assertEqual(attachment.ai_content, "edited")
        self.assertFalse(attachment.license_id)

    def test_metadata_read_before_resize(self):
        """Odoo shrinks big images, which drops the metadata."""
        attachment = self._create(make_image(size=(2400, 100), artist="Max Muster"))
        self.assertEqual(attachment.license_author, "Max Muster")

    def test_given_values_win(self):
        attachment = self._create(
            make_image(artist="Max Muster"), license_author="Someone Else"
        )
        self.assertEqual(attachment.license_author, "Someone Else")

    def test_write_fills_only_empty_fields(self):
        attachment = self._create(make_image())
        self.assertFalse(attachment.license_author)
        attachment.write({"raw": make_image(artist="Max Muster")})
        self.assertEqual(attachment.license_author, "Max Muster")
        attachment.write({"raw": make_image(artist="Other Person")})
        self.assertEqual(attachment.license_author, "Max Muster")

    def test_no_extract_context(self):
        attachment = self.Attachment.with_context(
            attachment_license_no_extract=True
        ).create({"name": "picture.jpg", "raw": make_image(artist="Max Muster")})
        self.assertFalse(attachment.license_author)

    def test_not_an_image(self):
        attachment = self._create(b"just some text", name="notes.txt")
        self.assertFalse(attachment.license_author)

    def test_extract_metadata(self):
        values = self.Attachment._license_extract_metadata(
            make_image(fmt="PNG", artist="Max Muster")
        )
        self.assertEqual(values, {"license_author": "Max Muster"})
