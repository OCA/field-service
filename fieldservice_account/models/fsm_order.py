# Copyright (C) 2018 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo import Command, api, fields, models


class FSMOrder(models.Model):
    _inherit = "fsm.order"

    bill_line_ids = fields.One2many(
        "fsm.order.bill.line",
        "order_id",
        string="Vendor Bill Lines",
    )

    invoice_lines = fields.Many2many(
        "account.move.line",
        "fsm_order_account_move_line_rel",
        "fsm_order_id",
        "account_move_line_id",
        copy=False,
    )

    invoice_ids = fields.Many2many(
        "account.move",
        string="Invoices",
        compute="_compute_get_invoiced",
        readonly=True,
        copy=False,
    )

    invoice_count = fields.Integer(
        compute="_compute_get_invoiced",
        readonly=True,
        copy=False,
    )

    @api.depends("invoice_lines")
    def _compute_get_invoiced(self):
        for order in self:
            invoices = order.invoice_lines.mapped("move_id").filtered(
                lambda r: r.move_type
                in ("out_invoice", "out_refund", "in_invoice", "in_refund")
            )
            order.invoice_ids = invoices
            order.invoice_count = len(invoices)

    def action_view_invoices(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        invoices = self.mapped("invoice_ids")
        if len(invoices) > 1:
            action["domain"] = [("id", "in", invoices.ids)]
        elif invoices:
            action["views"] = [(self.env.ref("account.view_move_form").id, "form")]
            action["res_id"] = invoices.ids[0]
        return action

    def action_complete(self):
        res = super().action_complete()
        for order in self:
            order._fsm_create_customer_invoice()
            order._fsm_create_vendor_bill()
        return res

    def _fsm_invoice_partner(self):
        self.ensure_one()
        location = self.location_id
        return location.owner_id or location.partner_id

    def _fsm_labor_product(self):
        return self.env.ref(
            "fieldservice_account.fsm_labor_product", raise_if_not_found=False
        )

    def _fsm_prepare_customer_invoice_lines(self):
        self.ensure_one()
        commands = []
        if (
            self.person_id.worker_type == "employee"
            and "fsm_order_id" in self.env["account.analytic.line"]._fields
        ):
            labor = self._fsm_labor_product()
            timesheets = self.env["account.analytic.line"].search(
                [("fsm_order_id", "=", self.id), ("unit_amount", ">", 0)]
            )
            for timesheet in timesheets:
                label = timesheet.name or (labor.name if labor else "Labor")
                commands.append(
                    Command.create(
                        {
                            "product_id": labor.id if labor else False,
                            "name": label,
                            "quantity": timesheet.unit_amount,
                            "price_unit": labor.lst_price if labor else 0.0,
                        }
                    )
                )
        if "material_line_ids" in self._fields:
            for line in self.material_line_ids:
                commands.append(
                    Command.create(
                        {
                            "product_id": line.product_id.id,
                            "name": line.product_id.display_name,
                            "quantity": line.product_uom_qty,
                            "price_unit": line.product_id.lst_price,
                        }
                    )
                )
        return commands

    def _fsm_create_move(self, move_type, partner, line_commands):
        self.ensure_one()
        if not partner or not line_commands:
            return self.env["account.move"]
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": partner.id,
                "invoice_date": fields.Date.context_today(self),
                "invoice_origin": self.name,
                "company_id": self.company_id.id,
                "invoice_line_ids": line_commands,
            }
        )
        move.invoice_line_ids.write({"fsm_order_ids": [Command.link(self.id)]})
        return move

    def _fsm_create_customer_invoice(self):
        self.ensure_one()
        if self.invoice_ids.filtered(lambda move: move.move_type == "out_invoice"):
            return
        self._fsm_create_move(
            "out_invoice",
            self._fsm_invoice_partner(),
            self._fsm_prepare_customer_invoice_lines(),
        )

    def _fsm_create_vendor_bill(self):
        self.ensure_one()
        if self.person_id.worker_type != "external" or not self.bill_line_ids:
            return
        if self.invoice_ids.filtered(lambda move: move.move_type == "in_invoice"):
            return
        commands = [
            Command.create(
                {
                    "product_id": line.product_id.id,
                    "name": line.name,
                    "quantity": line.quantity,
                    "price_unit": line.price_unit,
                }
            )
            for line in self.bill_line_ids
        ]
        self._fsm_create_move("in_invoice", self.person_id.partner_id, commands)
