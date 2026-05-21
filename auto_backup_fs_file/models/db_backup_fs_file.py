# Copyright 2025 Binhex
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from odoo.addons.fs_file import fields as fs_fields


class DbBackupFsFile(models.Model):
    _name = "db.backup.fs.file"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Database Backup Files"

    name = fields.Char("Backup Filename", required=True)
    db_backup_id = fields.Many2one("db.backup", string="DB Backup", required=True)
    backup_file = fs_fields.FSFile(
        required=False,
        help="The file that contains the database backup",
    )
    is_expired = fields.Boolean(
        compute="_compute_is_expired",
        help="Indicates whether the backup has exceeded its storage time.",
    )

    def _compute_is_expired(self):
        """Compute whether the backup has exceeded its storage time."""
        for record in self:
            days_to_keep = record.db_backup_id.days_to_keep
            if days_to_keep:
                expiration_date = fields.Datetime.add(
                    record.create_date, days=days_to_keep
                )
                record.is_expired = fields.Datetime.now() > expiration_date
            else:
                record.is_expired = False

    @api.model
    def fs_storage(self):
        """Return the fs.storage linked to the backup_file field (or model).

        storage 16.0 has no get_storage_code_by_model_field() (it was added
        in 18.0), so resolve the code by field/model mirroring that method
        and resolve it through get_by_code(). Always returns a
        singleton-or-empty recordset, never False or several records:
        fs_attachment constrains one storage per field and per model.
        """
        FsStorage = self.env["fs.storage"]
        code = None
        field = (
            self.env["ir.model.fields"]
            .sudo()
            .search([("model", "=", self._name), ("name", "=", "backup_file")], limit=1)
        )
        if field:
            storage = (
                FsStorage.sudo()
                .search([])
                .filtered_domain([("field_ids", "in", [field.id])])
            )
            if storage:
                code = storage[:1].code
        if not code:
            model = (
                self.env["ir.model"]
                .sudo()
                .search([("model", "=", self._name)], limit=1)
            )
            if model:
                storage = (
                    FsStorage.sudo()
                    .search([])
                    .filtered_domain([("model_ids", "in", [model.id])])
                )
                if storage:
                    code = storage[:1].code
        return FsStorage.get_by_code(code)[:1]

    def get_fs_storage_filename(self):
        self.ensure_one()
        return self.backup_file.attachment.store_fname.split("://")[-1]
