# Copyright 2026 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class FSMOrderLine(models.Model):
    _name = "fsm.order.line"
    _description = "Field Service Order Material"
    _order = "id"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True
    )
    product_id = fields.Many2one("product.product", required=True)
    product_uom_qty = fields.Float(string="Quantity", default=1.0, required=True)
    product_uom_id = fields.Many2one(
        "uom.uom", related="product_id.uom_id", string="Unit of Measure"
    )
    move_id = fields.Many2one("stock.move", string="Stock Move", copy=False)

    def _picking_vals(self, order):
        warehouse = order.warehouse_id
        picking_type = warehouse.out_type_id
        source = picking_type.default_location_src_id or warehouse.lot_stock_id
        destination = order.location_id.inventory_location_id or self.env.ref(
            "stock.stock_location_customers"
        )
        partner = order.location_id.owner_id or order.location_id.partner_id
        return {
            "partner_id": partner.id,
            "picking_type_id": picking_type.id,
            "location_id": source.id,
            "location_dest_id": destination.id,
            "fsm_order_id": order.id,
            "origin": order.name,
            "company_id": order.company_id.id,
        }

    def _ensure_picking(self, order):
        picking = order.picking_ids.filtered(
            lambda pick: pick.picking_type_id.code == "outgoing"
            and pick.state not in ("done", "cancel")
        )[:1]
        if picking:
            return picking
        return self.env["stock.picking"].create(self._picking_vals(order))

    def _sync_move(self):
        for line in self:
            if not line.product_id or not line.order_id.warehouse_id:
                continue
            picking = line._ensure_picking(line.order_id)
            vals = {
                "product_id": line.product_id.id,
                "product_uom_qty": line.product_uom_qty,
                "product_uom": line.product_id.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": picking.location_dest_id.id,
                "picking_id": picking.id,
                "fsm_order_id": line.order_id.id,
                "company_id": line.order_id.company_id.id,
            }
            if line.move_id and line.move_id.state not in ("done", "cancel"):
                line.move_id.write(vals)
            elif not line.move_id:
                line.move_id = self.env["stock.move"].create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._sync_move()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_id", "product_uom_qty"} & set(vals):
            self._sync_move()
        return res

    def unlink(self):
        moves = self.move_id.filtered(lambda move: move.state == "draft")
        res = super().unlink()
        moves.unlink()
        return res
