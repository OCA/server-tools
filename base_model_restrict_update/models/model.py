from odoo import api, models
from odoo.orm.domains import Domain


class BaseModel(models.AbstractModel):
    _inherit = "base"

    @api.model
    def _access_domain(self, operation: str):
        domain = super()._access_domain(operation)

        if operation != "read" and not self.env.su and self.env.user.is_readonly_user:
            return Domain.FALSE

        return domain
