# Copyright 2017 Therp BV <http://therp.nl>
# Copyright 2021 Camptocamp <https://camptocamp.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
# pylint: disable=consider-merging-classes-inherited
from odoo import fields, models
from odoo.tools import sql

from ..identifier_adapter import IdentifierAdapter


class CreateIndexesLine(models.TransientModel):
    _inherit = "cleanup.purge.line"
    _name = "cleanup.create_indexes.line"
    _description = "Cleanup Create Indexes line"

    purged = fields.Boolean("Created")
    wizard_id = fields.Many2one("cleanup.create_indexes.wizard")
    field_id = fields.Many2one("ir.model.fields", required=True)

    def purge(self):
        for field in self.mapped("field_id"):
            model = self.env[field.model]
            name = sql.make_index_name(model._table, field.name)
            model_field = model._fields.get(field.name)
            index_type = (model_field.index if model_field else None) or field.index
            where = ""
            method = "btree"
            expression = f'"{field.name}"'
            if index_type == "trigram":
                if model_field and model_field.translate:
                    expression = f"(jsonb_path_query_array({expression}, '$.*')::text)"
                expression = f"{expression} gin_trgm_ops"
                method = "gin"
            elif index_type == "btree_not_null":
                where = f"{expression} IS NOT NULL"
                if model_field and model_field.company_dependent:
                    expression = f"({expression} IS NOT NULL)"
            sql.create_index(
                self.env.cr,
                name,
                model._table,
                [expression],
                method=method,
                where=where,
            )
            self.env.cr.execute("analyze %s", (IdentifierAdapter(model._table),))
        self.write(
            {
                "purged": True,
            }
        )
