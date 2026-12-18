# Copyright (C) 2018 - TODAY, Open Source Integrators
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountAnalyticLine(models.Model):
    _inherit = "account.analytic.line"

    fsm_order_id = fields.Many2one("fsm.order", string="FSM Order")
    product_id = fields.Many2one("product.product", string="Time Type")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("fsm_order_id"):
                order = self.env["fsm.order"].browse(vals["fsm_order_id"])
                account = order.location_id.analytic_account_id
                if account:
                    # Each analytic plan has its own column on the line:
                    # store the location account on the column of its plan.
                    vals[account.plan_id._column_name()] = account.id
        return super().create(vals_list)

    @api.constrains("fsm_order_id")
    def _check_fsm_order_analytic_account(self):
        # Checked on the stored line, not on the values: other modules
        # (e.g. timesheets) fill the analytic account during creation.
        # Covers both new lines and existing lines linked to an order later.
        plan_fnames = self._get_plan_fnames()
        for line in self.filtered("fsm_order_id"):
            if any(line[fname] for fname in plan_fnames):
                continue
            raise ValidationError(
                self.env._(
                    "No analytic account set on the order's Location "
                    "%(location_name)s. Please set an analytic account on the "
                    "Location before creating an analytic line for this order.",
                    location_name=line.fsm_order_id.location_id.name,
                )
            )
