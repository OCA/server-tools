# Copyright 2021 Ecosoft Co., Ltd. (http://ecosoft.co.th)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).

from odoo.orm.model_classes import add_to_registry
from odoo.tests import common


class CommonBaseSequenceOption(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sequence_option_model = cls.registry["ir.sequence.option"]
        cls.origin_ir_sequence_option_classes = sequence_option_model._base_classes__
        cls.origin_ir_sequence_option_inherit_module = (
            sequence_option_model._inherit_module.copy()
        )

        from .base_sequence_tester import BaseSequenceTester, IrSequenceOption

        add_to_registry(cls.registry, BaseSequenceTester)
        add_to_registry(cls.registry, IrSequenceOption)

        models_to_setup = [BaseSequenceTester._name, "ir.sequence.option"]
        cls.registry._setup_models__(cls.env.cr, models_to_setup)
        cls.registry.init_models(cls.env.cr, models_to_setup, {"models_to_check": True})
        cls.addClassCleanup(cls.restore_ir_sequence_option_classes)
        cls.addClassCleanup(cls.registry.__delitem__, BaseSequenceTester._name)

    @classmethod
    def restore_ir_sequence_option_classes(cls):
        model = cls.registry["ir.sequence.option"]
        model._base_classes__ = cls.origin_ir_sequence_option_classes
        model._inherit_module = cls.origin_ir_sequence_option_inherit_module
        cls.registry._setup_models__(cls.env.cr, ["ir.sequence.option"])

    def setUp(self):
        super().setUp()

        self.test_model = self.env["base.sequence.tester"]

        self.tester_model = self.env["ir.model"].search(
            [("model", "=", "base.sequence.tester")]
        )

        # Access record:
        self.env["ir.model.access"].create(
            {
                "name": "access.tester",
                "model_id": self.tester_model.id,
                "perm_read": 1,
                "perm_write": 1,
                "perm_create": 1,
                "perm_unlink": 1,
            }
        )

        # Create sequence for type A and type B
        self.ir_sequence_obj = self.env["ir.sequence"]
        self.ir_sequence_obj.create(
            {
                "name": "Default Sequence",
                "code": "base.sequence.tester",
                "padding": 5,
                "prefix": "DEF/",
            }
        )
        seq_a = self.ir_sequence_obj.create(
            {
                "name": "Type A",
                "padding": 5,
                "prefix": "TYPE-A/",
            }
        )
        seq_b = self.ir_sequence_obj.create(
            {
                "name": "Type B",
                "padding": 5,
                "prefix": "TYPE-B/",
            }
        )

        # Create sequence options for model base.sequence.tester:
        self.base_sequence_obj = self.env["ir.sequence.option"]
        self.base_seq = self.base_sequence_obj.create(
            {
                "name": "Test Model",
                "model": "base.sequence.tester",
                "use_sequence_option": True,
            }
        )
        self.sequence_obj = self.env["ir.sequence.option.line"]
        self.sequence_obj.create(
            {
                "base_id": self.base_seq.id,
                "name": "Option 1",
                "filter_domain": [("test_type", "=", "a")],
                "sequence_id": seq_a.id,
            }
        )
        self.sequence_obj.create(
            {
                "base_id": self.base_seq.id,
                "name": "Option 1",
                "filter_domain": [("test_type", "=", "b")],
                "sequence_id": seq_b.id,
            }
        )
