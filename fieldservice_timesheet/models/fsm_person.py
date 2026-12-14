# Copyright 2026 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class FSMPerson(models.Model):
    _inherit = "fsm.person"

    employee_id = fields.Many2one("hr.employee", string="HR Employee", copy=False)

    def _ensure_employee(self):
        for person in self:
            if person.worker_type != "employee" or person.employee_id:
                continue
            company = person.company_id or self.env.company
            employee = self.env["hr.employee"].search(
                [
                    ("work_contact_id", "=", person.partner_id.id),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not employee:
                employee = self.env["hr.employee"].sudo().create(
                    {
                        "name": person.name,
                        "work_contact_id": person.partner_id.id,
                        "company_id": company.id,
                    }
                )
            person.employee_id = employee

    @api.model_create_multi
    def create(self, vals_list):
        persons = super().create(vals_list)
        persons._ensure_employee()
        return persons

    def write(self, vals):
        res = super().write(vals)
        if {"worker_type", "name", "partner_id"} & set(vals):
            self._ensure_employee()
        return res
