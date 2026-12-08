Inherit the mixin in the model whose fields you want to restrict, and
override at least the methods below:

``` python
from odoo import api, models
from odoo.fields import Domain


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "restrict.field.access.mixin"]

    def _restrict_field_access_get_field_whitelist(self, action="read"):
        # fields readable and writable by everyone
        whitelist = super()._restrict_field_access_get_field_whitelist(
            action=action
        ) + ["name", "parent_id", "is_company"]
        if action == "read":
            whitelist += ["team_id", "user_id"]
        return whitelist

    def _restrict_field_access_is_field_accessible(self, field_name, action="read"):
        # other fields: only for the salesperson or the sales team members
        result = super()._restrict_field_access_is_field_accessible(
            field_name, action=action
        )
        if result or not self:
            return result
        return all(
            partner.user_id == self.env.user
            or self.env.user in partner.team_id.member_ids
            for partner in self
        )

    @api.depends("team_id", "user_id")
    def _compute_restrict_field_access(self):
        # depends on the fields your decision is based on
        return super()._compute_restrict_field_access()

    @api.model
    def _restrict_field_access_inject_restrict_field_access_domain(self, domain):
        # searching on restricted fields only returns accessible records
        return Domain.AND(
            [
                domain,
                [
                    "|",
                    ("user_id", "=", self.env.uid),
                    ("team_id.member_ids", "in", self.env.uid),
                ],
            ]
        )
```

With this code, a user who is neither the salesperson nor a member of the
sales team of a partner can only read its name, parent, company flag, sales
team and salesperson.

The docstrings of the mixin are part of the documentation; the tests give
another example.
