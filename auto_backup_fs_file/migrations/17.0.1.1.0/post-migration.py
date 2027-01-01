# Copyright 2025 Binhex
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import os
import shutil

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Move existing fs_file backup files out of the filestore."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    storage = env["fs.storage"].get_by_code("odoobackupfs")
    if not storage:
        return
    directory_path = (storage.get_directory_path() or "").strip("/")
    old_root = os.path.join(
        env["ir.attachment"]._filestore(), "storage", directory_path
    )
    new_root = os.path.join(storage._get_filesystem_storage_path(), directory_path)
    cr.execute(
        """
        SELECT store_fname
          FROM ir_attachment
         WHERE res_model = 'db.backup.fs.file'
           AND res_field = 'backup_file'
           AND store_fname LIKE 'odoobackupfs://%'
        """
    )
    for (store_fname,) in cr.fetchall():
        relative_path = store_fname.partition("://")[2]
        source = os.path.join(old_root, relative_path)
        target = os.path.join(new_root, relative_path)
        if not os.path.exists(source):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.move(source, target)
        _logger.info("Moved backup file %s to %s", source, target)
