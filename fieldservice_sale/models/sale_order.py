# Copyright (C) 2019 Brian McMaster
# Copyright (C) 2019 Open Source Integrators
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    fsm_location_id = fields.Many2one(
        "fsm.location",
        string="Service Location",
        help="SO Lines generating a FSM order will be for this location",
        compute="_compute_fsm_location_id",
        precompute=True,
        store=True,
        readonly=False,
    )
    fsm_order_ids = fields.Many2many(
        "fsm.order",
        compute="_compute_fsm_order_ids",
        string="Field Service orders associated to this sale",
    )
    fsm_order_count = fields.Integer(
        string="FSM Orders", compute="_compute_fsm_order_ids"
    )

    @api.depends("order_line")
    def _compute_fsm_order_ids(self):
        for sale in self:
            fsm = self.env["fsm.order"].search(
                [
                    "|",
                    ("sale_id", "in", sale.ids),
                    ("sale_line_id", "in", sale.order_line.ids),
                ]
            )
            sale.fsm_order_ids = fsm
            sale.fsm_order_count = len(sale.fsm_order_ids)

    @api.depends("partner_id", "partner_shipping_id")
    def _compute_fsm_location_id(self):
        """
        Autofill the Sale Order's FS location with the partner_id,
        the partner_shipping_id or the partner_id.commercial_partner_id if
        they are FS locations. As a last resort, fall back to the customer's
        primary service location (res.partner.service_location_id).
        """
        for so in self:
            if so.partner_id.fsm_location:
                domain = [("partner_id", "=", so.partner_id.id)]
            else:
                domain = [
                    "|",
                    "|",
                    ("partner_id", "=", so.partner_id.id),
                    ("partner_id", "=", so.partner_shipping_id.id),
                    ("partner_id", "=", so.partner_id.commercial_partner_id.id),
                ]
            location = self.env["fsm.location"].search(domain, limit=1)
            so.fsm_location_id = location or so.partner_id.service_location_id

    def _prepare_line_fsm_values(self, line):
        """
        Prepare the values to create a new FSM Order from a sale order line.
        """
        self.ensure_one()
        templates = line.product_id.fsm_order_template_id
        vals = self._prepare_fsm_values(
            so_id=self.id, sol_id=line.id, templates=templates
        )
        return vals

    def _prepare_fsm_values(self, **kwargs):
        """
        Prepare the values to create a new FSM Order from a sale order.
        """
        self.ensure_one()
        templates = kwargs.get("templates", self.env["fsm.template"])
        template_id = templates.id if len(templates) == 1 else False
        note = ""
        hours = 0.0
        categories = self.env["fsm.category"]
        for template in templates:
            note += template.instructions or ""
            hours += template.duration
            categories |= template.category_ids
        order_types = templates.mapped("type_id")
        vals = {
            "location_id": self.fsm_location_id.id,
            "location_directions": self.fsm_location_id.direction,
            "request_early": self.expected_date,
            "scheduled_date_start": self.commitment_date or self.expected_date,
            "todo": note,
            "category_ids": [(6, 0, categories.ids)],
            "scheduled_duration": hours,
            "sale_id": kwargs.get("so_id", False),
            "sale_line_id": kwargs.get("sol_id", False),
            "template_id": template_id,
            "type": order_types.id if len(order_types) == 1 else False,
            "company_id": self.company_id.id,
        }
        # As when the template is chosen on the order form, its team prevails
        # over the one of the location
        if template_id and templates.team_id:
            vals["team_id"] = templates.team_id.id
        return vals

    def _field_service_generate_sale_fsm_orders(self, new_fsm_sol):
        """
        Generate the FSM Order for this sale order if it doesn't exist.
        """
        self.ensure_one()
        new_fsm_orders = self.env["fsm.order"]

        if new_fsm_sol:
            fsm_by_sale = self.env["fsm.order"].search(
                [
                    ("sale_id", "=", self.id),
                    ("sale_line_id", "=", False),
                    ("is_closed", "=", False),
                ]
            )
            if not fsm_by_sale:
                templates = new_fsm_sol.product_id.fsm_order_template_id
                vals = self._prepare_fsm_values(so_id=self.id, templates=templates)
                fsm_by_sale = self.env["fsm.order"].sudo().create(vals)
                new_fsm_orders |= fsm_by_sale
            new_fsm_sol.fsm_order_id = fsm_by_sale.id

        return new_fsm_orders

    def _field_service_generate_line_fsm_orders(self, new_fsm_sol):
        """
        Generate FSM Orders for the given sale order lines.

        Override this method to filter lines to generate FSM Orders for.
        """
        self.ensure_one()
        new_fsm_orders = self.env["fsm.order"]

        for line in new_fsm_sol:
            vals = self._prepare_line_fsm_values(line)
            fsm_by_line = self.env["fsm.order"].sudo().create(vals)
            line.fsm_order_id = fsm_by_line.id
            new_fsm_orders |= fsm_by_line

        return new_fsm_orders

    def _field_service_generate(self):
        """
        Generate FSM Orders for this sale order.

        Override this method to add new field_service_tracking types.
        """
        self.ensure_one()
        new_fsm_orders = self.env["fsm.order"]

        # Process lines set to FSM Sale
        new_fsm_sale_sol = self.order_line.filtered(
            lambda x: x.product_id.field_service_tracking == "sale"
            and (not x.fsm_order_id or x.fsm_order_id.is_closed)
        )
        new_fsm_orders |= self._field_service_generate_sale_fsm_orders(new_fsm_sale_sol)

        # Create new FSM Order for lines set to FSM Line
        new_fsm_line_sol = self.order_line.filtered(
            lambda x: x.product_id.field_service_tracking == "line"
            and (not x.fsm_order_id or x.fsm_order_id.is_closed)
        )

        new_fsm_orders |= self._field_service_generate_line_fsm_orders(new_fsm_line_sol)

        return new_fsm_orders

    def _field_service_generation(self):
        """
        Create Field Service Orders based on the products' configuration.
        :rtype: list(FSM Orders)
        :return: list of newly created FSM Orders
        """
        created_fsm_orders = self.env["fsm.order"]

        for sale in self:
            new_fsm_orders = self._field_service_generate()

            if len(new_fsm_orders) > 0:
                created_fsm_orders |= new_fsm_orders
                # If FSM Orders were created, post a message to the Sale Order
                sale._post_fsm_message(new_fsm_orders)

        return created_fsm_orders

    def _post_fsm_message(self, fsm_orders):
        """
        Post messages to the Sale Order and the newly created FSM Orders
        """
        self.ensure_one()
        for fsm_order in fsm_orders:
            fsm_order.message_post_with_source(
                "mail.message_origin_link",
                render_values={"self": fsm_order, "origin": self},
                subtype_xmlid="mail.mt_note",
            )
        fsm_links = Markup("<br/>").join(
            fsm_order._get_html_link(title=fsm_order.name) for fsm_order in fsm_orders
        )
        self.message_post(body=_("Field Service Order(s) Created: %s", fsm_links))

    def _action_confirm(self):
        """On SO confirmation, some lines generate field service orders."""
        result = super()._action_confirm()
        if any(
            sol.product_id.field_service_tracking != "no"
            for sol in self.order_line.filtered(
                lambda x: x.display_type not in ("line_section", "line_note")
            )
        ):
            if not self.fsm_location_id:
                raise ValidationError(_("FSM Location must be set"))
            self._field_service_generation()
        return result

    def action_view_fsm_order(self):
        fsm_orders = self.mapped("fsm_order_ids")
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "fieldservice.action_fsm_dash_order"
        )
        if len(fsm_orders) > 1:
            action["domain"] = [("id", "in", fsm_orders.ids)]
        elif len(fsm_orders) == 1:
            action["views"] = [(self.env.ref("fieldservice.fsm_order_form").id, "form")]
            action["res_id"] = fsm_orders.id
        else:
            action = {"type": "ir.actions.act_window_close"}
        return action

    def write(self, values):
        res = super().write(values)
        if "commitment_date" in values:
            scheduled_date_start = values["commitment_date"]
            for order in self:
                for fsm_order in order.fsm_order_ids:
                    fsm_order.scheduled_date_start = (
                        scheduled_date_start or order.expected_date
                    )
        return res

    def _action_cancel(self):
        res = super()._action_cancel()
        # Use the same rights as the FSM order creation (sudo), so a
        # salesperson without field service access can cancel the sale.
        # Completed (or already cancelled) FSM orders keep their stage.
        self.sudo().mapped("fsm_order_ids").filtered(
            lambda fsm_order: not fsm_order.is_closed
        ).action_cancel()
        return res
