# Copyright 2026 Camptocamp SA <https://www.camptocamp.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import os
from unittest import mock

import odoo.service.server
import odoo.sql_db
from odoo.tests.common import TransactionCase

from ..models import cron

ENV_KEYS = (
    "ODOO_CRON_DB_HOST",
    "ODOO_CRON_DB_PORT",
    "ODOO_IMDISPATCHER_DB_HOST",
    "ODOO_IMDISPATCHER_DB_PORT",
)


class TestCronAltConnection(TransactionCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, cron._cron_context, "redirect", False)
        environ = {k: v for k, v in os.environ.items() if k not in ENV_KEYS}
        patcher = mock.patch.dict(os.environ, environ, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config_values = {}
        # only the module's reference: odoo's config is left untouched
        patcher = mock.patch.object(cron, "config", self.config_values)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(
            cron,
            "_orig_connection_info_for",
            side_effect=lambda db: (
                db,
                {"host": "pgbouncer", "port": 6432, "database": db, "user": "odoo"},
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_patches_installed(self):
        self.assertIs(odoo.sql_db.connection_info_for, cron.connection_info_for)
        self.assertIs(odoo.service.server.WorkerCron.start, cron._worker_cron_start)
        self.assertIs(odoo.service.server.ThreadedServer.cron_thread, cron._cron_thread)

    def test_config_precedence(self):
        self.assertIsNone(cron._cron_db_config("host"))
        self.config_values["imdispatcher_db_host"] = "bus-cfg"
        self.assertEqual(cron._cron_db_config("host"), "bus-cfg")
        os.environ["ODOO_IMDISPATCHER_DB_HOST"] = "bus-env"
        self.assertEqual(cron._cron_db_config("host"), "bus-env")
        self.config_values["cron_db_host"] = "cron-cfg"
        self.assertEqual(cron._cron_db_config("host"), "cron-cfg")
        os.environ["ODOO_CRON_DB_HOST"] = "cron-env"
        self.assertEqual(cron._cron_db_config("host"), "cron-env")

    def test_redirect_postgres_when_flag_set(self):
        os.environ["ODOO_IMDISPATCHER_DB_HOST"] = "db"
        os.environ["ODOO_IMDISPATCHER_DB_PORT"] = "5432"
        cron._cron_context.redirect = True
        db_name, info = cron.connection_info_for("postgres")
        self.assertEqual(db_name, "postgres")
        self.assertEqual(info["host"], "db")
        self.assertEqual(info["port"], "5432")
        self.assertEqual(info["user"], "odoo")

    def test_no_redirect_when_flag_unset(self):
        os.environ["ODOO_IMDISPATCHER_DB_HOST"] = "db"
        _db_name, info = cron.connection_info_for("postgres")
        self.assertEqual(info["host"], "pgbouncer")
        self.assertEqual(info["port"], 6432)

    def test_no_redirect_for_other_database(self):
        os.environ["ODOO_IMDISPATCHER_DB_HOST"] = "db"
        cron._cron_context.redirect = True
        _db_name, info = cron.connection_info_for("business_db")
        self.assertEqual(info["host"], "pgbouncer")

    def test_no_redirect_without_settings(self):
        cron._cron_context.redirect = True
        _db_name, info = cron.connection_info_for("postgres")
        self.assertEqual(info["host"], "pgbouncer")
        self.assertEqual(info["port"], 6432)

    def test_worker_cron_start_scopes_flag(self):
        seen = []

        def fake_start(worker):
            seen.append(cron._redirect_active())

        with mock.patch.object(cron, "_orig_worker_cron_start", fake_start):
            cron._worker_cron_start(mock.Mock())
        self.assertEqual(seen, [True])
        self.assertFalse(cron._redirect_active())

    def test_worker_cron_start_resets_flag_on_error(self):
        def fake_start(worker):
            raise RuntimeError("boom")

        with mock.patch.object(cron, "_orig_worker_cron_start", fake_start):
            with self.assertRaises(RuntimeError):
                cron._worker_cron_start(mock.Mock())
        self.assertFalse(cron._redirect_active())

    def test_cron_thread_sets_flag(self):
        seen = []

        def fake_cron_thread(server, number):
            seen.append((number, cron._redirect_active()))

        with mock.patch.object(cron, "_orig_cron_thread", fake_cron_thread):
            cron._cron_thread(mock.Mock(), 3)
        self.assertEqual(seen, [(3, True)])
