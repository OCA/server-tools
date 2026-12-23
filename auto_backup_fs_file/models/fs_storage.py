# Copyright 2025 Binhex
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import os

from odoo import models, tools


class FSStorage(models.Model):
    _inherit = "fs.storage"

    def _get_filesystem_storage_path(self):
        self.ensure_one()
        if self.code != "odoobackupfs":
            return super()._get_filesystem_storage_path()
        path = os.path.join(
            tools.config["data_dir"], "backups", self.env.cr.dbname, "fs_file"
        )
        if not os.path.exists(path):
            os.makedirs(path)
        return path
