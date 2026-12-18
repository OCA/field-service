# Copyright (C) 2026 Innovyou
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.osv import expression


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _get_invoiceable_fsm_order_domain(self):
        """
        The default domain looks for the orders of the line or of its sale
        order. It would not find the order, which is linked to the sale order
        line that sold the recurring order, and to no sale order: look for it
        with the default domain of that line, which must belong to the same
        sale order, so that the usual guards apply (the order is not invoiced
        yet and is in an invoiceable stage).
        """
        order = self.fsm_order_id
        if order and not order.sale_id and order.sale_line_id.order_id == self.order_id:
            return expression.AND(
                [
                    [("id", "=", order.id)],
                    super(
                        SaleOrderLine, order.sale_line_id
                    )._get_invoiceable_fsm_order_domain(),
                ]
            )
        return super()._get_invoiceable_fsm_order_domain()
