"""Trip-bound collection executes the existing direct intake/QC factory offline; no site or ledger acceptance."""
import datetime,json,types,unittest
from cfg_kanban.tests import test_direct_customer_returns as direct
from cfg_kanban.tests.test_vehicle_overview import load

class TestDriverCollections(unittest.TestCase):
    def setUp(self):
        self.d=direct.TestDirectCustomerReturns();self.d.setUp();self.d.direct._returns=lambda:self.d.returns;self.d.current_read_required=False
        old_setting=self.d.frappe.db.get_single_value
        self.d.frappe.db.get_single_value=lambda doctype,field:None if field=='old_return_item_group' else old_setting(doctype,field)
        self.d.add('Warehouse','LORRY',company='A')
        self.profile=self.d.profile;self.session=self.d.session
        self.trip=direct.Doc(name='TRIP',doctype='CFG Kanban Delivery Trip',company='A',state='Planned',driver_route_state='In Progress',driver_route_snapshot_json=json.dumps({'vehicle':'LORRY'}))
        self.stop=direct.Doc(stop_key='STOP',customer='CUST',customer_address='CUST ADDRESS')
        self.ns=load('services/driver_collections.py',dict(frappe=self.d.frappe,json=json,intake=self.d.direct,record=self.d.record,now_datetime=lambda:datetime.datetime(2026,11,21,18)))
        self.values=dict(inspection_location='QC BAY',customer_return_reason='Old damaged goods',lines=[dict(item_code='BAG',claimed_qty=3,condition='Damaged')],reported_source_reference='Previous delivery DN-OLD')
    def preview(self):return self.ns['preview'](self.trip,self.stop,self.values,self.profile,'TOKEN')
    def collect(self,key='EVENT'):return self.ns['collect'](self.trip,self.stop,self.values,self.profile,self.session,'TOKEN',key)
    def case(self):return next(iter(self.d.data[direct.CASE].values()))
    def test_old_collection_creates_one_existing_native_qc_case_without_stock_or_credit(self):
        before=self.preview();self.assertEqual(before['lines'][0]['stock_uom'],'Nos');result=self.collect()
        case=self.case();self.assertEqual(result['return_case'],case.name);self.assertEqual(case.state,'Awaiting QC Receipt')
        self.assertEqual(case.claimed_total_qty,3);self.assertFalse(case.stock_already_owned);self.assertEqual(case.driver_trip,'TRIP')
        self.assertEqual(case.collection_vehicle_warehouse,'LORRY');self.assertEqual(case.reported_source_reference,'Previous delivery DN-OLD')
        self.assertEqual(case.collected_by,self.profile.employee)
        self.assertFalse(self.d.returns._assert_accounting_ready.__globals__['execute_command'].called)
    def test_scope_comes_from_saved_stop_not_untrusted_payload(self):
        self.values.update(company='B',customer='OTHER',customer_address=None)
        self.collect();case=self.case();self.assertEqual((case.selling_company,case.customer,case.customer_address),('A','CUST','CUST ADDRESS'))
    def test_preview_and_collection_do_not_reload_ui_suggestion_catalogues(self):
        from unittest.mock import Mock
        self.ns['_scoped_inputs']=Mock(side_effect=AssertionError('Catalogue requested during execution'))
        self.preview();self.collect();self.ns['_scoped_inputs'].assert_not_called()
    def test_new_collection_rechecks_current_group_after_preview(self):
        self.d.data['Item']['BAG'].item_group='Products'
        self.ns['_item_groups']=lambda:('Products',['Products'])
        self.preview()
        self.ns['_item_groups']=lambda:('Other',['Other'])
        with self.assertRaisesRegex(ValueError,'configured Old Customer Return Item Group'):self.collect()
        self.assertFalse(self.d.data.get(direct.CASE))
    def test_existing_return_note_keeps_saved_items_after_catalogue_scope_changes(self):
        from unittest.mock import Mock
        self.collect();case=self.case();case.driver_trip=None;case.collection_key=None
        self.values={'existing_return_case':case.name}
        self.ns['_validate_item_group']=Mock(side_effect=AssertionError('Existing note was refiltered'))
        self.preview();self.collect('PICKUP');self.ns['_validate_item_group'].assert_not_called()
        self.assertEqual(case.lines[0].item_code,'BAG');self.assertEqual(len(self.d.data[direct.CASE]),1)
    def test_unstarted_or_closed_office_trip_cannot_collect(self):
        for field,value in [('driver_route_state','Not Started'),('state','Closed')]:
            old=self.trip[field];self.trip[field]=value
            with self.assertRaisesRegex(ValueError,'Start the route'):self.collect()
            self.trip[field]=old
        self.assertFalse(self.d.data.get(direct.CASE))
    def test_collection_location_and_company_permissions_remain_native(self):
        self.values['inspection_location']='BAY B'
        with self.assertRaisesRegex(ValueError,'Company'):self.preview()
        self.values['inspection_location']='QC BAY';self.d.data['Company']['A']._denied=True
        with self.assertRaises(PermissionError):self.collect()
    def test_existing_temporary_note_is_collected_without_creating_another_claim(self):
        self.collect();case=self.case();case.driver_trip=None;case.driver_stop_key=None;case.collection_key=None
        case.created_by_operator='SALESPERSON';self.values={'existing_return_case':case.name}
        view=self.preview();self.assertEqual(view['existing_return_case'],case.name)
        self.collect('PICKUP');self.assertEqual(len(self.d.data[direct.CASE]),1)
        self.assertEqual(case.created_by_operator,'SALESPERSON');self.assertEqual(case.collected_by,self.profile.employee)
        result=self.d.returns.get_return_case(case.name,'TOKEN');self.assertEqual(result['name'],case.name)
        with self.assertRaisesRegex(ValueError,'already collected'):self.collect('DUPLICATE')
    def test_existing_case_cannot_cross_customer_company_or_custody(self):
        self.collect();case=self.case();case.driver_trip=None;case.collection_key=None;self.values={'existing_return_case':case.name}
        for field,value in [('customer','OTHER'),('selling_company','B'),('stock_already_owned',1),('state','QC In Progress')]:
            old=case.get(field);case[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):self.preview()
            case[field]=old
    def test_old_return_still_enters_existing_qc_accounting_pipeline(self):
        self.collect();case=self.case();self.profile.responsibilities.append(direct.Doc(responsibility='Customer Return QC'))
        self.d.returns.start_qc_inspection(case.name,'START','TOKEN')
        rows=[dict(name=r.name,received_qty=3,accepted_qty=3,rejected_qty=0,qc_disposition='Accept for Credit') for r in case.lines]
        self.d.returns.complete_qc_inspection(case.name,rows,'Inspected','QC','TOKEN')
        self.assertEqual(case.state,'QC Completed - Accounting Pending');self.assertEqual(case.accounting_status,'Pending Source Selection')
    def test_reported_original_reference_never_selects_accounting_source(self):
        self.values['reported_source_reference']='SI-12345';self.collect();case=self.case()
        self.assertFalse(case.accounting_sales_invoice);self.assertFalse(case.credit_document)
        self.assertFalse(case.original_delivery_note);self.assertEqual(case.reported_source_reference,'SI-12345')
    def test_existing_note_requires_native_read_even_for_same_customer(self):
        self.collect();case=self.case();case.driver_trip=None;case.collection_key=None;case._denied=True;self.values={'existing_return_case':case.name}
        with self.assertRaises(PermissionError):self.preview()

