# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import io

from PIL import Image

from odoo.tests import TransactionCase, tagged


def make_image():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 30, 30)).save(buffer, "JPEG")
    return buffer.getvalue()


@tagged("post_install", "-at_install")
class TestAttachmentLicense(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attachment = cls.env["ir.attachment"]
        cls.cc_by = cls.env.ref("attachment_license.license_cc_by_4")

    def _create(self, raw, **vals):
        return self.Attachment.create({"name": "picture.jpg", "raw": raw, **vals})

    def test_credit_text(self):
        attachment = self._create(
            make_image(),
            license_author="Jane Doe",
            license_id=self.cc_by.id,
            ai_content="generated",
        )
        self.assertEqual(
            attachment.license_credit_text,
            "© Jane Doe · CC BY 4.0 · Generated with AI",
        )
        attachment.write({"license_id": False, "ai_content": False})
        self.assertEqual(attachment.license_credit_text, "© Jane Doe")

    def test_copy_license_to(self):
        source = self._create(
            make_image(),
            license_author="Jane Doe",
            license_id=self.cc_by.id,
            ai_content="edited",
            ai_tool="Some AI",
        )
        target = self._create(make_image(), license_author="Kept Author")
        source._copy_license_to(target)
        self.assertEqual(target.license_author, "Kept Author")
        self.assertEqual(target.license_id, self.cc_by)
        self.assertEqual(target.ai_content, "edited")
        self.assertEqual(target.ai_tool, "Some AI")
        source._copy_license_to(target, overwrite=True)
        self.assertEqual(target.license_author, "Jane Doe")

    def test_find_license_by_url(self):
        License = self.env["attachment.license"]
        self.assertEqual(
            License._find_by_url("http://www.creativecommons.org/licenses/by/4.0"),
            self.cc_by,
        )
        self.assertEqual(
            License._find_by_url(
                "https://creativecommons.org/licenses/by/4.0/legalcode.de"
            ),
            self.cc_by,
        )
        self.assertFalse(License._find_by_url("https://example.com/terms"))
        self.assertFalse(License._find_by_url(False))
