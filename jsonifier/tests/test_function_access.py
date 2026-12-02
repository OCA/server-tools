# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests.common import TransactionCase


class TestJsonifyFunctionAccess(TransactionCase):
    """A parser decides which methods run on the records and which fields are
    read, so jsonify stays a server-side API and a parser may name only the
    methods that RPC could call too, plus the jsonifier helpers.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.partner = cls.env["res.partner"].create({"name": "My Partner"})
        cls.child = cls.env["res.partner"].create(
            {"name": "Child", "parent_id": cls.partner.id}
        )

    def _jsonify_strict(self, function, field_name="name"):
        parser = {"fields": [{"name": field_name, "function": function}]}
        return self.child.with_context(jsonify_record_strict=True).jsonify(
            parser, one=True
        )

    def test_jsonify_not_callable_remotely(self):
        with self.assertRaisesRegex(
            AccessError,
            r"Private methods \(such as 'res\.partner\.jsonify'\) cannot be "
            r"called remotely",
        ):
            get_public_method(self.env["res.partner"], "jsonify")

    def test_private_function_refused(self):
        with self.assertRaisesRegex(
            AccessError,
            r"_compute_display_name of res\.partner cannot be used as a "
            r"jsonify function",
        ):
            self._jsonify_strict("_compute_display_name")

    def test_api_private_function_refused(self):
        with self.assertRaisesRegex(
            AccessError, r"mapped of res\.partner cannot be used as a jsonify function"
        ):
            self._jsonify_strict("mapped")

    def test_helper_function_allowed(self):
        self.assertEqual(
            self._jsonify_strict("_jsonify_m2o_to_id", field_name="parent_id"),
            {"parent_id": self.partner.id},
        )