from cfg_kanban.tests.test_driver_bridge import DriverFixture
from cfg_kanban.tests.test_permission_bridge import Row, load_functions


class TestScopedReturnChoices(DriverFixture):
    def setUp(self):
        super().setUp()
        self.f.permissions.has_permission=lambda doctype,ptype,**kwargs:self.f.has_permission(
            doctype,ptype,**{key:value for key,value in kwargs.items() if key!='raise_exception'})
        self.ns=load_functions('services/driver_collections.py',dict(frappe=self.f))
        self.add('Location','QC A',company='A',disabled=0)
        self.add('Location','QC B',company='B',disabled=0)
        self.add('Location','SHARED',company=None,disabled=0)
        self.add('Location','OLD',company='A',disabled=1)
        self.metadata('Location',[Row(fieldname='company'),Row(fieldname='disabled')],
            [Row(role='Inspection Role',read=1)])
        self.add('Item','RETURN ITEM',disabled=0,has_variants=0)
        self.metadata('Item',[Row(fieldname='disabled'),Row(fieldname='has_variants')],
            [Row(role='Inspection Role',read=1)])
        self.add('Batch','OLD LOT',disabled=0)
        self.metadata('Batch',[Row(fieldname='disabled')],[Row(role='Inspection Role',read=1)])

    def choices(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):return self.ns['_scoped_inputs'](self.trip)

    def test_private_choices_include_only_readable_active_location_and_minimal_names(self):
        result=self.choices()
        self.assertEqual(set(result['return_inputs']['Location']),{'QC A','SHARED'})
        self.assertNotIn('Item',result['return_inputs'])  # Items use the separate live search.
        self.assertIn('OLD LOT',result['return_inputs']['Batch'])
        self.assertNotIn('disabled',str(result));self.assertIn('100',result['return_input_help'])

    def test_missing_mirrored_or_executor_read_does_not_grant_choices(self):
        self.meta['Location'].permissions=[]
        self.assertEqual(self.choices()['return_inputs']['Location'],[])
        self.meta['Location'].permissions=[Row(role='Inspection Role',read=1)]
        from unittest.mock import patch
        with patch.dict(self.roles,{'private@example.com':[]}):
            with self.assertRaises(PermissionError):self.choices()

    def test_native_intake_has_no_custom_choices_or_changed_native_permissions(self):
        self.assertEqual(self.ns['_scoped_inputs'](self.trip),{})

    def test_wrong_trip_and_http_execution_context_cannot_read_scoped_choices(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):
            with self.assertRaises(PermissionError):self.ns['_scoped_inputs'](Row(name='OTHER',company='A'))


