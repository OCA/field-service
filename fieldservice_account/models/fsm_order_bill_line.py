# Copyright 2026 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class FSMOrderBillLine(models.Model):
    _name = "fsm.order.bill.line"
    _description = "Field Service Vendor Bill Line"
    _order = "id"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True
    )
    product_id = fields.Many2one("product.product", required=True)
    name = fields.Char(required=True)
    quantity = fields.Float(default=1.0, required=True)
    price_unit = fields.Float(string="Unit Price", digits="Product Price")
    currency_id = fields.Many2one(related="order_id.company_id.currency_id")
    price_subtotal = fields.Monetary(compute="_compute_price_subtotal")

    @api.depends("quantity", "price_unit")
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.quantity * line.price_unit

    @api.onchange("product_id")
    def _onchange_product_id(self):
        if not self.product_id:
            return
        self.name = self.product_id.display_name
        self.price_unit = self.product_id.standard_price
