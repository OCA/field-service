# Copyright (C) 2019 Brian McMaster
# Copyright (C) 2019 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import fields, models


class FSMOrder(models.Model):
    _inherit = "fsm.order"

    sale_id = fields.Many2one("sale.order")
    sale_line_id = fields.Many2one("sale.order.line")

    def action_view_sales(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "views": [[False, "form"]],
            "res_id": self.sale_line_id.order_id.id or self.sale_id.id,
            "context": {"create": False},
            "name": self.env._("Sales Orders"),
        }

    def _fsm_create_customer_invoice(self):
        """FSM orders coming from a sale order are invoiced through the sale
        order, so the invoice is linked to it, contains its lines and the sale
        order is not invoiced twice."""
        self.ensure_one()
        sales = self.sale_id | self.sale_line_id.order_id
        if not sales:
            return super()._fsm_create_customer_invoice()
        done_stages = self.env.ref("fieldservice.fsm_stage_completed") | self.env.ref(
            "fieldservice.fsm_stage_cancelled"
        )
        # Wait for all the FSM orders of the sale order to be done to create
        # a single invoice.
        sales = sales.filtered(
            lambda so: so.state == "sale"
            and so.invoice_status == "to invoice"
            and all(fo.stage_id in done_stages for fo in so.fsm_order_ids)
        )
        if sales:
            sales._create_invoices()
