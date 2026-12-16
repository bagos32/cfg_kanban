"""Actual scanner catalogue and sheet selection, without a site or permission bypass."""
import ast
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]


class NumberLabelTests(unittest.TestCase):
    def setUp(self):
        tree=ast.parse((ROOT/'api/operator.py').read_text())
        names={'_normalise_scanner_quantity_steps','_normalise_scanner_number_steps','_scanner_command_catalog','get_scanner_command_catalog','get_scanner_command_sheet'}
        tree.body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        for n in tree.body:n.decorator_list=[]
        self.qr=Mock(side_effect=lambda value,size:'qr:'+value)
        self.permission=Mock()
        def throw(message,*args):raise ValueError(message)
        self.ns=dict(frappe=SimpleNamespace(parse_json=json.loads,throw=throw),flt=lambda v:float(v or 0),cint=lambda v:int(v or 0),
            get_qr_svg=self.qr,_require_scanner_command_print_permission=self.permission)
        exec(compile(tree,'operator.py','exec'),self.ns)

    def test_raw_payloads_and_separate_selection_quantity_commands_are_registered(self):
        rows=self.ns['get_scanner_command_catalog'](number_steps=['0','100','5','0.5'])
        by={r['payload']:r for r in rows}
        for text in ('0','100','5','0.5'):
            self.assertEqual(by[text]['category'],'Plain Numbers');self.assertEqual(by['+'+text]['category'],'Add Numbers')
        for payload in ('CFG:SELECT:1','CFG:QTY:MATERIAL:5','CFG:QTY:MATERIAL:+5','CFG:CMD:MATERIAL_RUN_BOUNDARY'):
            self.assertIn(payload,by)
        self.permission.assert_called_once();self.qr.assert_not_called()

    def test_selected_sheet_passes_exact_literal_payloads_to_existing_qr_renderer(self):
        rows=self.ns['get_scanner_command_sheet'](selected_payloads=['100','+5'],number_steps=['100','5'],custom_labels={'+5':'Add five'})
        self.assertEqual([r['payload'] for r in rows],['100','+5'])
        self.assertEqual(rows[1]['custom_label'],'Add five')
        self.assertEqual([c.args for c in self.qr.call_args_list],[('100',180),('+5',180)])
        self.permission.assert_called_once()

    def test_values_are_canonical_bounded_and_not_arbitrary_qr_content(self):
        normalize=self.ns['_normalise_scanner_number_steps']
        self.assertEqual(normalize('0, 00100, 100.0, .5, 0.000001'),['0','100','0.5','0.000001'])
        for value in (['+5'],['-1'],['NaN'],['Infinity'],['1e3'],['1000001'],['0.0000001'],['1.000000000000000000000000000001'],['<script>'],['CFG:CMD:START'],['0']*25):
            with self.subTest(value=value),self.assertRaises(ValueError):normalize(value)
        self.assertEqual(normalize([]),[])
        with self.assertRaises(ValueError):normalize('1e3')
        self.assertEqual(normalize('100'),['100'])
        self.assertEqual(normalize([0.000001,1000000]),['0.000001','1000000'])

    def test_unregistered_payloads_and_custom_titles_cannot_change_print_action(self):
        for kwargs in (dict(selected_payloads=['+6']),dict(selected_payloads=['100'],custom_labels={'CFG:BAD':'unsafe'})):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                self.ns['get_scanner_command_sheet'](number_steps=['100','5'],**kwargs)
        self.qr.assert_not_called()

    def test_print_permission_failure_precedes_generation(self):
        self.permission.side_effect=PermissionError('Denied')
        with self.assertRaises(PermissionError):self.ns['get_scanner_command_sheet'](selected_payloads=['100'])
        self.qr.assert_not_called()

    def test_existing_positional_sheet_arguments_and_explicit_no_number_labels_still_work(self):
        rows=self.ns['get_scanner_command_sheet']([5],['CFG:QTY:MATERIAL:5'],{},0)
        self.assertEqual([r['payload'] for r in rows],['CFG:QTY:MATERIAL:5'])
        catalog=self.ns['get_scanner_command_catalog'](number_steps=[])
        self.assertFalse(any(r['category'] in ('Plain Numbers','Add Numbers') for r in catalog))


if __name__=='__main__':unittest.main()
