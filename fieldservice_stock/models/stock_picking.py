# Copyright (C) 2018 Brian McMaster
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    fsm_order_id = fields.Many2one(
        "fsm.order", string="Field Service Order", store=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        pickings = super().create(vals_list)
        pickings._link_fsm_order_moves()
        return pickings

    def write(self, vals):
        res = super().write(vals)
        if "fsm_order_id" in vals or "move_ids" in vals:
            self._link_fsm_order_moves()
        return res

    def _link_fsm_order_moves(self):
        """Propagate the order to the moves that do not reference it yet.

        This replaces a computed field on the order that wrote on stock moves
        while being computed, which broke reads in some flows.
        """
        for picking in self.filtered("fsm_order_id"):
            picking.move_ids.filtered(lambda m: not m.fsm_order_id).write(
                {"fsm_order_id": picking.fsm_order_id.id}
            )
