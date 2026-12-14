# Copyright 2026 Gray Matter Logic
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FSMEquipment(models.Model):
    _inherit = "fsm.equipment"

    shape = fields.GeoPoint(
        related="current_location_id.shape", string="Coordinate"
    )
    stage_name = fields.Char(related="stage_id.name", string="Stage Name")
    custom_color = fields.Char(related="stage_id.custom_color", string="Stage Color")
