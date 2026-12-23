# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import io

from PIL import Image

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_open

SOURCE_TYPE_URI = "http://cv.iptc.org/newscodes/digitalsourcetype/"


def read_test_image(name):
    with file_open(f"attachment_license_c2pa/tests/data/{name}", "rb") as image:
        return image.read()


@tagged("post_install", "-at_install")
class TestAttachmentLicenseC2pa(TransactionCase):
    """Real images with Content Credentials, see tests/data/SOURCES.md."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Attachment = cls.env["ir.attachment"]
        buffer = io.BytesIO()
        Image.new("RGB", (64, 48), (0, 0, 200)).save(buffer, "JPEG")
        cls.plain_image = buffer.getvalue()

    def _create(self, name, **vals):
        raw = self.plain_image if name is None else read_test_image(name)
        return self.Attachment.create({"name": name or "plain.jpg", "raw": raw, **vals})

    def test_firefly_generated(self):
        attachment = self._create("firefly_generated.jpg")
        self.assertEqual(attachment.ai_content, "generated")
        self.assertEqual(attachment.ai_tool, "Adobe Firefly")
        self.assertEqual(attachment.c2pa_state, "valid")
        self.assertEqual(attachment.c2pa_issuer, "Adobe Inc.")
        self.assertIn("trainedAlgorithmicMedia", attachment.c2pa_manifest)
        self.assertEqual(attachment.license_credit_text, "Generated with AI")

    def test_firefly_edited(self):
        """Photoshop image with a part made by Firefly (generative fill)."""
        attachment = self._create("firefly_edited.jpg")
        self.assertEqual(attachment.ai_content, "edited")
        self.assertEqual(attachment.ai_tool, "Adobe Firefly")
        self.assertEqual(attachment.c2pa_issuer, "Adobe Inc.")

    def test_camera_capture_is_not_ai(self):
        attachment = self._create("camera_capture.jpg")
        self.assertEqual(attachment.c2pa_state, "valid")
        self.assertFalse(attachment.ai_content)
        self.assertFalse(attachment.ai_tool)

    def test_algorithmic_media_is_not_ai(self):
        """Made by a program without training data, e.g. a chart."""
        attachment = self._create("algorithmic_media.jpg")
        self.assertFalse(attachment.ai_content)
        self.assertEqual(attachment.license_author, "John Doe")

    def test_tampered_image(self):
        attachment = self._create("tampered.jpg")
        self.assertEqual(attachment.c2pa_state, "invalid")

    def test_creative_work_author(self):
        """Self-signed image: an AI generator and a CreativeWork author."""
        attachment = self._create("ai_generated.jpg")
        self.assertEqual(attachment.ai_content, "generated")
        self.assertEqual(attachment.ai_tool, "TestAI")
        self.assertEqual(attachment.license_author, "Jane Doe")
        self.assertEqual(attachment.c2pa_issuer, "Test AI")
        self.assertEqual(
            attachment.license_credit_text, "© Jane Doe · Generated with AI"
        )

    def test_given_values_win(self):
        attachment = self._create("firefly_generated.jpg", ai_tool="Firefly Image 3")
        self.assertEqual(attachment.ai_tool, "Firefly Image 3")

    def test_plain_image(self):
        attachment = self._create(None)
        self.assertFalse(attachment.c2pa_state)
        self.assertFalse(attachment.ai_content)

    def test_replaced_content_drops_credentials(self):
        attachment = self._create("firefly_generated.jpg")
        attachment.write({"raw": self.plain_image})
        self.assertFalse(attachment.c2pa_state)
        self.assertFalse(attachment.c2pa_issuer)
        self.assertFalse(attachment.c2pa_manifest)
        # what was said about the work stays
        self.assertEqual(attachment.ai_content, "generated")

    def test_replaced_db_datas_drops_credentials(self):
        attachment = self._create("firefly_generated.jpg")
        attachment.write({"db_datas": self.plain_image, "mimetype": "image/jpeg"})
        self.assertFalse(attachment.c2pa_state)
        self.assertFalse(attachment.c2pa_issuer)
        self.assertFalse(attachment.c2pa_manifest)

    def test_copy_license_keeps_credentials_info(self):
        source = self._create("firefly_generated.jpg")
        target = self._create(None)
        source._copy_license_to(target)
        self.assertEqual(target.c2pa_issuer, "Adobe Inc.")
        self.assertEqual(target.ai_content, "generated")

    def test_ai_origin_of_ingredients(self):
        def manifest(label, action, source_type, ingredients=()):
            return {
                "label": label,
                "assertions": [
                    {
                        "label": "c2pa.actions.v2",
                        "data": {
                            "actions": [
                                {
                                    "action": action,
                                    "digitalSourceType": source_type,
                                    "softwareAgent": {"name": f"tool {label}"},
                                }
                            ]
                        },
                    }
                ],
                "ingredients": list(ingredients),
            }

        generated = manifest(
            "parent", "c2pa.created", SOURCE_TYPE_URI + "trainedAlgorithmicMedia"
        )
        cropped = manifest(
            "child",
            "c2pa.cropped",
            False,
            [{"active_manifest": "parent", "relationship": "parentOf"}],
        )
        composed = manifest(
            "collage",
            "c2pa.placed",
            False,
            [{"active_manifest": "parent", "relationship": "componentOf"}],
        )
        manifests = {"parent": generated, "child": cropped, "collage": composed}
        origin = self.Attachment._c2pa_ai_origin
        self.assertEqual(origin(manifests, cropped), ("generated", "tool parent"))
        self.assertEqual(origin(manifests, composed), ("edited", "tool parent"))
        inpainted = manifest(
            "inpainted", "c2pa.edited", SOURCE_TYPE_URI + "trainedAlgorithmicMedia"
        )
        self.assertEqual(origin({}, inpainted), ("edited", "tool inpainted"))
