# Copyright 2011 Raphaël Valyi, Renato Lima, Guewen Baconnier, Sodexis
# Copyright 2017 Akretion (http://www.akretion.com)
# Mourad EL HADJ MIMOUNE <mourad.elhadj.mimoune@akretion.com>
# Copyright 2020 Hibou Corp.
# Copyright 2023 ACSONE SA/NV (http://acsone.eu)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import json
import logging
from collections import defaultdict

from odoo import Command, api, models
from odoo.api import Environment
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL, config
from odoo.tools.safe_eval import safe_eval

from ..exceptions import BaseExceptionError

_logger = logging.getLogger(__name__)


class BaseExceptionMethod(models.AbstractModel):
    _name = "base.exception.method"
    _description = "Exception Rule Methods"

    def _get_main_records(self):
        """
        Used in case we check exceptions on a record but write these
        exceptions on a parent record. Typical example is with
        sale.order.line. We check exceptions on some sale order lines but
        write these exceptions on the sale order, so they are visible.
        """
        return self

    def _rule_domain(self):
        """Filter exception.rules.
        By default, only the rules with the correct model
        will be used.
        """
        return [("model", "=", self._name), ("active", "=", True)]

    def _get_exceptions(self):
        """
        Returns a tuple with:
        - All exceptions
        - Rules to remove with recordset
        - Rules to add with recordset
        """
        rules_info = (
            self.env["exception.rule"]
            .sudo()
            ._get_rules_info_for_domain(self._rule_domain())
        )
        all_exception_ids = []
        main_records = self._get_main_records()
        rules_to_remove = defaultdict(main_records.browse)
        rules_to_add = defaultdict(main_records.browse)
        for rule_info in rules_info:
            records_with_rule_in_exceptions = main_records.filtered(
                lambda r, rule_id=rule_info.id: rule_id in r.exception_ids.ids
            )
            records_with_exception = self._detect_exceptions(rule_info)
            to_remove = records_with_rule_in_exceptions - records_with_exception
            to_add = records_with_exception - records_with_rule_in_exceptions
            if to_remove:
                rules_to_remove[rule_info.id] |= to_remove
            if to_add:
                rules_to_add[rule_info.id] |= to_add
            if records_with_exception:
                all_exception_ids.append(rule_info.id)
        return all_exception_ids, rules_to_remove, rules_to_add

    def detect_exceptions(self):
        """List all exception_ids applied on self
        Exception ids are also written on records
        """
        all_exception_ids, rules_to_remove, rules_to_add = self._get_exceptions()
        # Cumulate all the records to attach to the rule
        # before linking. We don't want to call "rule.write()"
        # which would:
        # * write on write_date so lock the exception.rule
        # * trigger the recomputation of "main_exception_id" on
        #   all the sale orders related to the rule, locking them all
        #   and preventing concurrent writes
        # Reversing the write by writing on SaleOrder instead of
        # ExceptionRule fixes the 2 kinds of unexpected locks.
        # It should not result in more queries than writing on ExceptionRule:
        # the "to remove" part generates one DELETE per rule on the relation
        # table
        # and the "to add" part generates one INSERT (with unnest) per rule.
        raise_exception = False
        # The registry is not ready yet when modules are being installed or
        # updated: the ongoing transaction holds exclusive locks on the tables
        # it has just modified (ALTER TABLE ...), so any query made through a
        # second connection would wait forever on those locks (and the locks
        # cannot be released, as the current thread is the one waiting).
        # Use the current cursor in that case, as already done when running
        # tests.
        test_mode = (
            config["test_enable"] or not self.env.registry.ready
        ) and not self.env.context.get("test_base_exception")
        # Resolve the main records (e.g. the sale order behind a sale order
        # line) using the current cursor, which sees records created earlier
        # in this same transaction even before they are committed.
        main_records = self._get_main_records()
        must_rollback = self._must_rollback_on_exception()
        test_mode = test_mode or not must_rollback
        # Write exceptions in a new transaction to be committed so that we can
        #  rollback the ongoing one while keeping the exceptions stored
        with self.env.registry.cursor() as new_cr:
            records_to_write = main_records.browse().union(
                *rules_to_remove.values(), *rules_to_add.values()
            )
            writes = [
                (records, {"exception_ids": [Command.unlink(rule_id)]})
                for rule_id, records in rules_to_remove.items()
            ] + [
                (records, {"exception_ids": [Command.link(rule_id)]})
                for rule_id, records in rules_to_add.items()
            ]
            if not test_mode and not self._new_cursor_can_lock(
                new_cr, records_to_write
            ):
                test_mode = True
                self._write_after_rollback(writes)
            new_env = (
                Environment(new_cr, self.env.uid, self.env.context)
                if not test_mode
                else self.env
            )
            for records, vals in writes:
                records.with_env(new_env).write(vals)
            # In case we have new exception, or exceptions that were not ignored yet, or
            #  blocking exceptions, we need to raise an exception to rollback the
            #  ongoing transaction.
            # Re-derive main_records through new_env rather than re-running
            # self.with_env(new_env)._get_main_records(): when self are
            # records just created earlier in the ongoing (not yet committed)
            # transaction (e.g. a line added while editing a confirmed sale
            # order), new_cr is a genuinely separate DB connection that
            # cannot see them yet, and _get_main_records() traversal
            # (e.g. sale.order.line -> order_id) would raise MissingError.
            # main_records itself was already resolved above through the
            # current cursor, so only rebinding it to new_env is needed here.
            main_records_new_env = main_records.with_env(new_env)
            if not test_mode:
                main_records._sync_new_env_values(main_records_new_env)
            if main_records_new_env._must_raise_exception_after_detection(rules_to_add):
                raise_exception = True
        if raise_exception and must_rollback:
            raise BaseExceptionError(
                json.dumps(self._detect_exception_get_exc_class_values())
            )
        return all_exception_ids

    @api.model
    def _new_cursor_can_lock(self, new_cr, records):
        """Return whether ``new_cr`` can lock the rows of ``records`` now.

        The second cursor would wait forever on the rows the ongoing
        transaction already wrote, and cannot see the ones it created: the
        exceptions must then be written in the ongoing transaction. This
        cannot tell those locks from the ones of a concurrent transaction (a
        cron, another user), so rows locked by it are handled the same way
        instead of waiting for it.
        """
        if not records:
            return True
        # Pending writes only lock the rows once they reach the database.
        records.flush_recordset()
        new_cr.execute(
            SQL(
                "SELECT 1 FROM %s WHERE id IN %s FOR NO KEY UPDATE SKIP LOCKED",
                SQL.identifier(records._table),
                tuple(records.ids),
            )
        )
        return new_cr.rowcount == len(records)

    @api.model
    def _write_after_rollback(self, writes):
        """Write again each ``(records, vals)`` of ``writes`` in a new
        transaction if the ongoing one is rolled back, as it is when the
        exception is raised to the user, so the exception popup still finds
        them once the locks of the ongoing transaction are released.
        """
        registry = self.env.registry
        # The callback runs while the request closes its cursor, when it has
        # already dropped its environment: the tracking of mail.thread reads
        # `request.env` and would fail on it. This write logs nothing anyway.
        uid = self.env.uid
        context = dict(self.env.context, tracking_disable=True, mail_notrack=True)
        writes = [(records._name, records.ids, vals) for records, vals in writes]

        @self.env.cr.postrollback.add
        def write_after_rollback():
            # An error here would break closing the rolled back cursor.
            try:
                with registry.cursor() as cr:
                    env = Environment(cr, uid, context)
                    for model, ids, vals in writes:
                        # Records created by the rolled back transaction are gone.
                        env[model].browse(ids).exists().write(vals)
            except Exception:
                _logger.warning(
                    "Exceptions could not be written after a rollback",
                    exc_info=True,
                )

    def _must_rollback_on_exception(self):
        """Establish if transaction must be rolled back in case of exception.

        You can control this by setting a ctx key
        `base_exception_no_rollback={model: ids}`.
        See example in `sale_exception`.
        """
        main_records = self._get_main_records()
        allowed = self.env.context.get("base_exception_no_rollback") or {}
        return not main_records or not set(main_records.ids) <= set(
            allowed.get(main_records._name, ())
        )

    def _detect_exception_get_exc_class_values(self):
        return {
            "src_model": self._name,
            "target_model": self._name,
        }

    def _sync_new_env_values(self, records_new_env):
        """Copy to ``records_new_env``, ``self`` read through the second
        cursor, the values written by the ongoing transaction that
        ``_must_raise_exception_after_detection()`` reads, as the second cursor
        cannot see them, like the ``ignore_exception`` set by the exception
        wizard. Extend it when an override reads other fields.
        """
        field = self._fields["ignore_exception"]
        for record, current in zip(records_new_env, self, strict=True):
            field._update_cache(record, current.ignore_exception)

    def _must_raise_exception_after_detection(self, rules_to_add=None):
        """Whether the detected exceptions must stop the ongoing action.

        `rules_to_add` are the exceptions detected right now, which a module
        can take into account to stop only on some of them.
        """
        if rules_to_add:
            return True
        main_records = self._get_main_records()
        all_ignore_exception = all(
            main_records.filtered("exception_ids").mapped("ignore_exception")
        )
        any_blocking_exception = any(
            rule.is_blocking for rule in main_records.exception_ids
        )
        return not all_ignore_exception or any_blocking_exception

    @api.model
    def _exception_rule_eval_context(self, rec):
        return {
            "self": rec,
            "object": rec,
            "obj": rec,
        }

    @api.model
    def _rule_eval(self, rule_info, rec):
        expr = rule_info.code
        space = self._exception_rule_eval_context(rec)
        try:
            safe_eval(expr, space, mode="exec")
        except Exception as e:
            _logger.exception(e)
            raise UserError(
                self.env._(
                    "Error when evaluating the exception.rule"
                    " rule:\n %(rule_name)s \n(%(error)s)",
                    rule_name=rule_info.name,
                    error=e,
                )
            ) from e
        return space.get("failed", False)

    def _detect_exceptions(self, rule_info):
        if rule_info.exception_type == "by_py_code":
            return self._detect_exceptions_by_py_code(rule_info)
        elif rule_info.exception_type == "by_domain":
            return self._detect_exceptions_by_domain(rule_info)
        elif rule_info.exception_type == "by_method":
            return self._detect_exceptions_by_method(rule_info)

    def _get_base_domain(self):
        return [("ignore_exception", "=", False)]

    def _detect_exceptions_by_py_code(self, rule_info):
        """
        Find exceptions found on self.
        """
        domain = self._get_base_domain()
        records = self.filtered_domain(domain)
        records_with_exception = self.env[self._name]
        for record in records:
            if self._rule_eval(rule_info, record):
                records_with_exception |= record
        return records_with_exception

    def _detect_exceptions_by_domain(self, rule_info):
        """
        Find exceptions found on self.
        """
        base_domain = self._get_base_domain()
        rule_domain = rule_info.domain
        domain = Domain.AND([base_domain, rule_domain])
        return self.filtered_domain(domain)

    def _detect_exceptions_by_method(self, rule_info):
        """
        Find exceptions found on self.
        """
        base_domain = self._get_base_domain()
        records = self.filtered_domain(base_domain)
        return getattr(records, rule_info.method)()
