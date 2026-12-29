# Copyright 2026 Odoo Community Association (OCA)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from lxml import etree
from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestFSMEquipmentRelation(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Equipment = cls.env["fsm.equipment"]
        cls.Relation = cls.env["fsm.equipment.relation"]
        cls.relation_type = cls.env["fsm.equipment.relation.type"].create(
            {
                "name": "Provides",
                "inverse_name": "Provided by",
                "code": "test_provides",
            }
        )
        cls.equipment = cls.Equipment.create({"name": "Test source equipment"})
        cls.related_equipment = cls.Equipment.create({"name": "Test related equipment"})

    def test_create_relation_and_smart_button(self):
        relation = self.Relation.create(
            {
                "equipment_id": self.equipment.id,
                "related_equipment_id": self.related_equipment.id,
                "relation_type_id": self.relation_type.id,
            }
        )
        self.assertEqual(self.equipment.relation_count, 1)
        self.assertEqual(self.related_equipment.relation_count, 1)
        self.assertEqual(self.equipment.relation_ids, relation)
        self.assertEqual(self.related_equipment.inverse_relation_ids, relation)
        self.assertEqual(self.equipment.all_relation_ids, relation)
        self.assertEqual(self.related_equipment.all_relation_ids, relation)
        self.assertEqual(relation.relation_name, "Provides")
        self.assertEqual(relation.inverse_relation_name, "Provided by")
        self.assertEqual(
            relation.relation_type_id.display_name,
            "Provides",
        )
        self.assertEqual(
            relation.relation_type_id.with_context(
                relation_direction="inverse"
            ).display_name,
            "Provided by",
        )
        self.assertEqual(
            self.equipment.action_view_relations()["domain"],
            [
                "|",
                ("equipment_id", "=", self.equipment.id),
                ("related_equipment_id", "=", self.equipment.id),
            ],
        )

    def test_create_relation_from_inverse_side(self):
        self.related_equipment.write(
            {
                "inverse_relation_ids": [
                    (
                        0,
                        0,
                        {
                            "equipment_id": self.equipment.id,
                            "relation_type_id": self.relation_type.id,
                        },
                    )
                ]
            }
        )
        relation = self.Relation.search(
            [
                ("equipment_id", "=", self.equipment.id),
                ("related_equipment_id", "=", self.related_equipment.id),
                ("relation_type_id", "=", self.relation_type.id),
            ]
        )
        self.assertEqual(len(relation), 1)
        self.assertEqual(self.equipment.relation_ids, relation)
        self.assertEqual(self.related_equipment.inverse_relation_ids, relation)
        self.assertEqual(self.equipment.relation_count, 1)
        self.assertEqual(self.related_equipment.relation_count, 1)

    def test_create_relation_actions_preserve_direction(self):
        direct_action = self.equipment.action_create_direct_relation()
        self.assertEqual(
            direct_action["context"]["default_equipment_id"],
            self.equipment.id,
        )
        self.assertNotIn("default_related_equipment_id", direct_action["context"])
        self.assertEqual(direct_action["context"]["relation_direction"], "direct")
        inverse_action = self.equipment.action_create_inverse_relation()
        self.assertEqual(
            inverse_action["context"]["default_related_equipment_id"],
            self.equipment.id,
        )
        self.assertNotIn("default_equipment_id", inverse_action["context"])
        self.assertEqual(inverse_action["context"]["relation_direction"], "inverse")
        self.assertEqual(
            inverse_action["context"]["current_equipment_id"], self.equipment.id
        )

    def test_relation_type_name_search_uses_both_labels(self):
        relation_types = self.env["fsm.equipment.relation.type"]
        self.assertIn(
            self.relation_type.id,
            dict(
                relation_types.with_context(relation_direction="direct").name_search(
                    "Provides"
                )
            ),
        )
        self.assertIn(
            self.relation_type.id,
            dict(
                relation_types.with_context(relation_direction="inverse").name_search(
                    "Provided by"
                )
            ),
        )
        self.assertEqual(
            dict(
                relation_types.with_context(relation_direction="inverse").name_search(
                    "Provided by"
                )
            )[self.relation_type.id],
            "Provided by",
        )

    def test_relation_lists_use_requested_columns(self):
        view = self.env.ref(
            "fieldservice_equipment_relation.fsm_equipment_form_view_relation"
        )
        arch = etree.fromstring(view.get_combined_arch())
        relation_fields = arch.xpath("//field[@name='all_relation_ids']")
        self.assertEqual(len(relation_fields), 2)
        direct_field, inverse_field = relation_fields
        self.assertEqual(
            direct_field.get("context"),
            "{'relation_direction': 'direct'}",
        )
        self.assertEqual(
            inverse_field.get("context"),
            "{'relation_direction': 'inverse'}",
        )
        direct_columns = direct_field.xpath("./list/field/@name")[:3]
        inverse_columns = inverse_field.xpath("./list/field/@name")[:3]
        self.assertEqual(
            direct_columns,
            ["equipment_id", "relation_type_id", "related_equipment_id"],
        )
        self.assertEqual(
            inverse_columns,
            ["related_equipment_id", "inverse_relation_name", "equipment_id"],
        )
        self.assertFalse(arch.xpath("//field[@name='display_relation_sentence']"))
        sections = arch.xpath("//div[hasclass('o_fsm_equipment_relation_section')]")
        self.assertEqual(len(sections), 2)
        button_names = (
            "action_create_direct_relation",
            "action_create_inverse_relation",
        )
        for section, button_name in zip(sections, button_names, strict=False):
            header = section.xpath(
                "./div[hasclass('o_fsm_equipment_relation_header')]"
            )[0]
            self.assertEqual(len(header.xpath("./h3")), 1)
            self.assertEqual(
                header.xpath("./button/@name"),
                [button_name],
            )
            self.assertFalse(section.xpath("./group"))
        for field in (direct_field, inverse_field):
            relation_list = field.xpath("./list")[0]
            self.assertEqual(relation_list.get("create"), "false")
            self.assertEqual(relation_list.get("edit"), "false")
            self.assertEqual(relation_list.get("delete"), "false")

    def test_cannot_relate_equipment_to_itself(self):
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.Relation.create(
                {
                    "equipment_id": self.equipment.id,
                    "related_equipment_id": self.equipment.id,
                    "relation_type_id": self.relation_type.id,
                }
            )

    def test_date_order(self):
        with self.assertRaises(ValidationError):
            self.Relation.create(
                {
                    "equipment_id": self.equipment.id,
                    "related_equipment_id": self.related_equipment.id,
                    "relation_type_id": self.relation_type.id,
                    "date_start": "2026-02-01",
                    "date_end": "2026-01-01",
                }
            )
