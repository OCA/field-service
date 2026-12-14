# Copyright 2025 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class FSMOrder(models.Model):
    _inherit = "fsm.order"

    timesheet_ids = fields.One2many(
        comodel_name="account.analytic.line",
        inverse_name="fsm_order_id",
        string="Timesheet",
    )
    person_employee_id = fields.Many2one(
        related="person_id.employee_id",
        string="Worker Employee",
    )

    def _fsm_timesheet_project(self):
        project = self.env.ref(
            "fieldservice_timesheet.fsm_timesheet_project",
            raise_if_not_found=False,
        )
        if project:
            return project
        return self.env["project.project"].search(
            [("name", "=", "Field Service"), ("allow_timesheets", "=", True)],
            limit=1,
        )

    def _ensure_timesheet_project(self):
        project = self._fsm_timesheet_project()
        if not project:
            return
        for order in self:
            if order.person_id.worker_type == "employee" and not order.project_id:
                order.project_id = project

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._ensure_timesheet_project()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if "person_id" in vals or "project_id" in vals:
            self._ensure_timesheet_project()
        return res

    @api.onchange("person_id")
    def _onchange_person_id_timesheet_project(self):
        if self.person_id.worker_type == "employee" and not self.project_id:
            self.project_id = self._fsm_timesheet_project()
