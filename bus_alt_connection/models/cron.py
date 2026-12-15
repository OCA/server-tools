# Copyright 2026 Vauxoo <https://www.vauxoo.com>
# Copyright 2026 Camptocamp SA <https://www.camptocamp.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Redirect the cron workers' ``LISTEN cron_trigger`` connection.

Since Odoo 15, the cron workers (prefork) and cron threads (threaded server)
keep a long-lived connection to the ``postgres`` database on which they
``LISTEN cron_trigger``, to be woken up when a cron is triggered. Like the bus
``LISTEN imbus`` connection, it does not work through PgBouncer in
``transaction`` pooling mode: the notifications are lost and the triggered
crons only run on the next periodic wake-up.

Core gives no hook to alter only that connection: both entry points call
``odoo.sql_db.db_connect("postgres")`` directly. So the cron entry points set a
thread-local flag, and ``connection_info_for`` redirects the connections to the
``postgres`` database to the alternate host/port while the flag is set.
"""

import logging
import os
import threading

import odoo.service.server
import odoo.sql_db
from odoo.tools import config

_logger = logging.getLogger(__name__)

_cron_context = threading.local()

_PATCH_MARKER = "_bus_alt_connection_cron_patch"


def _cron_db_config(param):
    """Return the alternate connection parameter for the cron listener.

    Falls back to the imdispatcher (bus) settings, so a single configuration
    redirects both LISTEN connections.
    """
    return (
        os.environ.get("ODOO_CRON_DB_%s" % param.upper())
        or config.get("cron_db_" + param)
        or os.environ.get("ODOO_IMDISPATCHER_DB_%s" % param.upper())
        or config.get("imdispatcher_db_" + param)
    )


def _redirect_active():
    return getattr(_cron_context, "redirect", False)


def connection_info_for(db_or_uri, *args, **kwargs):
    db_name, connection_info = _orig_connection_info_for(db_or_uri, *args, **kwargs)
    if db_or_uri == "postgres" and _redirect_active() and "dsn" not in connection_info:
        for p in ("host", "port"):
            cfg = _cron_db_config(p)
            if cfg:
                connection_info[p] = cfg
        _logger.debug(
            "cron connection to db postgres via %s:%s",
            connection_info.get("host"),
            connection_info.get("port"),
        )
    return db_name, connection_info


def _worker_cron_start(self):
    # Prefork: the LISTEN connection is opened once, in start(). Only redirect
    # during that call so that the other connections to the "postgres"
    # database made later by the worker keep going through PgBouncer.
    _cron_context.redirect = True
    try:
        return _orig_worker_cron_start(self)
    finally:
        _cron_context.redirect = False


def _cron_thread(self, number):
    # Threaded server: the LISTEN connection is (re)opened inside the
    # thread's endless loop, each time limit_time_worker_cron is reached, so
    # the flag stays set for the life of the thread.
    _cron_context.redirect = True
    return _orig_cron_thread(self, number)


if getattr(odoo.sql_db.connection_info_for, _PATCH_MARKER, False):
    # Already patched (module imported twice): keep the first originals.
    _orig_connection_info_for = odoo.sql_db.connection_info_for._orig
    _orig_worker_cron_start = odoo.service.server.WorkerCron.start._orig
    _orig_cron_thread = odoo.service.server.ThreadedServer.cron_thread._orig
else:
    _orig_connection_info_for = odoo.sql_db.connection_info_for
    _orig_worker_cron_start = odoo.service.server.WorkerCron.start
    _orig_cron_thread = odoo.service.server.ThreadedServer.cron_thread

for _patch, _orig in (
    (connection_info_for, _orig_connection_info_for),
    (_worker_cron_start, _orig_worker_cron_start),
    (_cron_thread, _orig_cron_thread),
):
    setattr(_patch, _PATCH_MARKER, True)
    _patch._orig = _orig

odoo.sql_db.connection_info_for = connection_info_for
odoo.service.server.WorkerCron.start = _worker_cron_start
odoo.service.server.ThreadedServer.cron_thread = _cron_thread

if _cron_db_config("host") or _cron_db_config("port"):
    _logger.info(
        "cron LISTEN connections will go via %s:%s",
        _cron_db_config("host") or config.get("db_host") or "<default>",
        _cron_db_config("port") or config.get("db_port") or "<default>",
    )
