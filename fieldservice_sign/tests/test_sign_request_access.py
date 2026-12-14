# Copyright (C) 2026 Gray Matter Logic (<https://www.graymatterlogic.com>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import base64

from odoo.tests.common import new_test_user
from odoo.tools.misc import file_open

from odoo.addons.fieldservice.tests.test_fsm_common import FSMCommon


class TestSignRequestAccess(FSMCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        with file_open("sign_oca/tests/empty.pdf", "rb") as pdf_file:
            cls.pdf_data = base64.b64encode(pdf_file.read())
        cls.role = cls.env["sign.oca.role"].create({"name": "Access Test Role"})
        cls.portal_user = new_test_user(
            cls.env,
            login="sign_portal_user",
            groups="base.group_portal",
        )
        cls.worker = cls.env["fsm.person"].create({"name": "Own Worker"})
        cls.fsm_user = new_test_user(
            cls.env,
            login="sign_fsm_user_own",
            groups="fieldservice.group_fsm_user_own",
            partner_id=cls.worker.partner_id.id,
        )
        cls.other_worker = cls.env["fsm.person"].create({"name": "Other Worker"})
        cls.own_order = cls.env["fsm.order"].create(
            {
                "location_id": cls.test_location.id,
                "person_id": cls.worker.id,
            }
        )
        cls.other_order = cls.env["fsm.order"].create(
            {
                "location_id": cls.test_location.id,
                "person_id": cls.other_worker.id,
            }
        )
        cls.own_request = cls._create_request(
            "Own request", cls.own_order, cls.portal_user.partner_id
        )
        cls.other_request = cls._create_request(
            "Other request", cls.other_order, cls.other_worker.partner_id
        )

    @classmethod
    def _create_request(cls, name, order, partner):
        return cls.env["sign.oca.request"].create(
            {
                "name": name,
                "data": cls.pdf_data,
                "record_ref": f"fsm.order,{order.id}",
                "signer_ids": [
                    (0, 0, {"partner_id": partner.id, "role_id": cls.role.id})
                ],
            }
        )

    def test_portal_user_reads_own_sign_request(self):
        requests = self.env["sign.oca.request"].with_user(self.portal_user)
        self.assertEqual(
            requests.search([("id", "=", self.own_request.id)]),
            self.own_request,
        )
        self.assertFalse(requests.search([("id", "=", self.other_request.id)]))

    def test_fsm_user_own_reads_assigned_sign_request(self):
        requests = self.env["sign.oca.request"].with_user(self.fsm_user)
        self.assertEqual(
            requests.search([("id", "=", self.own_request.id)]),
            self.own_request,
        )
        self.assertFalse(requests.search([("id", "=", self.other_request.id)]))
