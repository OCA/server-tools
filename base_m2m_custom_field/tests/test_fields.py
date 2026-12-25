from unittest.mock import Mock, patch

from odoo import fields
from odoo.tests import TransactionCase


class TestMany2manyCustom(TransactionCase):
    def test_update_db_skips_table_when_disabled(self):
        field = fields.Many2manyCustom(
            "res.partner",
            "test_m2m_custom_rel",
            "custom_id",
            "partner_id",
        )
        field.create_table = False

        with patch.object(fields.Many2many, "update_db") as update_db:
            self.assertIsNone(field.update_db(Mock(), []))

        update_db.assert_not_called()

    def test_update_db_delegates_when_enabled(self):
        field = fields.Many2manyCustom(
            "res.partner",
            "test_m2m_custom_rel",
            "custom_id",
            "partner_id",
        )
        model = Mock()
        columns = ["custom_id", "partner_id"]
        expected = object()

        with patch.object(
            fields.Many2many, "update_db", return_value=expected
        ) as update_db:
            result = field.update_db(model, columns)

        self.assertIs(result, expected)
        update_db.assert_called_once_with(model, columns)
