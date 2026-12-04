# Copyright 2021 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from contextlib import contextmanager
from unittest.mock import patch

import odoo
from odoo.modules.registry import Registry
from odoo.tests import common
from odoo.tests.common import BaseCase, tagged

ADMIN_USER_ID = common.ADMIN_USER_ID


@contextmanager
def environment():
    """Return an environment with a new cursor for the current database; the
    cursor is committed and closed after the context block.
    """
    registry = Registry(common.get_db_name())
    with registry.cursor() as cr:
        env = odoo.api.Environment(cr, ADMIN_USER_ID, {})
        env.user.group_ids |= env.ref("base.group_system")
        yield env


# Use post_install to get all models loaded more info: odoo/odoo#13458
@tagged("post_install", "-at_install")
class Common(BaseCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.registry = Registry(common.get_db_name())

        def signal_changes(cr, names):
            if "registry" in names:
                if not cls.registry.ready:
                    return
                cls.registry.registry_sequence += 1
                for key, (seq, _data) in cls.registry.registry_caches__.items():
                    cls.registry.registry_caches__[key] = (seq + 1, {})
            elif names:
                for name in names:
                    cls.registry.registry_caches__[name] = (
                        cls.registry.registry_caches__[name][0] + 1,
                        {},
                    )

        def get_sequences(cr):
            return cls.registry.registry_sequence, {
                name: val[0] for name, val in cls.registry.registry_caches__.items()
            }

        def reset_registry(registry, *, registry_sequence, caches):
            registry.registry_sequence = registry_sequence
            registry.registry_caches__ = caches

        cls.addClassCleanup(
            reset_registry,
            cls.registry,
            registry_sequence=cls.registry.registry_sequence,
            caches=cls.registry.registry_caches__.copy(),
        )
        cls.startClassPatcher(
            patch.object(cls.registry, "_signal_changes", signal_changes)
        )
        cls.startClassPatcher(
            patch.object(cls.registry, "get_sequences", get_sequences)
        )
