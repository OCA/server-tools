# Copyright 2026 APSL-Nagarro - Antoni Marroig
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import datetime
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.sql import create_index

from .res_partner import INVITATION_LIFETIME_DAYS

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
        self.env.cr.execute("DROP VIEW IF EXISTS access_token_entry")
        self.env.cr.execute("DROP VIEW IF EXISTS signup_token_link")
        self.env.cr.execute(
            """CREATE VIEW signup_token_link AS (
                SELECT (('x' || substr(md5(signup_token), 1, 13))::bit(52)::bigint) + 1
                    AS id, id AS partner_id,
                    signup_expiration AS expiration,
                    CASE WHEN signup_expiration IS NULL OR signup_expiration >=
                        (now() AT TIME ZONE 'UTC') THEN 'active' ELSE 'expired' END
                        AS state
                FROM res_partner
                WHERE signup_token IS NOT NULL AND signup_token != ''
            )"""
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
        self.check_access_rights("write")
        self.check_access_rule("write")
        tokens = self.sudo().filtered(lambda t: t.state == "active")
        for res_model, model_tokens in self._group_records(tokens, "res_model").items():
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
        self.flush(["res_model", "res_id", "state"])
        for model in self._get_portal_models():
            query = """UPDATE rotating_token AS token
                SET state = 'revoked', closing_date = (now() at time zone 'UTC')
                WHERE token.res_model = %s AND token.state = 'active'
                AND NOT EXISTS (SELECT 1 FROM "%s" AS record
                                WHERE record.id = token.res_id)""" % (
                "%s",
                model._table,
            )
            self.env.cr.execute(query, [model._name])
        self.invalidate_cache()

    @api.model
    def _adopt_untracked_tokens(self, limit=None):
        """Create a rotating token for the shared records that have none.

        Return the number of tokens created.
        """
        total = 0
        for model in self._get_portal_models():
            model.flush(["access_token"])
            self.flush(["res_model", "res_id", "state"])
            query = (
                """SELECT record.id FROM "%s" AS record
                WHERE record.access_token IS NOT NULL AND record.access_token != ''
                AND NOT EXISTS (SELECT 1 FROM rotating_token AS token
                    WHERE token.res_model = %%s AND token.res_id = record.id
                    AND token.state = 'active') ORDER BY record.id"""
                % model._table
            )
            params = [model._name]
            if limit:
                query += " LIMIT %s"
                params.append(limit)
            self.env.cr.execute(query, params)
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
        """Invalidate every stored invitation and reset link."""
        # Odoo stores invitation/reset tokens in res_partner.signup_token.
        # Clear them directly so previously sent links cannot be reused.
        self.env.cr.execute(
            "SELECT id FROM res_partner WHERE signup_token IS NOT NULL "
            "AND signup_token != ''"
        )
        partner_ids = [row[0] for row in self.env.cr.fetchall()]
        self.env["res.partner"].sudo().browse(partner_ids).signup_cancel()

    @api.model
    def _apply_lifetime(self, companies):
        """Shorten the active tokens to the lifetime which now applies to them.

        Tokens expiring sooner than that are left untouched.
        """
        self._adopt_untracked_tokens()
        active = self.sudo().search([("state", "=", "active")])
        for res_model, tokens in self._group_records(active, "res_model").items():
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

        # Signup invitations have a fixed six-day maximum. A positive company
        # lifetime can shorten that further; zero leaves the six-day cap in place.
        Partner = self.env["res.partner"].sudo().with_context(active_test=False)
        self.env.cr.execute(
            "SELECT id FROM res_partner WHERE signup_token IS NOT NULL "
            "AND signup_token != ''"
        )
        pending = Partner.browse([row[0] for row in self.env.cr.fetchall()])
        for company, partners in self._group_records_by_company(pending).items():
            if company not in companies:
                continue
            lifetime = self._get_lifetime("res.partner", company)
            lifetime = min(
                lifetime if lifetime > 0.0 else INVITATION_LIFETIME_DAYS,
                INVITATION_LIFETIME_DAYS,
            )
            expiration = self._get_expiration_in(lifetime)
            partners.filtered(
                lambda p, limit=expiration: not p.signup_expiration
                or p.signup_expiration > limit
            ).signup_expiration = expiration

    @api.model
    def _group_records_by_company(self, records):
        result = {}
        for record in records:
            company = self._get_company_for(record)
            result.setdefault(company, records.browse())
            result[company] |= record
        return result

    def _group_by_company(self):
        """Group tokens of one model by the company of their records.

        Tokens of records which no longer exist are left out.
        """
        if not self:
            return {}
        Model = self.env[self[0].res_model].sudo().with_context(active_test=False)
        records = Model.browse(self.mapped("res_id")).exists()
        companies = {record.id: self._get_company_for(record) for record in records}
        result = {}
        for token in self.filtered(lambda t: t.res_id in companies):
            company = companies[token.res_id]
            result.setdefault(company, self.browse())
            result[company] |= token
        return result

    @api.model
    def _group_records(self, records, field_name):
        result = {}
        for record in records:
            key = record[field_name]
            result.setdefault(key, self.browse())
            result[key] |= record
        return result

    @api.model
    def _clear_access_tokens(self, model, ids=None):
        """Remove the access token of the shared records of a portal model.

        Plain SQL is used so it stays fast on databases with many shared records.
        The token is emptied rather than set to NULL because Odoo compares it
        with ``consteq``, which fails on ``False``.
        Return the number of records updated.
        """
        model.flush(["access_token"])
        query = (
            'UPDATE "%s" SET access_token = %%s '
            "WHERE access_token IS NOT NULL AND access_token != %%s" % model._table
        )
        params = ["", ""]
        if ids is not None:
            if not ids:
                return 0
            query += " AND id IN %s"
            params.append(tuple(ids))
        self.env.cr.execute(query, params)
        model.invalidate_cache(["access_token"])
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
        for res_model, tokens in self._group_records(expired, "res_model").items():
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
            cron = self.env.ref("portal_access_token_expiration.cron_rotate_tokens")
            if hasattr(cron, "_trigger"):
                cron._trigger()
            else:
                # Odoo 14 has no explicit cron trigger model.
                cron.write({"nextcall": fields.Datetime.now()})
