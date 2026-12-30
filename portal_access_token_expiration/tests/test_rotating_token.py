# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestRotatingToken(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Token = cls.env["rotating.token"]

    def _make_token(self, expiration):
        return self.Token.create(
            {
                "res_model": "res.partner",
                "res_id": 0,
                "expiration": expiration,
            }
        )

    def test_negative_default_lifetime_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.env.company.rotating_token_life = -1.0

    def test_is_expired(self):
        now = fields.Datetime.now()
        self.assertTrue(self._make_token(now - timedelta(minutes=1)).is_expired())
        self.assertFalse(self._make_token(now + timedelta(days=1)).is_expired())
        self.assertFalse(self._make_token(False).is_expired())

    def test_token_cannot_be_duplicated(self):
        token = self._make_token(False)
        with self.assertRaises(UserError):
            token.copy()

    def test_cron_closes_expired_orphan_tokens_only(self):
        now = fields.Datetime.now()
        expired = self._make_token(now - timedelta(days=1))
        valid = self._make_token(now + timedelta(days=1))
        forever = self._make_token(False)
        self.Token._cron_rotate_tokens()
        self.assertEqual(expired.state, "expired")
        self.assertTrue(valid.exists())
        self.assertTrue(forever.exists())
