# Copyright (c) Odoo SA 2017
# @author Nicolas Seinlet
# Copyright (c) ACSONE SA 2022
# @author Stéphane Bidoul
import contextlib
import json
import logging
import os
import time
from collections.abc import Iterable

import psycopg2

import odoo
from odoo.http import session as http_session

_logger = logging.getLogger(__name__)

lock = None
if odoo.evented:
    import gevent.lock

    lock = gevent.lock.RLock()
elif odoo.tools.config["workers"] == 0:
    import threading

    lock = threading.RLock()


def with_lock(func):
    def wrapper(*args, **kwargs):
        try:
            if lock is not None:
                lock.acquire()
            return func(*args, **kwargs)
        finally:
            if lock is not None:
                lock.release()

    return wrapper


def with_cursor(func):
    def wrapper(self, *args, **kwargs):
        tries = 0
        while True:
            tries += 1
            try:
                self._ensure_connection()
                return func(self, *args, **kwargs)
            except (psycopg2.InterfaceError, psycopg2.OperationalError):
                self._close_connection()
                if tries > 4:
                    _logger.warning(
                        "session_db operation try %s/5 failed, aborting", tries
                    )
                    raise
                _logger.info("session_db operation try %s/5 failed, retrying", tries)

    return wrapper


class PGSessionStore(http_session.SessionStore):
    def __init__(self, /, uri: str, session_cls=http_session.Session):
        # We intentionally don't call super, because the base class is the file
        # system session store, which needs a path that we don't have.
        # Hopefully upstream will introduce an abstract base session store in
        # the future.
        self.session_cls: type[http_session.Session] = session_cls
        self._uri = uri
        self._cursor = None
        self._open_connection()
        self._setup_db()

    def __del__(self):
        self._close_connection()

    @with_lock
    def _ensure_connection(self):
        if self._cursor is None:
            self._open_connection()

    @with_lock
    def _open_connection(self):
        self._close_connection()
        cnx = odoo.sql_db.db_connect(self._uri, allow_uri=True)
        self._cursor = cnx.cursor()
        self._cursor._cnx.autocommit = True

    @with_lock
    def _close_connection(self):
        """Return cursor to the pool."""
        if self._cursor is not None:
            with contextlib.suppress(Exception):
                self._cursor.close()
            self._cursor = None

    @with_lock
    @with_cursor
    def _setup_db(self):
        self._cursor.execute(
            """
                CREATE TABLE IF NOT EXISTS http_sessions (
                    sid varchar PRIMARY KEY,
                    write_date timestamp without time zone NOT NULL,
                    payload text NOT NULL
                )
            """
        )
        self._cursor.execute(
            """
                ALTER TABLE http_sessions
                ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 0;
            """
        )

    @with_lock
    @with_cursor
    def save(self, session: http_session.Session):
        payload = json.dumps(dict(session))
        self._cursor.execute(
            """
                INSERT INTO http_sessions(sid, write_date, payload, version)
                    VALUES (%(sid)s, now() at time zone 'UTC', %(payload)s, 0)
                ON CONFLICT (sid)
                DO UPDATE SET payload = %(payload)s,
                              write_date = now() at time zone 'UTC',
                              version = version + 1
            """,
            {"sid": session.sid, "payload": payload},
        )

    @with_lock
    @with_cursor
    def delete(self, session: http_session.Session):
        self._cursor.execute("DELETE FROM http_sessions WHERE sid=%s", (session.sid,))

    @with_lock
    @with_cursor
    def get(self, sid: str, *, keep_sid: bool = False) -> http_session.Session:
        if not self.is_valid_session_id(sid):
            return self.new()
        self._cursor.execute(
            "SELECT payload, version FROM http_sessions WHERE sid=%s", (sid,)
        )
        row = self._cursor.fetchone()
        if row is None:
            if keep_sid:
                _logger.debug("Session id not found in db. Use empty session.")
                return self.session_cls({}, sid, new=False)
            return self.new()
        try:
            data = json.loads(row[0])
        except ValueError:
            # The session exists in the database (the sid must be retained)
            _logger.debug(
                "Could not load session data. Use empty session.", exc_info=True
            )
            data = {}
        session = self.session_cls(data, sid, new=False)
        session.version = (row[1] or 0, 0)  # tuple for type compat with base class
        return session

    @with_lock
    @with_cursor
    def vacuum(self, max_lifetime=http_session.SESSION_LIFETIME):
        self._cursor.execute(
            "DELETE FROM http_sessions "
            "WHERE now() at time zone 'UTC' - write_date > %s",
            (f"{max_lifetime} seconds",),
        )

    @with_lock
    @with_cursor
    def get_missing_session_identifiers(self, identifiers: Iterable[str]) -> set[str]:
        """
        :param identifiers: session identifiers whose file existence must be checked
                            identifiers are a part session sid (first 42 chars)
        :type identifiers: iterable
        :return: the identifiers which are not present on the filesystem
        :rtype: set

        Note 1:
        Working with identifiers 42 characters long means that
        we don't have to work with the entire sid session,
        while maintaining sufficient entropy to avoid collisions.
        See details in ``generate_key``.

        Note 2:
        Scans the session store for inactive (GC'd) sessions.
        Performance is acceptable for an infrequent background job.
        """
        missing_identifiers = set()
        for identifier in identifiers:
            self._cursor.execute(
                "SELECT sid FROM http_sessions WHERE sid LIKE %s||'%%' LIMIT 1",
                (identifier,),
            )
            if self._cursor.rowcount == 0:
                missing_identifiers.add(identifier)
        return missing_identifiers

    @with_lock
    @with_cursor
    def delete_from_identifiers(self, identifiers: Iterable[str]) -> None:
        for identifier in identifiers:
            if not http_session._session_identifier_re.match(identifier):
                raise ValueError(
                    "Identifier format incorrect, "
                    "did you pass in a string instead of a list?"
                )
            self._cursor.execute(
                "DELETE FROM http_sessions WHERE sid LIKE %s||'%%'", (identifier,)
            )

    def _get_version(self, sid: str) -> tuple[int, int] | None:
        self._cursor.execute("SELECT version FROM http_sessions WHERE sid=%s", (sid,))
        row = self._cursor.fetchone()
        if row is None:
            return None
        return (row[0], 0)

    @with_lock
    @with_cursor
    def refresh(
        self, sessions: Iterable[http_session.Session]
    ) -> dict[str, http_session.Session]:
        """
        Get the latest version of each session, keyed by the given sid.

        A rotated session is replaced by its latest successor (``next_sid``).
        Sessions that are deleted or expired (``deletion_time``) are left out.
        Old rotated sessions are garbage collected (``delete_old_sessions``).

        A session is only loaded again when its file changed since it was
        loaded, else the given session itself is returned.
        """
        now = time.time()
        refreshed_by_sid = {}
        for session in sessions:
            sid = session.sid
            if sid in refreshed_by_sid:
                continue
            version = self._get_version(sid)
            if version is None:
                continue  # session no longer exists
            if session.version != version:
                session = self.get(sid)  # load new version
            while next_sid := session.get("next_sid"):
                session = self.get(next_sid)
            if session.is_new:
                continue  # session has just been deleted from disk
            self.delete_old_sessions(session)
            if session.get("deletion_time", float("inf")) > now:
                refreshed_by_sid[sid] = session
        return refreshed_by_sid


_original_session_store = http_session._session_store


def _session_store():
    session_db_uri = os.environ.get("SESSION_DB_URI")
    if session_db_uri:
        _logger.debug("HTTP sessions stored in: db")
        return PGSessionStore(session_db_uri, session_cls=http_session.Session)
    return _original_session_store()


# Monkey patch of standard methods
_logger.debug("Monkey patching session store")
http_session._session_store = _session_store
http_session.session_store.cache_clear()
