# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo_test_helper import FakeModelLoader

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import HttpCase, tagged

from odoo.addons.portal_access_token_expiration import post_init_hook


@tagged("post_install", "-at_install")
class TestPortalExpiration(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.loader = FakeModelLoader(cls.env, cls.__module__)
        cls.loader.backup_registry()
        cls.addClassCleanup(cls.loader.restore_registry)
        from .fake_models import FakePortalDocument

        cls.loader.update_registry((FakePortalDocument,))
        cls.Token = cls.env["rotating.token"]
        cls.Document = cls.env["fake.portal.document"]
        cls.env.company.rotating_token_life = 0.0
        cls.partner = cls.env["res.partner"].create(
            {"name": "Customer", "email": "customer@example.com"}
        )
        cls.document = cls.Document.create({"name": "Document"})

    def _token_of(self, record):
        return self.Token.search(
            [
                ("res_model", "=", record._name),
                ("res_id", "=", record.id),
                ("state", "=", "active"),
            ]
        )

    def _history_of(self, record):
        return self.Token.search(
            [
                ("res_model", "=", record._name),
                ("res_id", "=", record.id),
                ("state", "!=", "active"),
            ]
        )

    def _expire(self, record):
        self._token_of(record).expiration = fields.Datetime.now() - timedelta(minutes=1)

    def _open_mail_link(self, token):
        """Return whether the link of an email still leads to the document."""
        self.document.flush()
        self.Token.flush()
        response = self.url_open(
            f"/mail/view?model={self.document._name}&res_id={self.document.id}"
            f"&access_token={token}",
            allow_redirects=False,
        )
        # The request may have revoked the token
        self.env.clear()
        location = response.headers["Location"]
        opened = f"/my/fake/{self.document.id}" in location
        # Whoever holds a dead link must never be given the current token
        current = self.document.access_token
        if not opened and current and current != token:
            self.assertNotIn(current, location)
        return opened

    def test_link_works_until_it_expires(self):
        token = self.document._portal_ensure_token()
        self.assertTrue(self._open_mail_link(token))
        self._expire(self.document)
        # The request itself revokes it, without waiting for the cron
        self.assertFalse(self._open_mail_link(token))
        self._expire(self.document)
        self.Token._rotate_expired_tokens()
        self.assertFalse(self.document.access_token)
        self.assertFalse(self._token_of(self.document))
        self.assertFalse(self._open_mail_link(token))
        # A visitor following a dead link must not start a new lifetime
        self.assertFalse(self.document.access_token)
        self.assertFalse(self._token_of(self.document))
        new_token = self.document._portal_ensure_token()
        self.assertNotEqual(new_token, token)
        self.assertTrue(self._open_mail_link(new_token))

    def test_chatter_hash_is_invalidated(self):
        self.document._portal_ensure_token()
        signature = self.document._sign_token(self.partner.id)
        self._expire(self.document)
        self.Token._rotate_expired_tokens()
        self.assertNotEqual(self.document._sign_token(self.partner.id), signature)

    def test_install_revokes_links_already_shared(self):
        token = self.document._portal_ensure_token()
        signature = self.document._sign_token(self.partner.id)
        post_init_hook(self.env.cr, self.env.registry)
        self.assertFalse(self.document.access_token)
        self.assertFalse(self._token_of(self.document))
        self.assertFalse(self._open_mail_link(token))
        self.assertFalse(self.document.access_token)
        self.assertNotEqual(self.document._sign_token(self.partner.id), signature)
        self.assertTrue(self._open_mail_link(self.document.access_token))
        self.assertEqual(len(self._token_of(self.document)), 1)

    def test_signing_without_a_token_creates_one(self):
        self.assertFalse(self.document.access_token)
        self.document._sign_token(self.partner.id)
        self.assertTrue(self.document.access_token)
        self.assertEqual(len(self._token_of(self.document)), 1)

    def test_visitor_checking_a_hash_creates_no_token(self):
        public = self.env.ref("base.public_user")
        document = self.document.with_user(public).sudo()
        first = document._sign_token(self.partner.id)
        self.assertNotEqual(document._sign_token(self.partner.id), first)
        self.assertFalse(self.document.access_token)
        self.assertFalse(self._token_of(self.document))

    def test_revoke_all_links_invalidates_chatter_signature(self):
        signature = self.document._sign_token(self.partner.id)
        self.Token._revoke_all_links()
        self.assertNotEqual(self.document._sign_token(self.partner.id), signature)

    def test_default_lifetime_is_thirty_days(self):
        company = self.env["res.company"].create({"name": "New"})
        self.assertEqual(company.rotating_token_life, 30.0)

    def test_lifetime_applies_to_links_already_shared(self):
        token = self.document._portal_ensure_token()
        self.assertFalse(self._token_of(self.document).expiration)
        self.env.company.rotating_token_life = 2.0
        expiration = self._token_of(self.document).expiration
        self.assertTrue(expiration)
        self.assertLessEqual(expiration, fields.Datetime.now() + timedelta(days=2))
        self.assertEqual(self.document.access_token, token)

    def test_lifetime_never_extends_a_token(self):
        self.document._portal_ensure_token()
        sooner = (fields.Datetime.now() + timedelta(hours=1)).replace(microsecond=0)
        self._token_of(self.document).expiration = sooner
        self.env.company.rotating_token_life = 30.0
        self.assertEqual(self._token_of(self.document).expiration, sooner)

    def test_ensure_token_renews_an_expired_one(self):
        token = self.document._portal_ensure_token()
        self._expire(self.document)
        self.assertNotEqual(self.document._portal_ensure_token(), token)

    def test_cron_tracks_new_links(self):
        self.document.access_token = "set-directly"
        self.assertFalse(self._token_of(self.document))
        self.Token._cron_rotate_tokens()
        self.assertEqual(len(self._token_of(self.document)), 1)

    def test_many_tokens_expiring_together_are_renewed_at_once(self):
        documents = self.Document.create([{"name": f"d{i}"} for i in range(50)])
        old = [document._portal_ensure_token() for document in documents]
        self.Token.search(
            [("res_model", "=", documents._name)]
        ).expiration = fields.Datetime.now() - timedelta(minutes=1)
        documents.flush()
        self.Token.flush()
        before = self.env.cr.sql_log_count
        self.Token._rotate_expired_tokens()
        self.Token.flush()
        self.assertLess(self.env.cr.sql_log_count - before, 30)
        self.assertFalse(any(documents.mapped("access_token")))
        self.assertEqual(len(old), 50)

    def test_record_without_company_follows_the_main_one(self):
        other = self.env["res.company"].create({"name": "Other"})
        self.env.ref("base.main_company").rotating_token_life = 2.0
        Token = self.Token.with_company(other)
        self.assertTrue(Token._get_expiration_for(self.partner))

    def test_unlink_removes_the_token(self):
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        self.document.unlink()
        self.assertEqual(token.state, "revoked")
        self.assertFalse(token.revoke_uid)

    def test_cron_removes_the_rows_of_deleted_records(self):
        token = self.Token.create({"res_model": self.document._name, "res_id": 0})
        self.Token._cron_rotate_tokens()
        self.assertEqual(token.state, "revoked")
        self.assertFalse(token.revoke_uid)

    def test_install_revokes_invitations_and_reset_links(self):
        Partner = self.env["res.partner"]
        for signup_type in ("signup", "reset"):
            self.partner.signup_prepare(signup_type)
            token = self.partner.signup_token
            self.assertEqual(
                Partner._signup_retrieve_partner(token, check_validity=True),
                self.partner,
            )
            post_init_hook(self.env.cr, self.env.registry)
            self.assertFalse(Partner._signup_retrieve_partner(token))
            # Inviting again must not bring the old link back
            self.partner.signup_prepare(signup_type)
            self.assertFalse(Partner._signup_retrieve_partner(token))
            new_token = self.partner.signup_token
            self.assertEqual(
                Partner._signup_retrieve_partner(new_token, check_validity=True),
                self.partner,
            )

    def test_signup_tokens_use_the_configured_lifetime(self):
        self.env.company.rotating_token_life = 2.0
        self.partner.signup_prepare("signup")
        token = self.partner.signup_token
        expiration = self.partner.signup_expiration
        self.partner.signup_prepare("reset")
        self.assertEqual(self.partner.signup_token, token)
        self.assertEqual(self.partner.signup_expiration, expiration)
        self.assertTrue(self.partner.signup_expiration)
        self.assertLessEqual(
            self.partner.signup_expiration,
            fields.Datetime.now() + timedelta(days=2),
        )

    def test_invitations_are_capped_at_six_days(self):
        self.env.company.rotating_token_life = 30.0
        self.partner.signup_prepare("signup")
        self.assertLessEqual(
            self.partner.signup_expiration,
            fields.Datetime.now() + timedelta(days=6),
        )

    def test_invitations_default_to_six_days_without_company_limit(self):
        self.env.company.rotating_token_life = 0.0
        self.partner.signup_prepare("signup")
        self.assertLessEqual(
            self.partner.signup_expiration,
            fields.Datetime.now() + timedelta(days=6),
        )

    def test_company_lifetime_shortens_pending_invitations_only(self):
        self.env.company.rotating_token_life = 30.0
        self.partner.signup_prepare("signup")
        initial_expiration = self.partner.signup_expiration
        self.env.company.rotating_token_life = 2.0
        self.assertLess(self.partner.signup_expiration, initial_expiration)
        self.assertLessEqual(
            self.partner.signup_expiration,
            fields.Datetime.now() + timedelta(days=2),
        )

    def test_company_lifetime_does_not_change_reset_expiration(self):
        reset_expiration = fields.Datetime.now() + timedelta(hours=24)
        self.partner.signup_prepare("reset", expiration=reset_expiration)
        self.env.company.rotating_token_life = 1.0
        self.assertEqual(self.partner.signup_expiration, reset_expiration)

    def test_signup_links_are_listed_and_can_be_revoked(self):
        self.partner.signup_cancel()
        self.partner.signup_prepare("signup")
        self.assertEqual(self.partner.signup_type, "signup")
        link = self.env["signup.token.link"].search(
            [("partner_id", "=", self.partner.id)]
        )
        self.assertEqual(link.signup_type, "signup")
        self.assertEqual(link.state, "active")
        link.action_revoke()
        self.assertFalse(self.partner.signup_token)
        self.assertFalse(
            self.env["signup.token.link"].search([("partner_id", "=", self.partner.id)])
        )
        reset_expiration = fields.Datetime.now() + timedelta(hours=24)
        self.partner.signup_prepare("reset", expiration=reset_expiration)
        reset_link = self.env["signup.token.link"].search(
            [("partner_id", "=", self.partner.id)]
        )
        self.assertEqual(reset_link.signup_type, "reset")
        self.assertEqual(reset_link.expiration, reset_expiration)
        reset_link.action_revoke()
        self.assertFalse(self.partner.signup_token)

    def test_token_menus_use_separate_models(self):
        self.assertEqual(
            self.env.ref(
                "portal_access_token_expiration.rotating_token_action"
            ).res_model,
            "rotating.token",
        )
        self.assertEqual(
            self.env.ref(
                "portal_access_token_expiration.signup_token_link_action"
            ).res_model,
            "signup.token.link",
        )

    def test_expired_and_replaced_tokens_are_kept_as_history(self):
        self.document._portal_ensure_token()
        first = self._token_of(self.document)
        self._expire(self.document)
        self.document._portal_ensure_token()
        self.assertEqual(first.state, "expired")
        self.assertTrue(first.closing_date)
        self.assertEqual(len(self._token_of(self.document)), 1)
        self.document.access_token = ""
        self.document._portal_ensure_token()
        self.assertEqual(
            self._history_of(self.document).mapped("state"), ["revoked", "expired"]
        )

    def test_revoke_from_the_history(self):
        link = self.document._portal_ensure_token()
        token = self._token_of(self.document)
        manager = self.env.ref("base.user_admin")
        token.with_user(manager).action_revoke()
        self.assertEqual(token.state, "revoked")
        self.assertEqual(token.revoke_uid, manager)
        self.assertFalse(self.document.access_token)
        self.assertFalse(self._open_mail_link(link))

    def test_revoke_needs_the_group(self):
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        public = self.env.ref("base.public_user")
        with self.assertRaises(AccessError):
            token.with_user(public).action_revoke()
        self.assertEqual(token.state, "active")

    def test_old_history_is_purged(self):
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        token.action_revoke()
        self.Token._purge_history()
        self.assertTrue(token.exists())
        token.closing_date = fields.Datetime.now() - timedelta(days=91)
        self.Token._purge_history()
        self.assertFalse(token.exists())

    def _add_rule(self, lifetime):
        return self.env["rotating.token.rule"].create(
            {
                "model_id": self.env["ir.model"]._get_id(self.Document._name),
                "lifetime": lifetime,
            }
        )

    def test_model_lifetime_overrides_the_company_one(self):
        self.env.company.rotating_token_life = 30.0
        self._add_rule(2.0)
        self.document._portal_ensure_token()
        limit = fields.Datetime.now() + timedelta(days=2)
        self.assertLessEqual(self._token_of(self.document).expiration, limit)

    def test_model_without_limit(self):
        self.env.company.rotating_token_life = 30.0
        self._add_rule(0.0)
        self.document._portal_ensure_token()
        self.assertFalse(self._token_of(self.document).expiration)

    def test_new_model_lifetime_shortens_shared_links(self):
        self.document._portal_ensure_token()
        self.assertFalse(self._token_of(self.document).expiration)
        self._add_rule(1.0)
        self.assertTrue(self._token_of(self.document).expiration)

    def test_model_outside_the_portal_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.env["rotating.token.rule"].create(
                {"model_id": self.env["ir.model"]._get_id("res.country")}
            )

    def test_history_cannot_be_rewritten(self):
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        manager = self.env.ref("base.user_admin")
        with self.assertRaises(UserError):
            token.with_user(manager).state = "expired"
        token.with_user(manager).expiration = fields.Datetime.now()
        token.with_user(manager).action_revoke()
        for values in ({"state": "active"}, {"revoke_uid": False}):
            with self.assertRaises(UserError):
                token.with_user(manager).write(values)
        with self.assertRaises(UserError):
            token.with_user(manager).expiration = fields.Datetime.now()

    def test_editing_a_model_lifetime_only_shortens(self):
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        rule = self._add_rule(10.0)
        first = token.expiration
        rule.lifetime = 2.0
        shorter = token.expiration
        self.assertLess(shorter, first)
        rule.lifetime = 20.0
        self.assertEqual(token.expiration, shorter)

    def test_company_lifetime_leaves_a_model_without_limit_alone(self):
        self._add_rule(0.0)
        self.document._portal_ensure_token()
        self.env.company.rotating_token_life = 1.0
        self.assertFalse(self._token_of(self.document).expiration)

    def test_history_can_be_kept_forever(self):
        self.env["ir.config_parameter"].set_param(
            "portal_access_token_expiration.history_days", "0"
        )
        self.document._portal_ensure_token()
        token = self._token_of(self.document)
        token.action_revoke()
        token.closing_date = fields.Datetime.now() - timedelta(days=1000)
        self.Token._purge_history()
        self.assertTrue(token.exists())

    def test_cron_runs_again_while_there_is_work_left(self):
        documents = self.Document.create([{"name": f"d{i}"} for i in range(3)])
        for document in documents:
            document._portal_ensure_token()
            self._expire(document)
        cron = self.env.ref("portal_access_token_expiration.cron_rotate_tokens")
        if hasattr(cron, "_trigger"):
            triggers = self.env["ir.cron.trigger"].search_count
            before = triggers([("cron_id", "=", cron.id)])
        self.Token._cron_rotate_tokens(batch_size=2)
        if hasattr(cron, "_trigger"):
            self.assertEqual(triggers([("cron_id", "=", cron.id)]), before + 1)
        else:
            self.assertLessEqual(cron.nextcall, fields.Datetime.now())
        self.assertEqual(len(documents.filtered("access_token")), 1)
        self.Token._cron_rotate_tokens(batch_size=2)
        self.assertFalse(documents.filtered("access_token"))
