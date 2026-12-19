# Copyright 2026 mytime.click
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import io
import json
import logging

import c2pa

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

AI_CONTENT_RANK = {False: 0, "edited": 1, "generated": 2}
C2PA_STATES = {"valid", "trusted", "invalid"}


def _agent_name(agent):
    if isinstance(agent, dict):
        return agent.get("name") or False
    return agent or False


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    c2pa_state = fields.Selection(
        [("valid", "Valid"), ("trusted", "Trusted"), ("invalid", "Invalid")],
        string="Content Credentials",
        readonly=True,
        help="Validation state of the C2PA Content Credentials embedded in "
        "the content. Valid: the signature is intact. Trusted: also signed "
        "by a certificate of the C2PA trust list. Invalid: the content or "
        "the credentials were changed. Empty: no Content Credentials. On a "
        "copy (e.g. a resized image) it is the state of the original.",
    )
    c2pa_issuer = fields.Char(
        string="Credentials Signed By",
        readonly=True,
        help="Issuer of the certificate the Content Credentials are signed with.",
    )
    c2pa_manifest = fields.Text(string="Content Credentials Manifest", readonly=True)

    @api.model
    def _get_c2pa_fields(self):
        return ["c2pa_state", "c2pa_issuer", "c2pa_manifest"]

    @api.model
    def _get_license_fields(self):
        return super()._get_license_fields() + self._get_c2pa_fields()

    @api.model
    def _get_license_reset_fields(self):
        return super()._get_license_reset_fields() + self._get_c2pa_fields()

    @api.model
    def _license_extract_metadata(self, content, mimetype=None):
        values = super()._license_extract_metadata(content, mimetype)
        # Signed credentials win over the unsigned EXIF/IPTC/XMP metadata
        values.update(self._license_from_c2pa(content, mimetype))
        return values

    @api.model
    def _license_from_c2pa(self, content, mimetype=None):
        try:
            with c2pa.Reader(mimetype or None, io.BytesIO(content)) as reader:
                manifest_json = reader.json()
                state = (reader.get_validation_state() or "").lower()
        except Exception as error:  # noqa: BLE001 (C2paError, unsupported type)
            _logger.debug("No C2PA Content Credentials read: %s", error)
            return {}
        store = json.loads(manifest_json)
        manifests = store.get("manifests") or {}
        active = manifests.get(store.get("active_manifest")) or {}
        if not active:
            return {}
        ai_content, ai_tool = self._c2pa_ai_origin(manifests, active)
        creative_work = self._c2pa_assertion_data(
            active, "stds.schema-org.CreativeWork"
        )
        authors = creative_work.get("author") or []
        if isinstance(authors, dict):
            authors = [authors]
        license_url = creative_work.get("license")
        if isinstance(license_url, dict):
            license_url = license_url.get("url") or license_url.get("@id")
        values = {
            "c2pa_state": state if state in C2PA_STATES else "valid",
            "c2pa_issuer": (active.get("signature_info") or {}).get("issuer"),
            "c2pa_manifest": manifest_json,
            "ai_content": ai_content,
            "ai_tool": ai_tool,
            "license_author": ", ".join(
                _agent_name(author) for author in authors if _agent_name(author)
            ),
            "license_id": self.env["attachment.license"]
            ._find_by_url(license_url if isinstance(license_url, str) else False)
            .id,
        }
        return {key: value for key, value in values.items() if value}

    @api.model
    def _c2pa_assertion_data(self, manifest, label):
        for assertion in manifest.get("assertions") or []:
            if assertion.get("label") == label:
                return assertion.get("data") or {}
        return {}

    @api.model
    def _c2pa_ai_origin(self, manifests, manifest, seen=None):
        """(ai_content, ai_tool) of a manifest: from the digital source type
        of its actions, and of the manifests of its ingredients (the
        history of the content). An AI-generated parent makes the content
        generated, an AI-generated component makes it edited."""
        seen = seen if seen is not None else set()
        seen.add(manifest.get("label"))
        best, tool = False, False

        def keep(ai_content, ai_tool):
            nonlocal best, tool
            if AI_CONTENT_RANK[ai_content] > AI_CONTENT_RANK[best]:
                best, tool = ai_content, ai_tool or tool
            elif ai_content and not tool:
                tool = ai_tool

        for assertion in manifest.get("assertions") or []:
            if not (assertion.get("label") or "").startswith("c2pa.actions"):
                continue
            for action in (assertion.get("data") or {}).get("actions") or []:
                ai_content = self._license_ai_content_from_source_type(
                    action.get("digitalSourceType")
                )
                if ai_content == "generated" and action.get("action") != "c2pa.created":
                    # AI made a part that was added or changed (c2pa.placed,
                    # c2pa.edited, ...), not the whole content
                    ai_content = "edited"
                keep(ai_content, _agent_name(action.get("softwareAgent")))
        for ingredient in manifest.get("ingredients") or []:
            label = ingredient.get("active_manifest")
            if not label or label in seen or label not in manifests:
                continue
            ai_content, ai_tool = self._c2pa_ai_origin(
                manifests, manifests[label], seen
            )
            if (
                ai_content == "generated"
                and ingredient.get("relationship") != "parentOf"
            ):
                ai_content = "edited"
            keep(ai_content, ai_tool)
        if best and not tool:
            generators = manifest.get("claim_generator_info") or [{}]
            tool = generators[0].get("name") or manifest.get("claim_generator")
        return best, tool
