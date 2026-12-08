# Copyright 2026 Smile
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from odoo import http
from odoo.http import router
from odoo.tests.common import BaseCase
from odoo.tools import config

from .. import override


class TestDbfilterFromHeader(BaseCase):
    def _restore_db_filter(self, orig_router_db_filter, orig_db_filter_org):
        router.db_filter = orig_router_db_filter
        override.db_filter_org = orig_db_filter_org
        for module in list(sys.modules.values()):
            func = getattr(module, "__dict__", {}).get("db_filter")
            if module is not override and (
                getattr(func, "__module__", None) == override.__name__
            ):
                module.db_filter = orig_router_db_filter

    def _call_db_filter(self, dbs, environ, base_dbs=None):
        token = http.request_var.set(
            SimpleNamespace(httprequest=SimpleNamespace(environ=environ))
        )
        self.addCleanup(http.request_var.reset, token)
        with patch.object(
            override,
            "db_filter_org",
            side_effect=lambda items, host=None: (
                list(items) if base_dbs is None else list(base_dbs)
            ),
        ):
            return override.db_filter(dbs)

    def test_db_filter_with_header(self):
        dbs = ["prod_1", "prod_2", "staging_1"]
        self.assertEqual(
            self._call_db_filter(dbs, {"HTTP_X_ODOO_DBFILTER": "^prod_"}),
            ["prod_1", "prod_2"],
        )

    def test_db_filter_without_header(self):
        dbs = ["prod_1", "prod_2", "staging_1"]
        self.assertEqual(self._call_db_filter(dbs, {}), dbs)

    def test_db_filter_respects_original_filter(self):
        dbs = ["prod_1", "prod_2", "staging_1"]
        self.assertEqual(
            self._call_db_filter(
                dbs,
                {"HTTP_X_ODOO_DBFILTER": "^prod_"},
                base_dbs=["prod_1", "staging_1"],
            ),
            ["prod_1"],
        )

    def test_monkey_patch_router_db_filter(self):
        orig_router_db_filter = router.db_filter
        orig_db_filter_org = override.db_filter_org

        self.addCleanup(
            self._restore_db_filter, orig_router_db_filter, orig_db_filter_org
        )
        # Ensure reload captures the unpatched router.db_filter
        if orig_router_db_filter is override.db_filter:
            router.db_filter = orig_db_filter_org
        with patch.object(
            config,
            "options",
            config.options.new_child(
                {
                    "proxy_mode": True,
                    "server_wide_modules": ["base", "web", "dbfilter_from_header"],
                }
            ),
        ):
            importlib.reload(override)
            self.assertIs(router.db_filter, override.db_filter)

    def test_monkey_patch_already_imported_modules(self):
        orig_router_db_filter = router.db_filter
        orig_db_filter_org = override.db_filter_org
        if orig_router_db_filter is override.db_filter:
            orig_router_db_filter = orig_db_filter_org
        bound = [
            module
            for module in list(sys.modules.values())
            if getattr(module, "__dict__", {}).get("db_filter") is orig_router_db_filter
        ]
        # Simulate a module doing `from odoo.http.router import db_filter`
        # before the server wide module is loaded
        fake_module = ModuleType("dbfilter_from_header_fake_controller")
        fake_module.db_filter = orig_router_db_filter
        sys.modules[fake_module.__name__] = fake_module

        self.addCleanup(sys.modules.pop, fake_module.__name__, None)
        self.addCleanup(
            self._restore_db_filter, orig_router_db_filter, orig_db_filter_org
        )
        router.db_filter = orig_router_db_filter
        with patch.object(
            config,
            "options",
            config.options.new_child(
                {
                    "proxy_mode": True,
                    "server_wide_modules": ["base", "web", "dbfilter_from_header"],
                }
            ),
        ):
            importlib.reload(override)
        self.assertIs(fake_module.db_filter, override.db_filter)
        for module in bound:
            self.assertIs(module.db_filter, override.db_filter)
