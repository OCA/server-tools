# Copyright 2024 Camptocamp (https://www.camptocamp.com).
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html)

from unittest.mock import patch

from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.base_force_record_noupdate import post_init_hook

MODULE = "base_force_record_noupdate"


class TestBaseForceRecordNoupdate(BaseCommon):
    _test_user_groups = None

    def test_post_init_hook_default_models(self):
        for model_name in ("res.lang", "ir.access", "res.groups"):
            mod = self.env["ir.model"]._get(model_name)
            self.assertTrue(mod.exists())
            self.assertTrue(mod.force_noupdate)

    def test_post_init_hook_callable(self):
        post_init_hook(self.env)

    def test_00_test_model_create_noupdate_propagation(self):
        # NB: we're only testing models created through UI, the feature is not
        # supported yet for models created by the code itself
        imd = self.env["ir.model.data"].create(
            {
                "module": MODULE,
                "name": "test_ir_model_data_record",
                "model": "x_my.model.test.00",
                "noupdate": False,
            }
        )
        self.env["ir.model"].create(
            {
                "name": "My Model Test 00",
                "state": "manual",
                "model": "x_my.model.test.00",
                "force_noupdate": True,
            }
        )
        self.assertTrue(imd.noupdate)

    def test_01_test_model_write_noupdate_propagation(self):
        my_model = self.env["ir.model"].create(
            {
                "name": "My Model Test 01",
                "state": "manual",
                "model": "x_my.model.test.01",
                "force_noupdate": False,
            }
        )
        imd = self.env["ir.model.data"].create(
            {
                "module": MODULE,
                "name": "test_ir_model_data_record",
                "model": "x_my.model.test.01",
                "noupdate": False,
            }
        )
        my_model.force_noupdate = True
        self.assertTrue(imd.noupdate)

    def test_02_test_model_data_create_noupdate(self):
        self.env["ir.model"].create(
            [
                {
                    "name": f"My Model Test 02.{n}",
                    "state": "manual",
                    "model": f"x_my.model.test.02.{n}",
                    "force_noupdate": force_noupdate,
                }
                for n, force_noupdate in [(1, True), (2, False)]
            ]
        )
        imd1, imd2 = self.env["ir.model.data"].create(
            [
                {
                    "module": MODULE,
                    "name": f"test_ir_model_data_record_{n}",
                    "model": f"x_my.model.test.02.{n}",
                    "noupdate": False,
                }
                for n in (1, 2)
            ]
        )
        self.assertTrue(imd1.noupdate)
        self.assertFalse(imd2.noupdate)

    def test_model_data_create_without_noupdate_models(self):
        ir_model = self.env["ir.model"]
        with patch.object(
            type(ir_model),
            "_get_noupdate_models",
            return_value=ir_model.browse(),
        ):
            imd = self.env["ir.model.data"].create(
                {
                    "module": MODULE,
                    "name": "test_ir_model_data_record_no_noupdate_models",
                    "model": "x_my.model.test.08",
                    "noupdate": False,
                }
            )
        self.assertFalse(imd.noupdate)

    def test_model_write_without_force_noupdate(self):
        my_model = self.env["ir.model"].create(
            {
                "name": "My Model Test 03",
                "state": "manual",
                "model": "x_my.model.test.03",
                "force_noupdate": True,
            }
        )
        my_model.write({"name": "My Model Test 03 renamed"})

    def test_model_unlink_invalidates_noupdate_cache(self):
        ir_model = self.env["ir.model"]
        record = ir_model.create(
            {
                "name": "My Model Test 04",
                "state": "manual",
                "model": "x_my.model.test.04",
                "force_noupdate": True,
            }
        )
        record_id = record.id
        self.assertIn(record_id, ir_model._get_noupdate_model_ids())
        record.unlink()
        self.assertNotIn(record_id, ir_model._get_noupdate_model_ids())

    def test_get_noupdate_models(self):
        record = self.env["ir.model"].create(
            {
                "name": "My Model Test 05",
                "state": "manual",
                "model": "x_my.model.test.05",
                "force_noupdate": True,
            }
        )
        noupdate_models = self.env["ir.model"]._get_noupdate_models()
        self.assertIn(record, noupdate_models)

    def test_propagate_noupdate_without_matching_imd(self):
        self.env["ir.model"].create(
            {
                "name": "My Model Test 06",
                "state": "manual",
                "model": "x_my.model.test.06",
                "force_noupdate": True,
            }
        )
        self.env["ir.model"]._propagate_noupdate_to_model_data()

    def test_toggle_force_noupdate(self):
        model_on, model_off = self.env["ir.model"].create(
            [
                {
                    "name": "My Model Test 07.on",
                    "state": "manual",
                    "model": "x_my.model.test.07.on",
                    "force_noupdate": True,
                },
                {
                    "name": "My Model Test 07.off",
                    "state": "manual",
                    "model": "x_my.model.test.07.off",
                    "force_noupdate": False,
                },
            ]
        )
        (model_on | model_off).toggle_force_noupdate()
        self.assertFalse(model_on.force_noupdate)
        self.assertTrue(model_off.force_noupdate)