class TestReturnItemCatalogue(TestScopedReturnChoices):
    def setUp(self):
        super().setUp()
        self.group=''
        self.f.db.get_single_value=lambda doctype,field:self.group if field=='old_return_item_group' else 1
        self.metadata('Item',[Row(fieldname='item_name'),Row(fieldname='disabled'),
            Row(fieldname='has_variants'),Row(fieldname='item_group')],[Row(role='Inspection Role',read=1)])
        # Adapter for Frappe's native field API; actual native row/query checks
        # still run through the fixture's get_list and Driver permission hooks.
        self.native_item_fields={'name','item_name'}
        self.ns['_native_item_fields']=lambda:self.native_item_fields
        self.add('Item Group','Products',lft=1,rgt=6)
        self.add('Item Group','Noodles',lft=2,rgt=3)
        self.add('Item Group','Other',lft=7,rgt=8)
        for n in range(130):
            self.add('Item',f'P-{n:03}',item_name=f'Prepared product {n}',item_group='Noodles',disabled=0,has_variants=0)
        self.add('Item','ZZZ-NOODLE',item_name='RW Noodle carton',item_group='Products',disabled=0,has_variants=0)
        self.add('Item','BROOM',item_name='Floor broom',item_group='Other',disabled=0,has_variants=0)
        self.add('Item','DISABLED',item_name='Disabled noodle',item_group='Products',disabled=1,has_variants=0)
        self.add('Item','TEMPLATE',item_name='Noodle template',item_group='Products',disabled=0,has_variants=1)
        self.add('Item','LITERAL_%',item_name='Literal symbols',item_group='Products',disabled=0,has_variants=0)
        self.item_queries=[]
        original_list=self.f.get_list
        def limited(doctype,**kwargs):
            self.item_queries.append((doctype,kwargs))
            rows=sorted(original_list(doctype,**kwargs),key=lambda row:row.name)
            return rows[:kwargs.get('limit_page_length') or len(rows)]
        self.f.get_list=limited

    def matches(self,doc,filters):
        import re
        for field,wanted in (filters or {}).items():
            value=doc.get(field)
            if not isinstance(wanted,(list,tuple)):
                if value!=wanted:return False
                continue
            op,target=wanted
            if op=='in' and value not in target:return False
            if op=='not in' and value in target:return False
            if op=='>=' and (value is None or value<target):return False
            if op=='<=' and (value is None or value>target):return False
            if op=='like':
                pattern='';i=0
                while i<len(target):
                    c=target[i]
                    if c=='\\' and i+1<len(target):i+=1;pattern+=re.escape(target[i])
                    else:pattern+='.*' if c=='%' else '.' if c=='_' else re.escape(c)
                    i+=1
                if not re.fullmatch(pattern,str(value or ''),re.IGNORECASE):return False
        return True

    def find(self,term=''):
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):return self.ns['item_choices'](self.trip,term)

    def test_blank_setting_is_all_with_bounded_results_and_search_beyond_first_hundred(self):
        first=self.find();self.assertEqual(first['item_group'],'');self.assertEqual(len(first['items']),25);self.assertTrue(first['has_more'])
        self.assertNotIn('ZZZ-NOODLE',[row['item_code'] for row in first['items']])
        for query in ('ZZZ-NOODLE','RW Noodle'):
            self.assertEqual(self.find(query)['items'],[dict(item_code='ZZZ-NOODLE',item_name='RW Noodle carton')])
        self.assertEqual(self.find('Floor broom')['items'][0]['item_code'],'BROOM')
        self.assertTrue(all(q['limit_page_length']<=26 for dt,q in self.item_queries if dt=='Item'))

    def test_configured_group_includes_its_children_and_excludes_other_group_and_templates(self):
        self.group='Products'
        self.assertEqual(self.find('Prepared product 129')['items'][0]['item_code'],'P-129')
        self.assertEqual(self.find('RW Noodle')['items'][0]['item_code'],'ZZZ-NOODLE')
        for query in ('BROOM','DISABLED','TEMPLATE'):
            self.assertEqual(self.find(query)['items'],[])

    def test_exact_code_is_prioritized_when_many_names_also_match(self):
        self.add('Item','ZZZ',item_name='Exact code',item_group='Products',disabled=0,has_variants=0)
        for n in range(35):self.add('Item',f'A-{n:02}',item_name='ZZZ',item_group='Products',disabled=0,has_variants=0)
        rows=self.find('ZZZ')['items'];self.assertEqual(rows[0]['item_code'],'ZZZ');self.assertEqual(len(rows),25)
        self.assertEqual(sum(row['item_code']=='ZZZ' for row in rows),1)

    def test_wildcards_are_literal_and_long_search_is_rejected(self):
        self.assertEqual(self.find('_%')['items'][0]['item_code'],'LITERAL_%')
        with self.assertRaisesRegex(ValueError,'140'):self.find('x'*141)

    def test_revoked_item_read_or_restricted_item_name_returns_no_catalogue(self):
        self.meta['Item'].permissions=[];self.assertEqual(self.find('Noodle')['items'],[])
        self.meta['Item'].permissions=[Row(role='Inspection Role',read=1)]
        self.meta['Item'].get_field('item_name').permlevel=1
        self.assertEqual(self.find('Noodle')['items'],[])
        self.meta['Item'].get_field('item_name').permlevel=0
        self.native_item_fields={'name'}
        self.assertEqual(self.find('Noodle')['items'],[])

    def test_group_is_checked_again_on_new_collection_input_without_mutation(self):
        self.group='Products'
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):
            self.ns['_validate_item_group']({'lines':[{'item_code':'ZZZ-NOODLE'},{'item_code':'P-129'}]})
            with self.assertRaisesRegex(ValueError,'configured Old Customer Return Item Group'):
                self.ns['_validate_item_group']({'lines':[{'item_code':'BROOM'}]})
            self.group=''
            self.ns['_validate_item_group']({'lines':[{'item_code':'BROOM'}]})

    def test_invalid_saved_group_fails_closed(self):
        self.group='Deleted group'
        with self.assertRaisesRegex(ValueError,'valid Old Customer Return Item Group'):self.find('Noodle')

    def test_native_administrator_keeps_native_read_without_mirrored_role_rows(self):
        original=self.native_permission
        self.native_permission=lambda doctype,ptype='read',doc=None,user=None:True if (user or self.user)=='Administrator' else original(doctype,ptype,doc,user)
        self.set_user('Administrator')
        self.meta['Item'].permissions=[]
        result=self.ns['item_choices'](self.trip,'RW Noodle')
        self.assertEqual(result['items'][0]['item_code'],'ZZZ-NOODLE')

    def test_http_and_wrong_trip_cannot_invoke_private_catalogue(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):
            with self.assertRaises(PermissionError):self.ns['item_choices'](Row(name='OTHER',company='A'),'Noodle')
            self.f.local.request=object()
            with self.assertRaises(PermissionError):self.ns['item_choices'](self.trip,'Noodle')


if __name__=='__main__':unittest.main()
