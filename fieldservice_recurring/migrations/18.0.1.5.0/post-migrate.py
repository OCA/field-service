# SPDX-FileCopyrightText: 2026 Coop IT Easy SC
#
# SPDX-License-Identifier: AGPL-3.0-or-later

from openupgradelib import openupgrade


@openupgrade.migrate()
def migrate(env, version):
    """Convert description values following the Text -> Html field change."""
    openupgrade.convert_field_to_html(
        env.cr, "fsm_recurring_template", "description", "description"
    )
    openupgrade.convert_field_to_html(
        env.cr, "fsm_recurring", "description", "description"
    )
