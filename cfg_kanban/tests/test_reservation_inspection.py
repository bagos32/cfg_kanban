"""Reservation ownership, source visibility and controlled releases using real CFG metadata.

Native ERP transactions and kiosk acceptance remain site checks; these tests
execute the actual floor adapter and shared trace-cancellation mutation.
"""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ReservationInspectionTests(unittest.TestCase):
    def setUp(self):
        from cfg_kanban.tests.test_stock_activity import StockActivityTests
        self.base = StockActivityTests(); self.base.setUp(); self.addCleanup(self.base.doCleanups)
        self.h, self.f, self.Row = self.base.h, self.base.f, self.base.Row
        self.h.rows = {dt:{} for dt in ('CFG Process Certificate Run','CFG Certificate Input','CFG Certificate Output',
            'CFG Kanban Output Declaration','CFG Kanban WIP Bin Load','CFG Kanban Dispatch Allocation','CFG Kanban Delivery Allocation',
            'CFG Kanban Manifest Line','CFG Kanban Handling Unit Quantity Ledger')}; self.h.roles = ['Stock Manager', 'Manufacturing Manager']
        self.h.profile.update(kanban_role='Supervisor', can_override=1, allowed_operations=[], allowed_workstations=[])
        self.f.PermissionError = PermissionError
        self.f.throw = lambda message, *args: (_ for _ in ()).throw(ValueError(message))
        self.f.whitelist = lambda *a, **k: lambda fn: fn
        self.f.has_permission = lambda *a, **k: 'Stock Manager' in self.h.roles
        self.f._dict = self.Row
        utils = sys.modules['frappe.utils']; utils.cint=lambda v:int(v or 0)
        native_meta = self.f.get_meta
        def meta(dt):
            if dt == 'Stock Entry':
                return self.Row(permissions=[self.Row(role=role,permlevel=0,read=1,write=1) for role in ('Stock User','Stock Manager','Manufacturing Manager')],
                    get_field=lambda key:self.Row(fieldname=key,permlevel=self.h.levels.get((dt,key),0)))
            if dt == 'CFG Kanban Material Trace Line':
                doc=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_material_trace_line/cfg_kanban_material_trace_line.json').read_text())
                fields={r['fieldname']:self.Row(r,permlevel=self.h.levels.get((dt,r['fieldname']),r.get('permlevel',0))) for r in doc['fields']}
                return self.Row(permissions=[],get_field=fields.get)
            return native_meta(dt)
        self.f.get_meta=meta
        self.real_get_all = self.f.get_all
        def matches(row, filters):
            if not filters:return True
            for key, value in filters.items():
                got = row.get(key)
                if isinstance(value,(list,tuple)):
                    op,want=value
                    if op=='in' and got not in want:return False
                    if op=='>' and not (got is not None and got>want):return False
                    if op=='!=' and got==want:return False
                elif got!=value:return False
            return True
        def get_all(dt, filters=None, or_filters=None, fields=None, order_by=None, limit_page_length=0, **kw):
            folder=dt.lower().replace(' ','_')
            schema=ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')
            if fields and schema.exists():
                actual={f['fieldname'] for f in json.loads(schema.read_text())['fields']}|{'name','owner','creation','modified','modified_by','docstatus','parent','parenttype','parentfield','idx'}
                self.assertTrue(set(fields)<=actual, (dt,set(fields)-actual))
            self.h.queries.append((dt, copy.deepcopy(filters), fields))
            rows=[self.Row(copy.deepcopy(row)) for row in self.h.rows.get(dt,{}).values() if matches(row,filters)
                and (not or_filters or any(matches(row,{k:v}) for k,v in or_filters.items()))]
            if order_by:
                for part in reversed(order_by.split(',')):
                    key,*direction=part.strip().split();rows.sort(key=lambda r:str(r.get(key) or ''),reverse=direction==['desc'])
            if limit_page_length:rows=rows[:limit_page_length]
            return [self.Row({f:r.get(f) for f in fields}) for r in rows] if fields else rows
        self.f.get_all = get_all
        def get_doc(dt, name, **kw):
            row = self.h.rows[dt][name]
            value=self.Row(copy.deepcopy(row), doctype=dt)
            if dt == 'CFG Kanban Material Trace':
                value.lines=[copy.deepcopy(r) for r in self.h.rows.get('CFG Kanban Material Trace Line',{}).values() if r.parent==name]
            return value
        self.f.get_doc = get_doc
        self.f.db.get_value = self.value
        self.f.db.exists = lambda dt, filters:self.value(dt, filters)
        def sql(query, args=None, as_dict=False, **kw):
            if 'from `tabCFG Kanban Operation Material Draw`' in query:
                return [self.Row(copy.deepcopy(r)) for r in self.h.rows.get('CFG Kanban Operation Material Draw',{}).values() if r.material_run==args]
            if 'payload_json from `tabCFG Kanban Event`' in query:
                result=self.value('CFG Kanban Event',{'idempotency_key':args},'payload_json')
                return [(result,)] if result else []
            return []
        self.f.db.sql = sql
        self.auth=types.ModuleType('cfg_kanban.services.operator_auth')
        def require(token, action=None, touch_activity=True, **kw):
            if token!='TOKEN':raise PermissionError('Invalid terminal/browser session')
            if action=='override' and not self.h.profile.can_override:raise PermissionError('Override required')
            return self.h.profile,self.h.session
        self.auth.require_operator=require
        hidden=types.ModuleType('cfg_kanban.services.hidden_items');self.hidden=set();hidden.hidden_item_codes=lambda user:self.hidden
        trace=types.ModuleType('cfg_kanban.services.production_trace'); self.trace_service=trace
        trace._lock_stock_entry=lambda name:self.locks.append(name)
        trace._cancel_trace_line=lambda *a,**k:None
        cancellation=types.ModuleType('cfg_kanban.services.production_cancellation');cancellation.assert_cycle_not_under_cancellation=lambda name:None
        idem=types.ModuleType('cfg_kanban.services.idempotency');idem.canonical_key=lambda *v:json.dumps(v,sort_keys=True,default=str)
        events=types.ModuleType('cfg_kanban.services.events');self.events=[]
        def record(kind, **kw):
            self.events.append((kind,copy.deepcopy(kw)))
            if kw.get('idempotency_key'):self.add('CFG Kanban Event','EVENT'+str(len(self.events)),idempotency_key=kw['idempotency_key'],payload_json=json.dumps(kw['payload']))
        events.record=record
        self.locks=[]
        foundation=types.ModuleType('cfg_kanban.services.logistics_foundation')
        self.registered=set()
        def resolve_scan(value):
            for unit in self.h.rows.get('CFG Kanban Handling Unit',{}).values():
                if value in (unit.handling_unit_id,unit.get('opaque_token')):return dict(identity_type='Handling Unit',name=unit.name)
            return dict(identity_type='Registered Tag Identity',visible_code=value) if value in self.registered else None
        foundation.resolve_logistics_scan=resolve_scan
        self.modules={foundation.__name__:foundation,self.auth.__name__:self.auth, hidden.__name__:hidden, trace.__name__:trace,
            cancellation.__name__:cancellation, idem.__name__:idem, events.__name__:events,
            'cfg_kanban.services.stock_certificate_view':self.h.service}
        m=patch.dict(sys.modules,self.modules);m.start();self.addCleanup(m.stop)
        # `from cfg_kanban.services import ...` must select this test module too.
        import cfg_kanban.services as package
        p=patch.object(package,'production_trace',trace,create=True);p.start();self.addCleanup(p.stop)
        self.s=self.load('reservation_inspection')
        self.HU,self.DRAW,self.TRACE,self.LINE=self.s.HU,self.s.DRAW,self.s.TRACE,self.s.LINE
        self.add('Employee','EMP',status='Active')
        self.unit('BIN','HOLDING TANK 1',tag_kind='Reusable Container',current_qty=0,reserved_qty=0,available_qty=0)
        self.unit('H1','VCONT-f97225mrb3',current_qty=17,reserved_qty=10,available_qty=7,item_code='RAW')
        self.add('CFG Kanban Container Content','CONTENT',container_handling_unit='BIN',content_handling_unit='H1',state='Loaded')
        for i,wo in [(13,'WO2'),(15,'WO3')]:self.trace(i,wo)
        self.add('Work Order','WO3',company='CO')
        for n,qty in enumerate([1,1,3],1):
            self.add(self.s.CYCLE,'C'+str(n),company='CO',kanban_card='CARD'+str(n))
            self.add(self.s.CARD,'CARD'+str(n),active_cycle='C'+str(n),qr_code='QR'+str(n))
            self.add(self.s.MATERIAL_RUN,'RUN'+str(n),work_order='WO3',operation='Packing',workstation='WS',process_execution='EX')
            self.add(self.DRAW,'DRAW'+str(n),material_run='RUN'+str(n),work_order='WO3',job_card='JOB3',kanban_cycle='C'+str(n),
                source_handling_unit='H1',source_warehouse='F02',item_code='RAW',stock_uom='Kg',used_qty=qty,remaining_qty=0,
                material_trace=None,status='Used',operation='Packing',workstation='WS')
        self.cancel_real()

    def load(self, name):
        spec=importlib.util.spec_from_file_location('reservation_test_'+name,ROOT/'services'/(name+'.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

    def value(self, dt, name, fields='name', as_dict=False, **kw):
        rows=self.f.get_all(dt,name if isinstance(name,dict) else {'name':name})
        if not rows:return None
        row=rows[0]
        if isinstance(fields,list):return self.Row({k:row.get(k) for k in fields}) if as_dict else tuple(row.get(k) for k in fields)
        return row.get(fields)

    def add(self, dt, name, **kw):return self.h.add(dt,name,**kw)
    def unit(self,name,code,**kw):
        values=dict(handling_unit_id=code,tag_kind='Main Stock Tag',inventory_company='CO',item_code='RAW',stock_uom='Kg',
            current_warehouse='F02',current_qty=17,reserved_qty=10,available_qty=7)
        values.update(kw);return self.add(self.s.HU,name,**values)
    def trace(self, number, wo):
        self.add('Work Order',wo,company='CO')
        self.add('Stock Entry','SE'+str(number),company='CO',work_order=wo,docstatus=0,purpose='Material Consumption for Manufacture')
        self.add(self.s.TRACE,'T'+str(number),company='CO',stock_entry='SE'+str(number),work_order=wo,status='Draft',kanban_cycle=None)
        self.add(self.s.LINE,'L'+str(number),parent='T'+str(number),handling_unit='H1',qty=5,item_code='RAW',warehouse='F02',
            direction='Input',status='Reserved',stock_uom='Kg')
    def inspect(self, scan='BIN', **kw):return self.s.inspect(scan,'TOKEN',**kw)
    def preview(self, name='L13', scan='BIN'):return self.s.preview_release(scan,'Cancel Draft reservation',name,'TOKEN')
    def release(self, facts=None, **kw):
        facts=facts or self.preview();args=dict(scan_value='BIN',kind=facts['action'],name=facts['name'],reason='Unneeded draft allocation',
            event_token='stable',expected=facts['expected'],operator_session_token='TOKEN');args.update(kw);return self.s.release(**args)

    def cancel_real(self):
        """Execute the actual shared mutation while simulating only ERP persistence."""
        tree=ast.parse((ROOT/'services/production_trace.py').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_cancel_trace_line')
        protection=types.ModuleType('cfg_kanban.services.output_declarations');protection.protect_trace_line_cancel=lambda *a:None
        draw_module=types.ModuleType('cfg_kanban.services.operation_material_runs')
        def release_line(name):
            for row in self.h.rows.get(self.DRAW,{}).values():
                if row.material_trace_line==name:row.material_trace=None;row.material_trace_line=None
        draw_module.release_material_run_draft_line=release_line
        for module in [protection,draw_module]:
            p=patch.dict(sys.modules,{module.__name__:module});p.start();self.addCleanup(p.stop)
        def get_trace(stock, for_update=False):
            row=next(r for r in self.h.rows[self.TRACE].values() if r.stock_entry==stock)
            row.lines=[r for r in self.h.rows[self.LINE].values() if r.parent==row.name]
            row.save=lambda **kw:None
            return row
        def post(**values):
            unit=self.h.rows[self.HU][values['source_handling_unit']]
            unit.reserved_qty-=values['qty'];unit.available_qty=unit.current_qty-unit.reserved_qty
            return self.Row(name='UNRESERVE')
        env=dict(frappe=self.f,_assert_editable=lambda doc:None if doc.docstatus==0 else self.f.throw('Draft required'),
            _get_trace=get_trace,post_quantity_event=post,record=self.modules['cfg_kanban.services.events'].record,
            _trace_plan=lambda *a:{},_operator_audit=lambda actor:dict(operator=actor[0].employee))
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'production_trace.py','exec'),env)
        self.trace_service._cancel_trace_line=env['_cancel_trace_line']
        self.trace_service._get_trace=get_trace

    def test_current_bin_17_10_reserved_5_consume_pending_and_exact_owners(self):
        before=copy.deepcopy(self.h.rows);result=self.inspect()
        balance=result['balances'][0]
        self.assertEqual([balance[k] for k in ('posted_qty','reserved_qty','material_hold','consume_pending','after_quantity_holds')],[17,10,5,5,2])
        self.assertEqual(len(result['rows']),5);self.assertEqual(before,self.h.rows)
        self.assertEqual({r['stock_entry'] for r in result['rows'] if r['kind']=='Draft trace reservation'},{'SE13','SE15'})
        pending=[r for r in result['rows'] if r['kind']=='Consume Pending']
        self.assertEqual(sum(r['quantity'] for r in pending),5)
        self.assertTrue(all(r['work_order']=='WO3' and r['job_card']=='JOB3' and r['material_run'] for r in pending))
        self.assertTrue(all(r['action'] is None for r in pending))

    def test_two_exact_draft_releases_keep_recorded_use_and_erp_drafts_intact(self):
        self.release();self.release(self.preview('L15'),name='L15',event_token='second')
        balance=self.inspect()['balances'][0]
        self.assertEqual((balance['reserved_qty'],balance['consume_pending'],balance['after_quantity_holds']),(0,5,12))
        self.assertEqual([r.docstatus for r in self.h.rows['Stock Entry'].values()],[0,0])
        self.assertEqual([self.h.rows[self.DRAW]['DRAW'+str(n)].used_qty for n in range(1,4)],[1,1,3])
        self.assertEqual(self.h.rows[self.LINE]['L13'].reversal_ledger,'UNRESERVE')
        self.assertTrue(any(k=='Floor Reservation Released' and v['notes']=='Unneeded draft allocation' for k,v in self.events))

    def test_retry_same_release_is_idempotent_and_different_reason_rejected(self):
        facts=self.preview();self.release(facts);reserved=self.h.rows[self.HU]['H1'].reserved_qty
        self.assertTrue(self.release(facts)['duplicate']);self.assertEqual(self.h.rows[self.HU]['H1'].reserved_qty,reserved)
        with self.assertRaisesRegex(ValueError,'original'):self.release(facts,reason='Different')

    def test_stale_review_refuses_changed_qty_or_submitted_stock(self):
        facts=self.preview();self.h.rows[self.LINE]['L13'].qty=6
        with self.assertRaisesRegex(ValueError,'changed'):self.release(facts)
        self.h.rows[self.LINE]['L13'].qty=5;self.h.rows['Stock Entry']['SE13'].docstatus=1
        with self.assertRaisesRegex(ValueError,'changed'):self.release(facts)
        self.assertEqual(self.h.rows[self.HU]['H1'].reserved_qty,10)

    def test_native_and_mirrored_managers_both_work_without_assigning_native_roles(self):
        self.assertTrue(self.preview())
        self.h.roles=['CFG Kanban Terminal'];self.h.profile.erp_bridge_roles=[self.Row(erp_role='Stock Manager',company='CO')]
        self.add('Role','Stock Manager',disabled=0);self.add('CFG Kanban Permission Bridge','BRIDGE',company='CO',enabled=1)
        self.assertTrue(self.preview());self.assertEqual(self.h.roles,['CFG Kanban Terminal'])
        self.release();self.assertEqual(self.h.rows[self.HU]['H1'].reserved_qty,5)

    def test_disabled_expired_wrong_company_mirror_and_non_supervisor_cannot_release(self):
        facts=self.preview()
        self.h.roles=['Stock User'];self.h.profile.can_override=0
        with self.assertRaises(PermissionError):self.release(facts)
        self.h.profile.can_override=1;self.h.profile.kanban_role='Operator'
        with self.assertRaises(PermissionError):self.release(facts)
        self.h.profile.kanban_role='Supervisor';self.h.roles=['CFG Kanban Terminal']
        self.h.profile.erp_bridge_roles=[self.Row(erp_role='Stock Manager',company='OTHER')]
        self.add('Role','Stock Manager',disabled=0);self.add('CFG Kanban Permission Bridge','BRIDGE',company='OTHER',enabled=1)
        with self.assertRaises(PermissionError):self.release(facts)

    def test_readonly_stock_user_can_see_owners_but_cannot_release(self):
        self.h.roles=['Stock User','Manufacturing User'];self.h.profile.can_override=0
        result=self.inspect();self.assertEqual(result['total'],5);self.assertTrue(all(not r.get('action') for r in result['rows']))

    def test_other_company_and_changed_bin_fill_are_rejected(self):
        facts=self.preview();self.unit('OTHER','OTHER',inventory_company='OTHER')
        with self.assertRaises(PermissionError):self.inspect('OTHER')
        self.unit('NEW','NEW');self.h.rows['CFG Kanban Container Content']['CONTENT'].content_handling_unit='NEW'
        with self.assertRaises(PermissionError):self.release(facts)

    def test_current_card_reads_all_wo_operation_cycles_but_not_reused_card_history(self):
        self.add(self.s.CARD,'PROD',card_number='PC',active_cycle='CURRENT',operation='Packing',workstation='WS')
        self.add(self.s.CYCLE,'CURRENT',company='CO',work_order='WO3',kanban_card='PROD')
        result=self.inspect('PROD');self.assertEqual(result['subject']['work_order'],'WO3')
        self.assertEqual({r['name'] for r in result['rows']},{'DRAW1','DRAW2','DRAW3','L15'})
        self.assertNotIn('L13',{r['name'] for r in result['rows']})

    def test_staged_draw_does_not_double_count_trace_and_returned_pending_use_is_preserved(self):
        draw=self.h.rows[self.DRAW]['DRAW1'];draw.material_trace='T13';draw.material_trace_line='L13'
        result=self.inspect();self.assertEqual(result['balances'][0]['material_hold'],4)
        row=next(r for r in result['rows'] if r['name']=='DRAW1');self.assertFalse(row['counted'])
        self.release();self.assertEqual(self.inspect()['balances'][0]['material_hold'],5)
        self.assertEqual(draw.used_qty,1)

    def test_consume_pending_filter_and_standard_wip_source_genealogy(self):
        self.add(self.s.WIP,'WIP-1',company='CO',status='Consumption Pending ERP',reusable_bin='BIN',
            source_handling_unit='H1',item_code='RAW',stock_uom='Kg',source_warehouse='RAW STORE',wip_warehouse='WIP',
            work_order='WO3',job_card='JOB3',kanban_cycle='C1',operation='Packing',workstation='WS',
            consumed_qty=4,transfer_stock_entry='TRANSFER',consumption_stock_entry=None)
        result=self.inspect(view='Consume Pending');self.assertEqual(result['total'],4)
        load=next(r for r in result['rows'] if r['name']=='WIP-1')
        self.assertEqual((load['source'],load['warehouse'],load['wip_warehouse'],load['transfer_stock_entry']),('H1','RAW STORE','WIP','TRANSFER'))
        self.assertIsNone(load['action']);self.assertTrue(all(r['kind'].startswith('Consume Pending') for r in result['rows']))

    def test_field_level_read_filter_and_operation_limits(self):
        self.h.levels[(self.LINE,'qty')]=1;self.h.meta_cache.clear()
        self.assertTrue(all(r['kind']!='Draft trace reservation' for r in self.inspect()['rows']))
        self.h.profile.allowed_operations=[self.Row(operation='Other')]
        self.assertEqual(self.inspect()['rows'],[])

    def test_no_generic_release_for_used_draw_or_other_subject(self):
        with self.assertRaises(PermissionError):self.s.release('BIN','Consume Pending','DRAW1','Reason','token','x','TOKEN')
        with self.assertRaises(ValueError):self.release(reason='')
        with self.assertRaises(ValueError):self.release(scan_value='H1',name='BAD')

    def test_page_size_and_no_truncation_disguised_as_a_total(self):
        for i in range(20):self.trace(100+i,'WO3')
        first=self.inspect();second=self.inspect(page=1)
        self.assertEqual(len(first['rows']),8);self.assertTrue(first['has_next'])
        self.assertEqual(len(second['rows']),8);self.assertEqual(first['total'],25)
        self.assertFalse({r['key'] for r in first['rows']} & {r['key'] for r in second['rows']})

    def test_invalid_browser_credential_and_hidden_items_do_not_leak_details(self):
        with self.assertRaises(PermissionError):self.s.inspect('BIN','INVALID')
        facts=self.preview();self.hidden.add('RAW')
        result=self.inspect();self.assertEqual(result['rows'],[]);self.assertEqual(result['balances'],[])
        with self.assertRaises(PermissionError):self.release(facts)

    def unused_run_recovery(self):
        # Run the existing release/recovery bodies. Only persistence, lock SQL
        # and context lookup are simulated; the release arithmetic is unchanged.
        run=self.h.rows[self.s.MATERIAL_RUN]['RUN1']
        run.update(status='Progress Posted',kanban_cycle='C1',progress='PROGRESS',operation='Packing')
        run.db_set=lambda values:run.update(values)
        execution=self.Row(name='EX',kanban_cycle='C1',operation='Packing',workstation='WS',open_material_run=None)
        execution.db_set=lambda key,value:execution.update({key:value})
        self.add('CFG Kanban Process Execution','EX',operation='Packing',workstation='WS',kanban_cycle='C1')
        draw=self.h.rows[self.DRAW]['DRAW1'];draw.update(drawn_qty=3,used_qty=1,remaining_qty=2,released_qty=0,status='Carry Forward')
        other=self.unit('H2','OTHER-TAG',current_qty=10,reserved_qty=0,available_qty=10)
        self.add(self.DRAW,'EXTRA',material_run='RUN1',work_order='WO3',source_handling_unit=other.name,
            source_warehouse='F02',item_code='RAW',stock_uom='Kg',drawn_qty=4,used_qty=0,remaining_qty=4,released_qty=0,
            operation='Packing',workstation='WS',status='Open')
        module=types.ModuleType('cfg_kanban.services.material_run_recovery');module.RELEASE='Release unused';module.RECONSTRUCT='Reconstruct hopper'
        module._context=lambda name,token,lock=False:(run,execution,self.h.profile,self.h.session)
        module._draws=lambda run,lock=False:[r for r in self.h.rows[self.DRAW].values() if r.material_run==run.name and r.remaining_qty>0]
        self.f.db.set_value=lambda dt,name,values:self.h.rows[dt][name].update(values)
        env=dict(frappe=self.f,flt=lambda v:float(v or 0),now_datetime=lambda:'NOW',EPSILON=0.000001,
            RELEASE=module.RELEASE,RECONSTRUCT=module.RECONSTRUCT,math=__import__('math'),
            canonical_key=self.modules['cfg_kanban.services.idempotency'].canonical_key,
            record=self.modules['cfg_kanban.services.events'].record,_context=module._context,_draws=module._draws)
        tree=ast.parse((ROOT/'services/material_run_recovery.py').read_text())
        for name in ['_release','recover_material_run']:
            fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name);fn.decorator_list=[]
            exec(compile(ast.Module(body=[fn],type_ignores=[]),'material_run_recovery.py','exec'),env)
        module.recover_material_run=env['recover_material_run']
        sys.modules['cfg_kanban.services.operation_material_runs']._refresh_run_totals=lambda run:None
        m=patch.dict(sys.modules,{module.__name__:module});m.start();self.addCleanup(m.stop)
        return run,draw

    def test_unused_recovery_previews_whole_run_and_preserves_all_used_quantities(self):
        self.unused_run_recovery()
        facts=self.s.preview_release('BIN','Release unused Material Run','RUN1','TOKEN')
        self.assertEqual(sum(r['quantity'] for r in facts['affected']),6)
        self.assertEqual({r['source'] for r in facts['affected']},{'H1','H2'})
        result=self.release(facts,name='RUN1')
        self.assertEqual(result['released_qty'],6)
        self.assertEqual(self.h.rows[self.DRAW]['DRAW1'].used_qty,1)
        self.assertEqual(self.h.rows[self.DRAW]['DRAW1'].remaining_qty,0)
        self.assertEqual(self.h.rows[self.DRAW]['EXTRA'].remaining_qty,0)
        self.assertTrue(self.release(facts,name='RUN1')['duplicate'])

    def test_all_unused_sources_are_checked_before_broad_run_recovery(self):
        self.unused_run_recovery()
        self.h.rows[self.DRAW]['EXTRA'].operation='Other'
        self.h.profile.allowed_operations=[self.Row(operation='Packing')]
        with self.assertRaises(PermissionError):self.s.preview_release('BIN','Release unused Material Run','RUN1','TOKEN')
        self.assertEqual(self.h.rows[self.DRAW]['EXTRA'].remaining_qty,4)

    def test_submitted_trace_and_settled_draw_leave_the_pending_queue(self):
        draw=self.h.rows[self.DRAW]['DRAW1'];draw.material_trace='T13';draw.material_trace_line='L13'
        self.h.rows[self.TRACE]['T13'].status='Confirmed';self.h.rows[self.LINE]['L13'].status='Confirmed'
        self.h.rows['Stock Entry']['SE13'].docstatus=1
        result=self.inspect(view='Consume Pending')
        self.assertNotIn('DRAW1',{r['name'] for r in result['rows']})
        self.assertEqual(result['balances'][0]['material_hold'],4)

    def test_lack_of_draw_read_never_overstates_unencumbered_stock(self):
        self.h.roles=['Stock Manager']
        result=self.inspect();self.assertEqual(result['balances'][0]['after_quantity_holds'],2)
        self.assertEqual(result['balances'][0]['consume_pending'],5)
        self.assertTrue(all(r['kind']!='Consume Pending' for r in result['rows']))
        self.assertTrue(result['notices'])

    def test_optional_modules_actual_fields_and_child_permission_inheritance(self):
        for folder, fields in {
            'cfg_kanban_delivery_allocation':['state','delivery_session','handling_unit','allocated_qty'],
            'cfg_kanban_dispatch_allocation':['state','dispatch_plan','source_company'],
            'cfg_kanban_wip_bin_load':['consumed_qty','source_handling_unit','source_warehouse','transfer_stock_entry'],
            'cfg_kanban_material_trace_line':['qty','handling_unit','parent']}.items():
            doc=json.loads((ROOT/'cfg_kanban/doctype'/folder/(folder+'.json')).read_text())
            actual={r['fieldname'] for r in doc['fields']}|{'parent'}
            self.assertTrue(set(fields)<=actual)
        result=self.inspect();self.assertTrue(any(r['kind']=='Draft trace reservation' for r in result['rows']))

    def test_printed_bin_code_and_uuid_share_exact_current_contents(self):
        self.h.rows[self.HU]['BIN'].opaque_token='UUID-BIN'
        self.assertEqual(self.inspect('HOLDING TANK 1')['balances'],self.inspect('UUID-BIN')['balances'])

    def test_pending_tag_is_readonly_without_activating_stock_or_claiming_erp_quantity(self):
        self.registered.add('103-PENDING')
        self.add(self.s.RUN,'CERT',company='CO',item_code='BAGS',stock_uom='Nos',kanban_cycle='CERT-CYCLE')
        self.add(self.s.OUTPUT,'GROUP',company='CO',tag_code='103-PENDING',certificate_process_run='CERT',status='Pending',good_qty=10)
        before=copy.deepcopy(self.h.rows);result=self.inspect('103-PENDING')
        self.assertEqual(before,self.h.rows);self.assertEqual(result['balances'],[])
        self.assertEqual(result['rows'][0]['certificate_run'],'CERT')
        self.assertEqual(result['rows'][0]['stock_uom'],'Nos');self.assertIsNone(result['rows'][0]['action'])

    def test_pending_declaration_keeps_exact_work_order_progress_and_draft_receipt(self):
        self.registered.add('103-PENDING')
        self.add('CFG Kanban Output Declaration','OUT',company='CO',tag_code='103-PENDING',status='Bound to Draft',
            qty=75,item_code='FG',stock_uom='Nos',warehouse='F02',work_order='WO3',source_progress='PROGRESS',stock_entry='MFG-DRAFT')
        result=self.inspect('103-PENDING');row=result['rows'][0]
        self.assertEqual((row['work_order'],row['source_progress'],row['stock_entry']),('WO3','PROGRESS','MFG-DRAFT'))
        self.assertEqual(row['kind'],'Pending production output');self.assertEqual(result['balances'],[])

    def test_posted_draw_history_does_not_exhaust_the_pending_query_limit(self):
        for i in range(1005):self.add(self.DRAW,'OLD'+str(i),source_handling_unit='H1',work_order='WO3',status='Bound to ERP',remaining_qty=0,used_qty=1)
        self.assertEqual(self.inspect()['total'],5)

    def test_item_and_warehouse_user_restrictions_apply_to_mirrored_release(self):
        facts=self.preview()
        original=self.f.permissions.get_user_permissions
        self.f.permissions.get_user_permissions=lambda user:dict(original(user),Warehouse=['OTHER WAREHOUSE'])
        with self.assertRaisesRegex(PermissionError,'User Permissions'):self.release(facts)
        self.assertEqual(self.h.rows[self.HU]['H1'].reserved_qty,10)

    def test_disabled_and_expired_mirror_assignments_cannot_read_or_release(self):
        facts=self.preview();self.h.roles=['CFG Kanban Terminal']
        self.h.profile.erp_bridge_roles=[self.Row(erp_role='Stock Manager',company='CO',effective_until='2020-01-01')]
        self.add('Role','Stock Manager',disabled=0);self.add('CFG Kanban Permission Bridge','BRIDGE',company='CO',enabled=1)
        with self.assertRaises(PermissionError):self.release(facts)
        self.h.profile.erp_bridge_roles[0].effective_until=None;self.h.rows['Role']['Stock Manager'].disabled=1
        with self.assertRaises(PermissionError):self.release(facts)

    def test_confirmed_retry_remains_readable_after_original_bin_is_reused(self):
        facts=self.preview();self.release(facts)
        self.unit('NEW-FILL','NEW-FILL');self.h.rows['CFG Kanban Container Content']['CONTENT'].content_handling_unit='NEW-FILL'
        before=self.h.rows[self.HU]['H1'].reserved_qty
        self.assertTrue(self.release(facts)['duplicate'])
        self.assertEqual(self.h.rows[self.HU]['H1'].reserved_qty,before)

    def test_locked_trace_refreshes_current_children_before_saving_another_line(self):
        tree=ast.parse((ROOT/'services/production_trace.py').read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_get_trace')
        env=dict(frappe=self.f);exec(compile(ast.Module(body=[fn],type_ignores=[]),'production_trace.py','exec'),env)
        trace=self.Row(name='T13',status='Draft',stock_entry='SE13',lines=[self.Row(name='OLD',status='Reserved')])
        trace.set=lambda key,rows:trace.update({key:rows})
        calls=[]
        def doc(dt,name,**kw):calls.append(kw);return trace
        def sql(query,name,as_dict=False):
            self.assertTrue(query.endswith('for update'));self.assertEqual(name,'T13')
            return [self.Row(name='CURRENT',status='Cancelled')]
        with patch.object(self.f,'get_doc',doc),patch.dict(self.f.db,{'sql':sql}):
            result=env['_get_trace']('SE13',for_update=True)
        self.assertEqual(calls,[{'for_update':True}]);self.assertEqual(result.lines[0].status,'Cancelled')


if __name__ == '__main__': unittest.main()
