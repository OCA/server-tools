# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime
import logging
import uuid

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL
from odoo.tools.sql import create_index

from .res_partner import SIGNUP_KEY_PARAM

_logger = logging.getLogger(__name__)

# Days the closed tokens are kept, zero to keep them forever
HISTORY_DAYS_PARAM = "portal_access_token_expiration.history_days"
DEFAULT_HISTORY_DAYS = 90


class RotatingToken(models.Model):
    _name = "rotating.token"
    _description = "Rotating Token"
    _order = "create_date desc, id desc"
    _rec_name = "res_model"

    expiration = fields.Datetime(
        string="Expiration Date",
        index=True,
        help="Date and time from which this token is no longer valid. Leave it empty "
        "for a token that never expires.",
    )
    res_model = fields.Char(string="Model Name", required=True, readonly=True)
    res_id = fields.Integer(string="Record ID", required=True, readonly=True)
    state = fields.Selection(
        [("active", "Active"), ("expired", "Expired"), ("revoked", "Revoked")],
        default="active",
        required=True,
        readonly=True,
        index=True,
    )
    revoke_uid = fields.Many2one("res.users", string="Revoked by", readonly=True)
    closing_date = fields.Datetime(
        string="Closed on", readonly=True, help="When the link stopped working."
    )

    def init(self):
        res = super().init()
        create_index(
            self.env.cr,
            "rotating_token_model_record_index",
            self._table,
            ["res_model", "res_id"],
        )
        return res

    def write(self, vals):
        if {"res_model", "res_id"} & vals.keys():
            raise UserError(_("The model and record of a token cannot be changed."))
        # Readonly fields are only so in the views: protect the history here too
        if not self.env.su and (
            set(vals) - {"expiration"} or any(t.state != "active" for t in self)
        ):
            raise UserError(
                _("Only the expiration date of an active token can be changed.")
            )
        return super().write(vals)

    def copy(self, default=None):  # pylint: disable=method-required-super
        raise UserError(_("Rotating tokens cannot be duplicated."))

    def _close(self, state, by_user=False):
        """Keep the active tokens of the set as history."""
        tokens = self.filtered(lambda t: t.state == "active")
        tokens.sudo().write(
            {
                "state": state,
                "revoke_uid": self.env.uid if by_user else False,
                "closing_date": fields.Datetime.now(),
            }
        )

    def action_revoke(self):
        """Break the links of the selected tokens."""
        self.check_access("write")
        tokens = self.sudo().filtered(lambda t: t.state == "active")
        for res_model, model_tokens in tokens.grouped("res_model").items():
            if res_model in self.env:
                Model = self.env[res_model].sudo().with_context(active_test=False)
                if isinstance(Model, self.env.registry["portal.mixin"]):
                    self._clear_access_tokens(Model, model_tokens.mapped("res_id"))
        # sudo() keeps the user, who is recorded as the author
        tokens._close("revoked", by_user=True)
        return True

    def is_expired(self):
        self.ensure_one()
        return bool(self.expiration) and self.expiration < fields.Datetime.now()

    @api.model
    def _get_company_for(self, record):
        """Return the company whose lifetime applies to ``record``.

        Records without company follow the main one, so that the result does not
        depend on who triggers the renewal.
        """
        company = record.company_id if "company_id" in record._fields else False
        if company:
            return company
        # Unlike env.ref(), this is cached and does not query once per record
        main_id = self.env["ir.model.data"]._xmlid_to_res_id("base.main_company")
        return self.env["res.company"].browse(main_id)

    @api.model
    def _get_lifetime(self, model_name, company):
        """Return the lifetime in days of the tokens of a model, zero for no limit.

        The rule of the model, if any, applies to every company.
        """
        rule = self.env["rotating.token.rule"].sudo()._get_rule(model_name)
        return rule.lifetime if rule else company.rotating_token_life

    @api.model
    def _get_expiration_in(self, lifetime):
        """Return the date ``lifetime`` days from now, False if there is no limit."""
        if lifetime <= 0.0:
            return False
        return fields.Datetime.now() + datetime.timedelta(days=lifetime)

    @api.model
    def _get_expiration_for(self, record):
        """Return the expiration of a token of ``record``, False if it never expires."""
        company = self._get_company_for(record)
        return self._get_expiration_in(self._get_lifetime(record._name, company))

    @api.model
    def _get_portal_models(self):
        """Return the stored models whose records are shared with a portal token."""
        portal_mixin = self.env.registry["portal.mixin"]
        return [
            model
            for model in (self.env[name] for name in self.env.registry)
            if isinstance(model, portal_mixin)
            and not model._abstract
            and model._auto
            and model._fields["access_token"].store
        ]

    @api.model
    def _remove_orphan_tokens(self):
        """Close the tokens of records which no longer exist."""
        self.flush_model(["res_model", "res_id", "state"])
        for model in self._get_portal_models():
            self.env.cr.execute(
                SQL(
                    """
                    UPDATE rotating_token AS token
                       SET state = 'revoked',
                           closing_date = now() at time zone 'UTC'
                     WHERE token.res_model = %(model)s
                       AND token.state = 'active'
                       AND NOT EXISTS (
                            SELECT 1 FROM %(table)s AS record
                             WHERE record.id = token.res_id)
                    """,
                    model=model._name,
                    table=SQL.identifier(model._table),
                )
            )
        self.invalidate_model()

    @api.model
    def _adopt_untracked_tokens(self, limit=None):
        """Create a rotating token for the shared records that have none.

        Return the number of tokens created.
        """
        total = 0
        for model in self._get_portal_models():
            model.flush_model(["access_token"])
            self.flush_model(["res_model", "res_id", "state"])
            self.env.cr.execute(
                SQL(
                    """
                    SELECT record.id FROM %(table)s AS record
                     WHERE record.access_token IS NOT NULL
                       AND record.access_token != ''
                       AND NOT EXISTS (
                            SELECT 1 FROM rotating_token AS token
                             WHERE token.res_model = %(model)s
                               AND token.res_id = record.id
                               AND token.state = 'active')
                     ORDER BY record.id
                     LIMIT %(limit)s
                    """,
                    table=SQL.identifier(model._table),
                    model=model._name,
                    limit=limit,
                )
            )
            ids = [row[0] for row in self.env.cr.fetchall()]
            records = model.sudo().browse(ids)
            self.sudo().create(
                [
                    {
                        "res_model": model._name,
                        "res_id": record.id,
                        "expiration": self._get_expiration_for(record),
                    }
                    for record in records
                ]
            )
            total += len(ids)
        return total

    @api.model
    def _revoke_all_links(self):
        """Remove the access token of every shared record, breaking all sent links.

        Odoo creates a new one the next time the record is shared.
        """
        for model in self._get_portal_models():
            count = self._clear_access_tokens(model)
            self.sudo().search(
                [("res_model", "=", model._name), ("state", "=", "active")]
            )._close("revoked")
            if count:
                _logger.info("Revoked %s shared links of %s", count, model._name)
        self._revoke_signup_links()

    @api.model
    def _revoke_signup_links(self):
        """Invalidate every invitation and password reset link already sent.

        They expire on their own, so there is nothing else to do with them.
        """
        self.env["ir.config_parameter"].sudo().set_param(
            SIGNUP_KEY_PARAM, str(uuid.uuid4())
        )
        # From a shell nobody tells the running servers to drop the cached key,
        # and they would keep accepting the old links. While installing, the
        # registry is not ready and Odoo already signals them.
        if self.env.registry.ready:
            self.env.cr.postcommit.add(self.env.registry.signal_changes)

    @api.model
    def _apply_lifetime(self, companies):
        """Shorten the active tokens to the lifetime which now applies to them.

        Tokens expiring sooner than that are left untouched.
        """
        self._adopt_untracked_tokens()
        active = self.sudo().search([("state", "=", "active")])
        for res_model, tokens in active.grouped("res_model").items():
            if res_model not in self.env:
                continue
            for company, company_tokens in tokens._group_by_company().items():
                if company not in companies:
                    continue
                # Every token of a model and company gets the same date
                expiration = self._get_expiration_in(
                    self._get_lifetime(res_model, company)
                )
                if expiration:
                    company_tokens.filtered(
                        lambda t, limit=expiration: not t.expiration
                        or t.expiration > limit
                    ).expiration = expiration

    def _group_by_company(self):
        """Group tokens of one model by the company of their records.

        Tokens of records which no longer exist are left out.
        """
        if not self:
            return {}
        Model = self.env[self[0].res_model].sudo().with_context(active_test=False)
        records = Model.browse(self.mapped("res_id")).exists()
        companies = {record.id: self._get_company_for(record) for record in records}
        return self.filtered(lambda t: t.res_id in companies).grouped(
            lambda t: companies[t.res_id]
        )

    @api.model
    def _clear_access_tokens(self, model, ids=None):
        """Remove the access token of the shared records of a portal model.

        Plain SQL is used so it stays fast on databases with many shared records.
        The token is emptied rather than set to NULL because Odoo compares it
        with ``consteq``, which fails on ``False``.
        Return the number of records updated.
        """
        model.flush_model(["access_token"])
        where = SQL("access_token IS NOT NULL AND access_token != ''")
        if ids is not None:
            where = SQL("id IN %s", tuple(ids))
        self.env.cr.execute(
            SQL(
                "UPDATE %s SET access_token = '' WHERE %s",
                SQL.identifier(model._table),
                where,
            )
        )
        model.invalidate_model(["access_token"])
        return self.env.cr.rowcount

    @api.model
    def _get_expired_domain(self):
        return [
            ("state", "=", "active"),
            ("expiration", "!=", False),
            ("expiration", "<=", fields.Datetime.now()),
        ]

    @api.model
    def _rotate_expired_tokens(self, limit=None):
        """Revoke the expired tokens.

        Records get a new one the next time they are shared, so the lifetime
        counts from then.
        Return the number of expired tokens processed.
        """
        expired = self.sudo().search(self._get_expired_domain(), limit=limit)
        count = len(expired)
        for res_model, tokens in expired.grouped("res_model").items():
            if res_model in self.env:
                Model = self.env[res_model].sudo().with_context(active_test=False)
                if isinstance(Model, self.env.registry["portal.mixin"]):
                    self._clear_access_tokens(Model, tokens.mapped("res_id"))
            tokens._close("expired")
        return count

    @api.model
    def _purge_history(self, limit=None):
        """Delete the tokens closed long ago."""
        days = int(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param(HISTORY_DAYS_PARAM, DEFAULT_HISTORY_DAYS)
        )
        if days <= 0:
            return
        limit_date = fields.Datetime.now() - datetime.timedelta(days=days)
        self.sudo().search(
            [("state", "!=", "active"), ("closing_date", "<", limit_date)],
            limit=limit,
        ).unlink()

    @api.model
    def _cron_rotate_tokens(self, batch_size=1000):
        self._remove_orphan_tokens()
        self._purge_history(limit=batch_size)
        adopted = self._adopt_untracked_tokens(limit=batch_size)
        rotated = self._rotate_expired_tokens(limit=batch_size)
        if adopted >= batch_size or rotated == batch_size:
            self.env.ref("portal_access_token_expiration.cron_rotate_tokens")._trigger()
