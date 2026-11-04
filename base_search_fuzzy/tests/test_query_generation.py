# Copyright 2016 ForgeFlow S.L.
# Copyright 2016 Serpent Consulting Services Pvt. Ltd.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.orm.domains import CONDITION_OPERATORS
from odoo.tools import SQL

from odoo.addons.base.tests.common import BaseCommon


class QueryGenerationCase(BaseCommon):
    _test_user_groups = (
        "base.group_user",
        "base.group_system",
        "base.group_partner_manager",
    )

    @classmethod
    def setUpClass(self):
        super().setUpClass()
        self.ResPartner = self.env["res.partner"]
        self.TrgmIndex = self.env["trgm.index"]
        self.ResPartnerCategory = self.env["res.partner.category"]

    def test_fuzzy_where_generation(self):
        """Check the generation of the where clause."""
        # the added fuzzy search operator should be available in the allowed
        # operators
        self.assertIn("%", CONDITION_OPERATORS)
        # create new query with fuzzy search operator
        query = self.ResPartner._search(
            [("name", "%", "test")], active_test=False, bypass_access=True
        )
        complete_where = self.env.cr.mogrify(
            SQL("SELECT FROM %s WHERE %s", query.from_clause, query.where_clause)
        )
        self.assertEqual(
            complete_where,
            b'SELECT FROM "res_partner" WHERE ("res_partner"."name") % \'test\'',
        )

    def test_fuzzy_where_generation_translatable(self):
        """Check the generation of the where clause for translatable fields."""
        # create new query with fuzzy search operator
        query = self.ResPartnerCategory.with_context(lang="en_US")._search(
            [("name", "%", "Goschaeftlic")], active_test=False, bypass_access=True
        )
        complete_where = self.env.cr.mogrify(
            SQL("SELECT FROM %s WHERE %s", query.from_clause, query.where_clause)
        )
        self.assertEqual(
            complete_where,
            b'SELECT FROM "res_partner_category" WHERE '
            b"(\"res_partner_category\".\"name\"->>'en_US') % 'Goschaeftlic'",
        )

    def test_fuzzy_search(self):
        """Test the fuzzy search itself."""
        if self.TrgmIndex._trgm_extension_exists() != "installed":
            return
        if not self.TrgmIndex.index_exists("res.partner", "name"):
            field_partner_name = self.env.ref("base.field_res_partner__name")
            self.TrgmIndex.create(
                {"field_id": field_partner_name.id, "index_type": "gin"}
            )
        partner1, partner2, partner3 = self.ResPartner.create(
            [{"name": "John Smith"}, {"name": "John Smizz"}, {"name": "Linus Torvalds"}]
        )
        res = self.ResPartner.search([("name", "%", "Jon Smith")])
        self.assertIn(partner1.id, res.ids)
        self.assertIn(partner2.id, res.ids)
        self.assertNotIn(partner3.id, res.ids)
        res = self.ResPartner.search([("name", "%", "Smith John")])
        self.assertIn(partner1.id, res.ids)
        self.assertIn(partner2.id, res.ids)
        self.assertNotIn(partner3.id, res.ids)

    def test_fuzzy_search_translatable(self):
        """Test the fuzzy search on a translatable field."""
        if self.TrgmIndex._trgm_extension_exists() != "installed":
            return
        if not self.TrgmIndex.index_exists("res.partner.category", "name"):
            field_category_name = self.env.ref("base.field_res_partner_category__name")
            trgm = self.TrgmIndex.create(
                {
                    "field_id": field_category_name.id,
                    "index_type": "gin",
                    "lang": "en_US",
                }
            )
            self.env.cr.execute(
                "SELECT 1 FROM pg_indexes WHERE indexname = %s",
                (trgm.index_name,),
            )
            self.assertIsNotNone(
                self.env.cr.fetchone(),
                "create() should have built the expression index",
            )
        Category = self.ResPartnerCategory.with_context(lang="en_US")
        cat1, cat2, cat3 = Category.create(
            [
                {"name": "Goschaeftlich"},
                {"name": "Goschaeftlech"},
                {"name": "Retailer"},
            ]
        )
        res = Category.search([("name", "%", "Goschaeftlic")])
        self.assertIn(cat1.id, res.ids)
        self.assertIn(cat2.id, res.ids)
        self.assertNotIn(cat3.id, res.ids)

    def test_negated_fuzzy_search(self):
        if self.TrgmIndex._trgm_extension_exists() != "installed":
            self.skipTest("PostgreSQL extension pg_trgm is not installed")
        similar, different, _outside_domain = self.ResPartner.create(
            [
                {"name": "John Smith"},
                {"name": "Linus Torvalds"},
                {"name": "Ada Lovelace"},
            ]
        )
        candidates = Domain("id", "in", (similar | different).ids)
        fuzzy_match = Domain("name", "%", "Jon Smith")
        matches = self.ResPartner.search(candidates & ~fuzzy_match)
        self.assertEqual(matches, different)

    def test_index_exists_unknown_field(self):
        self.assertFalse(
            self.TrgmIndex.index_exists("res.partner", "this_field_does_not_exist")
        )

    def test_fuzzy_search_uses_translation_and_falls_back_to_english(self):
        if self.TrgmIndex._trgm_extension_exists() != "installed":
            self.skipTest("PostgreSQL extension pg_trgm is not installed")
        self.env["res.lang"].sudo()._activate_lang("es_ES")
        field = self.env.ref("base.field_res_partner_category__name")
        index = self.TrgmIndex.create(
            {"field_id": field.id, "index_type": "gist", "lang": "es_ES"}
        )
        self.env.cr.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE tablename = 'res_partner_category' AND indexname = %s
            """,
            (index.index_name,),
        )
        definition = self.env.cr.fetchone()
        self.assertIsNotNone(definition)
        self.assertIn("USING gist", definition[0])
        self.assertIn("COALESCE", definition[0])
        self.assertIn("'es_ES'", definition[0])
        self.assertIn("'en_US'", definition[0])
        categories = self.ResPartnerCategory.with_context(lang="en_US")
        translated, fallback, overridden = categories.create(
            [{"name": "Retailer"}, {"name": "Distribuidor"}, {"name": "Distribuidor"}]
        )
        translated.update_field_translations("name", {"es_ES": "Distribuidor"})
        overridden.update_field_translations("name", {"es_ES": "Minorista"})
        matches = categories.with_context(lang="es_ES").search(
            [
                ("id", "in", (translated | fallback | overridden).ids),
                ("name", "%", "Distribudor"),
            ]
        )
        self.assertEqual(set(matches.ids), {translated.id, fallback.id})

    def test_create_index_without_pg_trgm_raises_user_error(self):
        field = self.env.ref("base.field_res_partner__ref")
        with (
            patch.object(
                type(self.TrgmIndex), "_trgm_extension_exists", return_value="missing"
            ),
            self.assertLogs(
                "odoo.addons.base_search_fuzzy.models.trgm_index", level="WARNING"
            ) as logs,
            self.assertRaisesRegex(UserError, "pg_trgm"),
            self.env.cr.savepoint(),
        ):
            self.TrgmIndex.create({"field_id": field.id})
        self.assertIn("postgres-contrib", logs.records[0].getMessage())

    def test_create_then_unlink_drops_postgres_indexes(self):
        if self.TrgmIndex._trgm_extension_exists() != "installed":
            self.skipTest("PostgreSQL extension pg_trgm is not installed")
        field = self.env.ref("base.field_res_partner__ref")
        indexes = self.TrgmIndex.create(
            [
                {"field_id": field.id, "index_type": "gin"},
                {"field_id": field.id, "index_type": "gist"},
            ]
        )
        index_names = tuple(indexes.mapped("index_name"))
        self.assertEqual(len(set(index_names)), 2)
        self.assertTrue(self.TrgmIndex.index_exists("res.partner", "ref"))
        query = """
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'res_partner' AND indexname IN %s
            """
        self.env.cr.execute(query, (index_names,))
        self.assertCountEqual(self.env.cr.fetchall(), [(name,) for name in index_names])
        indexes.unlink()
        self.assertFalse(self.TrgmIndex.index_exists("res.partner", "ref"))
        self.env.cr.execute(query, (index_names,))
        self.assertFalse(self.env.cr.fetchall())

    def test_get_not_used_index_collides_on_other_table(self):
        # name_gin_idx is taken by the module's demo data
        self.env.cr.execute(
            "CREATE INDEX collide_gin_idx ON res_users USING btree (login)"
        )
        try:
            taken, suggested = self.TrgmIndex.get_not_used_index(
                "collide_gin_idx", "res_partner"
            )
            self.assertFalse(taken)
            self.assertEqual(suggested, "collide_gin_idx2")
        finally:
            self.env.cr.execute("DROP INDEX IF EXISTS collide_gin_idx")

    def test_get_not_used_index_same_table_reuses(self):
        self.env.cr.execute(
            "CREATE INDEX reuse_gin_idx ON res_partner USING btree (name)"
        )
        try:
            taken, suggested = self.TrgmIndex.get_not_used_index(
                "reuse_gin_idx", "res_partner"
            )
            self.assertTrue(taken)
            self.assertEqual(suggested, "reuse_gin_idx")
        finally:
            self.env.cr.execute("DROP INDEX IF EXISTS reuse_gin_idx")
