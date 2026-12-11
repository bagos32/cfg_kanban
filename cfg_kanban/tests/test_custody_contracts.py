import ast
import json
from pathlib import Path
import unittest
from cfg_kanban.tests.test_custody import Environment, ValidationError

ROOT = Path(__file__).resolve().parents[1]


class CustodyContracts(unittest.TestCase):
    def test_registry_and_select_expose_only_released_type(self):
        e = Environment()
        self.assertEqual(set(e.model.REGISTRY), {'Shared Item Loan','Shift Handover','Employee Assignment'})
        meta = self.metadata('cfg_kanban_custody_item')
        field = next(f for f in meta['fields'] if f['fieldname'] == 'card_type')
        self.assertEqual(field['options'], 'Shared Item Loan\nShift Handover\nEmployee Assignment')
        self.assertFalse(meta['track_changes'], 'Raw scan identities must not enter generic Version audit')
        loan=self.metadata('cfg_kanban_custody_loan')
        native={f['fieldname']:f for f in loan['fields']}
        self.assertEqual(set(native['card_type']['options'].splitlines()),set(e.model.REGISTRY), 'Every released primary type must pass native Loan Select validation')
        self.assertTrue(set(e.model.OPEN).issubset(set(native['status']['options'].splitlines())))
        item={f['fieldname']:f for f in meta['fields']}
        self.assertTrue(set(e.model.OPEN).issubset(set(item['availability']['options'].splitlines())))

    @staticmethod
    def metadata(folder):
        return json.loads((ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')).read_text())

    def test_native_permissions_are_admin_only_and_records_have_db_fences(self):
        for folder in ('cfg_kanban_custody_item','cfg_kanban_custody_loan','cfg_kanban_custody_event','cfg_kanban_custody_handover'):
            meta=self.metadata(folder)
            self.assertEqual({r['role']for r in meta['permissions']},{'System Manager'})
            self.assertFalse(meta.get('is_submittable'))
            self.assertEqual(set(meta['field_order']),{f['fieldname']for f in meta['fields']})
        for folder, key in [('cfg_kanban_custody_item','scan_id'),('cfg_kanban_custody_item','reference_key'),
                            ('cfg_kanban_custody_loan','open_item_key'),('cfg_kanban_custody_event','request_key'),('cfg_kanban_custody_handover','open_item_key')]:
            meta=self.metadata(folder)
            field=next(f for f in meta['fields']if f['fieldname']==key)
            self.assertTrue(field['unique']);self.assertTrue(field['read_only'])

    def test_endpoints_are_fixed_authenticated_post_and_mobile_uses_only_fixed_worker_adapter(self):
        tree=ast.parse((ROOT/'api/custody.py').read_text())
        for node in tree.body:
            if isinstance(node,ast.FunctionDef):
                self.assertEqual(len(node.decorator_list),1)
                decorator=node.decorator_list[0]
                kwargs={k.arg:ast.literal_eval(k.value)for k in decorator.keywords}
                self.assertEqual(kwargs,{'methods':['POST']})
        mobile=(ROOT/'services/mobile_operations.py').read_text()
        self.assertNotIn('api.custody',mobile)
        self.assertIn('services.mobile_custody.invoke',mobile)

    def test_service_panel_dispatches_custody_before_operator_fallback(self):
        source=(ROOT/'cfg_kanban/page/kanban_tasks/kanban_tasks.js').read_text()
        self.assertIn('open-custody',source)
        routing=source[source.index('async function process_scanner_value'):source.index('async function load_service_card')]
        self.assertLess(routing.index('CFG:CUSTODY:ITEM:'),routing.index('load_service_card(raw)'))
        self.assertIn('Your operator login is retained',source)
        ui=(ROOT/'public/js/custody_panel.js').read_text()
        for command in ('CUSTODY_OPEN','CUSTODY_TAKE','CUSTODY_RETURN','CUSTODY_READBACK','CUSTODY_FIELDS','CONFIRM','CANCEL'):
            self.assertIn(command,ui)
        catalog=(ROOT/'api/operator.py').read_text()
        for suffix in ('OPEN','TAKE','RETURN','REPORT_RETURN','LOST','DAMAGED','RECOVER','CORRECT_DUE','REASSIGN_CUSTODIAN','HISTORY','FIELDS','CLEAR_FIELD','RETRY','READBACK','HANDOVER_INCOMING','HANDOVER_PROPOSE','HANDOVER_ACCEPT','HANDOVER_REJECT','HANDOVER_CANCEL','HANDOVER_EXPIRE'):
            self.assertIn('CFG:CMD:CUSTODY_'+suffix,catalog)
        self.assertIn('anotherModal',ui)
        self.assertIn('state.child',ui)
        for suffix in ('ISSUE','ACCEPT','REJECT','CANCEL','EXPIRE','RECOVER','REVIEW','DATES','REQUEST_RETURN','RECEIVE','MY','INBOX','ACTIVE','REVIEWS','OVERDUE'):
            self.assertIn('CFG:CMD:CUSTODY_ASSIGN_'+suffix,catalog)
            self.assertIn('CUSTODY_ASSIGN_'+suffix,ui)

    def test_print_format_is_native_and_all_new_links_resolve(self):
        p=ROOT/'cfg_kanban/print_format/cfg_take_and_return_label/cfg_take_and_return_label.json'
        meta=json.loads(p.read_text())
        self.assertEqual(meta['doc_type'],'CFG Kanban Custody Item')
        self.assertIn('doc.card_type',meta['html']);self.assertIn('doc.item_reference',meta['html'])
        self.assertIn('doc.qr_payload',meta['html'])
        self.assertNotIn('loan.holder',meta['html'])
        names={json.loads(p.read_text())['name']for p in (ROOT/'cfg_kanban/doctype').glob('*/*.json')}
        for folder in ('cfg_kanban_custody_item','cfg_kanban_custody_loan','cfg_kanban_custody_event','cfg_kanban_custody_borrower','cfg_kanban_custody_handover'):
            meta=self.metadata(folder)
            for field in meta['fields']:
                if field['fieldtype'] in ('Link','Table') and (field.get('options')or'').startswith('CFG '):
                    self.assertIn(field['options'],names)

    def test_handover_records_are_controlled_and_expiry_is_background_only(self):
        meta=self.metadata('cfg_kanban_custody_handover')
        self.assertFalse(meta.get('allow_rename'))
        self.assertTrue(all(f.get('read_only') for f in meta['fields'] if f['fieldtype']!='Section Break'))
        self.assertFalse(any(p.get('create') or p.get('write') or p.get('delete') for p in meta['permissions']))
        e=Environment()
        with self.assertRaises(PermissionError):e.setup.guard_transaction(e.get_doc(dict(doctype=e.model.HANDOVER_DOC)))
        source=(ROOT/'services/custody_handover.py').read_text()
        self.assertIn('limit_page_length=100',source)
        self.assertIn('cfg_kanban.services.custody_handover.expire_due',(ROOT/'hooks.py').read_text())
        self.assertIn('custody_handover',(ROOT/'install.py').read_text().lower().replace(' ','_'))

    def test_setup_rejects_retirement_and_controlled_edits_during_loan(self):
        e=Environment();e.perform('Aina','take')
        e.user=e.frappe.session.user='Administrator'
        doc=e.get_doc(e.custody.ITEM,'KEY');doc.active=0
        with self.assertRaisesRegex(ValidationError,'open loan'):e.setup.validate_item(doc)
        e.db.commit()
        doc=e.get_doc(e.custody.ITEM,'KEY');doc.current_loan=None
        with self.assertRaises(PermissionError):e.setup.validate_item(doc)
        e.db.commit()

    def test_setup_policy_edits_preserve_existing_snapshot_and_change_future_default(self):
        e=Environment();first,_=e.perform('Aina','take')
        e.user=e.frappe.session.user='Administrator'
        doc=e.get_doc(e.custody.ITEM,'KEY');doc.due_minutes=90
        e.setup.validate_item(doc)
        self.assertEqual(doc.due_minutes,90)
        self.assertIn('"due_minutes": 60',e.docs[e.custody.LOAN][first['receipt']['loan']].policy_json)
        e.db.commit()

    def test_administrator_without_operator_identity_has_no_floor_authority(self):
        e=Environment();e.user=e.frappe.session.user='Administrator'
        with self.assertRaises(PermissionError):e.custody.context('missing',item_name='KEY')
        with self.assertRaises(PermissionError):e.custody.context('Outsider',item_name='KEY')


if __name__=='__main__':unittest.main()
