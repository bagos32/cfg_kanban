"""Real Driver bridge/route functions, offline native permission and queue adapters.

No site, stock, maps, private bucket or printer is connected. Native Frappe SQL
concurrency and framework hook execution remain a development-site acceptance.
"""
import base64
import copy
import datetime
import hashlib
import json
import math
import sys
import types
import unittest
from unittest.mock import patch
from cfg_kanban.tests.test_permission_bridge import BridgeFixture, Row, Record, NOW, load_module, load_functions
from cfg_kanban.services import driver_bridge_policy as policy
from cfg_kanban.services import permission_bridge_model as model

GET='cfg_kanban.services.driver_routes.get_driver_trip'
POST='cfg_kanban.services.driver_route_actions.perform_driver_action'
RECONCILE='cfg_kanban.services.driver_route_actions.reconcile_driver_action'


class DriverFixture(BridgeFixture):
    def setUp(self):
        super().setUp()
        self.f.ValidationError=ValueError;self.f.UniqueValidationError=RuntimeError
        self.f.parse_json=lambda value:json.loads(value) if isinstance(value,str) else value
        self.f.db.sql=self.sql;self.f.db.escape=lambda value:"'"+str(value).replace("'","''")+"'"
        self.f.get_all=self.get_all;self.f.get_list=self.get_list
        cache={};self.cache=cache
        self.f.cache=Row(set_value=lambda key,value,**kw:cache.update({key:copy.deepcopy(value)}),get_value=lambda key:cache.get(key))
        patcher=patch.object(Record,'is_new',lambda row:not row.fixture.exists(row.doctype,row.name),create=True);patcher.start();self.addCleanup(patcher.stop)
        password=types.ModuleType('frappe.utils.password')
        password.encrypt=lambda value:'ciphertext:'+base64.b64encode(value.encode()).decode()
        password.decrypt=lambda value:base64.b64decode(value.split(':',1)[1]).decode()
        patcher=patch.dict(sys.modules,{'frappe.utils.password':password});patcher.start();self.addCleanup(patcher.stop)
        names=['cfg_kanban.services.driver_bridge_permissions','cfg_kanban.services.driver_bridge']
        originals={name:sys.modules.get(name) for name in names}
        def restore():
            for name,module in originals.items():
                if module is None:sys.modules.pop(name,None)
                else:sys.modules[name]=module
        self.addCleanup(restore)
        self.p=load_module(names[0],'services/driver_bridge_permissions.py')
        self.d=load_module(names[1],'services/driver_bridge.py')
        import cfg_kanban.services as package
        for module in (self.p,self.d):
            patcher=patch.object(package,module.__name__.rsplit('.',1)[-1],module,create=True);patcher.start();self.addCleanup(patcher.stop)
        self.setup.allow_driver_routes=1
        rights=[Row(role='Inspection Role',read=1,create=1,write=1,submit=1,print=1)]
        for doctype in policy.READ_TYPES:
            self.metadata(doctype,[],copy.deepcopy(rights));self.add('DocType',doctype)
        for name in ('trip_title','company','driver','assistant_drivers','trip_date','expected_return_date','vehicle_warehouse','state','stops','orders','dispatch_plans'):
            self.meta[policy.TRIP].fields.append(Row(fieldname=name,fieldtype='Data',permlevel=0))
        self.meta[policy.TRIP].permissions.append(Row(role='Kanban Terminal',read=1))
        self.add('Company','A');self.add('Company','B')
        self.add('Customer','CUSTOMER',customer_name='Customer One')
        self.profile.update(kanban_role='Operator',view_all_responsibilities=0,can_complete=1,can_override=0,
            responsibilities=[Row(responsibility='Customer Delivery')])
        self.stop=self.add('CFG Kanban Delivery Trip Stop','STOP',stop_key='S1',delivery_sequence=1,
            stop_purpose='Visit Only',customer='CUSTOMER',site_name='Customer One',customer_scan_point=None,
            driver_completed_on=None,stop_cancelled_by=None,customer_address=None)
        self.trip=self.add(policy.TRIP,'TRIP',trip_title='Test Trip',company='A',driver='EMP',state='Planned',owner='office@example.com',
            assistant_drivers=[],stops=[self.stop],orders=[],dispatch_plans=[],route_template=None,
            trip_date='2026-12-04',expected_return_date=None,vehicle_warehouse=None,driver_route_state='Not Started',
            driver_route_revision=0,driver_route_snapshot_json=None,planning_revision=1,team_revision=1)
        self.events={}
        view_ns=load_functions('services/driver_routes.py',dict(frappe=self.f,math=math,cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),
            now_datetime=lambda:NOW,require_operator=self.require_operator,public_operator=self.public_operator))
        view_ns['_delivery']=lambda:Row(_require_customer_delivery=self.require_delivery)
        view_ns['_trip_returns']=lambda name:[]
        self.views=Row(**view_ns)
        action_ns=load_functions('services/driver_route_actions.py',dict(frappe=self.f,json=json,cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),
            get_datetime=lambda v:datetime.datetime.fromisoformat(str(v)),now_datetime=lambda:NOW,
            require_operator=self.require_operator,canonical_key=lambda *v:model.fingerprint(v),record=self.record))
        action_ns['_views']=lambda:self.views
        action_ns['_core']=lambda trip:'SCOPE'
        action_ns['_delivery']=lambda:Row(_require_customer_delivery=self.require_delivery)
        action_ns['_documents']=lambda:Row(schedule_delivery=lambda *a:None,schedule_return=lambda *a:None,pending_names=lambda *a:[])
        self.actions=Row(**action_ns)
        self.functions={GET:self.views.get_driver_trip,POST:self.actions.perform_driver_action,RECONCILE:self.actions.reconcile_driver_action}
        self.f.get_attr=lambda name:self.functions[name]
        view_module=types.ModuleType('cfg_kanban.services.driver_routes');view_module.__dict__.update(self.views)
        action_module=types.ModuleType('cfg_kanban.services.driver_route_actions');action_module.__dict__.update(self.actions)
        self.auth.terminal_user_allowed=lambda user:'Kanban Terminal' in self.roles.get(user,[])
        self.auth.ACTION_FLAGS.update(start='can_start',complete='can_complete',override='can_override')
        self.auth.require_operator=self.require_operator;self.auth.public_operator=self.public_operator
        patcher=patch.dict(sys.modules,{view_module.__name__:view_module,action_module.__name__:action_module});patcher.start();self.addCleanup(patcher.stop)
        for key,module in [('driver_routes',view_module),('driver_route_actions',action_module)]:
            patcher=patch.object(package,key,module,create=True);patcher.start();self.addCleanup(patcher.stop)
        self.native_permission=self.has_permission
        self.has_permission=self.native_has_permission
        self.f.has_permission=self.native_has_permission
        import traceback
        self.f.get_traceback=traceback.format_exc
        self.addCleanup(lambda:self.assertIsNone(policy.ACTOR.get()))
        self.commit()

    def native_has_permission(self,doctype,ptype='read',doc=None,user=None,**kwargs):
        if isinstance(doc,str):doc=self.get_doc(doctype,doc)
        if not self.native_permission(doctype,ptype,doc,user):return False
        if doctype==policy.TRIP and (user or self.user)=='terminal@example.com':
            # Native strict Employee User Permissions reject the optional blank audit Link.
            if doc and any(not r.get('stop_cancelled_by') for r in doc.stops):return False
        if doc and self.p.has_permission(doc,user,ptype) is False:return False
        return True
    def require_delivery(self,profile):
        if not any(r.responsibility=='Customer Delivery' for r in profile.responsibilities):raise PermissionError('Customer Delivery required')
    def require_operator(self,token,action=None,**kwargs):
        if policy.ACTOR.get():return self.d.worker_operator(token,action=action,**kwargs)
        if token!='TOKEN' or self.user!='terminal@example.com' or not self.session.active:raise PermissionError('Operator session is not active')
        if action and not self.profile.get(self.auth.ACTION_FLAGS.get(action) or ('can_'+action)):raise PermissionError('Action flag required')
        return self.profile,self.session
    def public_operator(self,profile,session):return dict(employee=profile.employee,employee_name='Driver',kanban_role=profile.kanban_role)
    def matches(self,doc,filters):
        for key,value in (filters or {}).items():
            if isinstance(value,(list,tuple)):
                op,expected=value
                if op=='in' and doc.get(key) not in expected:return False
                if op=='not in' and doc.get(key) in expected:return False
            elif doc.get(key)!=value:return False
        return True
    def get_all(self,doctype,filters=None,fields=None,pluck=None,or_filters=None,**kw):
        rows=[row for row in self.data.get(doctype,{}).values() if self.matches(row,filters)]
        if or_filters:rows=[row for row in rows if any(self.matches(row,{k:v}) for k,v in or_filters.items())]
        return [row.get(pluck) for row in rows] if pluck else rows
    def get_list(self,doctype,**kwargs):
        rows=self.get_all(doctype,**kwargs)
        return [r for r in rows if self.native_has_permission(doctype,doc=r)]
    def sql(self,query,values=None,**kwargs):
        if 'tabCFG Kanban Event' in query:
            event=self.events.get(values[0]);return [Row(payload_json=json.dumps(event))] if event else []
        return []
    def record(self,event,**kwargs):self.events[kwargs.get('idempotency_key')]=kwargs.get('payload')
    def submit(self,method=GET,arguments=None,token='request-identity-12345'):
        args=dict(arguments or {},trip_name='TRIP',operator_session_token='TOKEN')
        result=self.d.dispatch(method,args,'TOKEN',token);self.commit();return result
    def job_row(self,job):return self.d._read_meta(job['job_name']) if job['job_name'].startswith('DRB-') else self.data[policy.JOB][job['job_name']]
    def save_job(self,row):
        if row.name.startswith('DRB-'):self.cache[self.d._meta_key(row.name)]=dict(row)
        else:self.data[policy.JOB][row.name]=row
        self.commit()
    def execute_driver(self,job):return self.d.execute_job(job['job_name'])
    def result(self,job):return self.d.result(job['job_name'],'TOKEN')
    def request(self,action='Start Route',**kw):
        result=dict(action=action,event_token='EVENT-1',expected_revision=self.trip.driver_route_revision,
            scope_hash='SCOPE',stop_key='S1' if action=='Complete Stop' else None,dispatch_plan=None,payload={})
        result.update(kw);return result


class TestDriverPrintAudit(DriverFixture):
    """Actual segment and event functions through the queued private worker."""
    def setUp(self):
        super().setUp()
        self.metadata('CFG Kanban Event',[],[Row(role='Inspection Role',read=1)])
        self.trip.modified='TRIP-V1'
        self.print_job=self.add('CFG Kanban Mobile Print Job','PRINT',company='A',delivery_trip='TRIP',
            operator='EMP',document_type=policy.TRIP,document_name='TRIP',status='Prepared',
            stop_key=None,copies=1,source_modified='TRIP-V1',format_version='FORMAT',render_hash='HTML',
            print_format='CUSTOM',segments_json=None)
        record=load_functions('services/events.py',dict(frappe=self.f,json=json,now_datetime=lambda:NOW))['record']
        self.audit=record
        ns=load_functions('services/mobile_printing.py',dict(frappe=self.f,math=math,json=json,hashlib=hashlib,
            cint=lambda v:int(v or 0),flt=lambda v:float(v or 0),now_datetime=lambda:NOW,
            canonical_key=lambda *v:model.fingerprint(v),record=record))
        ns['get_profile']=lambda company:Row(company=company)
        ns['_catalog']=lambda *args:[dict(doctype=policy.TRIP,name='TRIP')]
        ns['_render']=lambda *args:('<html>Test stock list</html>','FORMAT','HTML')
        module=types.ModuleType('cfg_kanban.services.mobile_printing');module.__dict__.update(ns)
        invoicing=types.ModuleType('cfg_kanban.services.mobile_invoicing')
        import cfg_kanban.services as package
        for value in (module,invoicing):
            p=patch.dict(sys.modules,{value.__name__:value});p.start();self.addCleanup(p.stop)
            p=patch.object(package,value.__name__.rsplit('.',1)[-1],value,create=True);p.start();self.addCleanup(p.stop)
        self.commit()

    def print_request(self):
        return self.request('Record Print Segment',payload=dict(print_job='PRINT',page=1,
            frame_hashes=['a'*64],outcome='Awaiting Confirmation'))

    def test_checked_segment_and_audit_succeed_without_event_create_and_retry_once(self):
        for user in ('terminal@example.com','private@example.com'):
            self.assertFalse(self.f.has_permission('CFG Kanban Event','create',user=user))
        with self.assertRaises(PermissionError):self.audit('Arbitrary Event',system_generated=False)
        request=self.print_request();job=self.submit(POST,request);self.execute_driver(job)
        result=self.result(job);self.assertEqual(result['state'],'Completed',self.job_row(job).get('private_error'))
        self.assertEqual(result['value']['result']['outcome'],'Awaiting Confirmation')
        self.assertEqual(self.print_job.status,'Awaiting Confirmation');self.assertFalse(self.print_job.confirmed_on)
        event=next(iter(self.data['CFG Kanban Event'].values()))
        self.assertEqual((event.user,event.operator,event.operator_session),('terminal@example.com','EMP','SESSION'))
        self.assertEqual((event.reference_doctype,event.reference_name),(self.print_job.doctype,'PRINT'))
        self.assertFalse(event.system_generated)
        self.execute_driver(job)
        again=self.submit(POST,request);self.assertEqual(again['job_name'],job['job_name'])
        self.assertEqual(len(self.data['CFG Kanban Event']),1)
        self.assertEqual(json.loads(self.print_job.segments_json)['pages']['1']['attempts'],1)
        self.assertEqual(len(self.data[self.print_job.doctype]),1)
        for doctype in ('CFG Kanban Movement Manifest','Stock Entry','Delivery Note','Stock Ledger Entry'):
            self.assertFalse(self.data.get(doctype))
        with self.assertRaises(PermissionError):self.audit('Still Arbitrary',system_generated=False)

    def test_revoked_print_job_write_prevents_audit_append(self):
        job=self.submit(POST,self.print_request())
        self.meta[self.print_job.doctype].permissions[0].write=0
        self.execute_driver(job);self.assertEqual(self.job_row(job).state,'Denied')
        with self.assertRaises(PermissionError):self.result(job)
        self.assertEqual(self.print_job.status,'Prepared');self.assertFalse(self.data.get('CFG Kanban Event'))

    def test_audit_storage_failure_rolls_back_segment_and_keeps_request_for_reconciliation(self):
        original=Record.insert
        def insert(doc,**kwargs):
            if doc.doctype=='CFG Kanban Event':raise RuntimeError('Synthetic audit storage unavailable')
            return original(doc,**kwargs)
        with patch.object(Record,'insert',insert):
            job=self.submit(POST,self.print_request());self.execute_driver(job)
        self.assertEqual(self.result(job)['state'],'Needs Reconciliation')
        saved=self.data[self.print_job.doctype]['PRINT']
        self.assertEqual(saved.status,'Prepared');self.assertIsNone(saved.segments_json)
        self.assertFalse(self.data.get('CFG Kanban Event'));self.assertFalse(self.events)


class TestDriverBridge(DriverFixture):
    def test_blank_cancelled_by_denies_native_but_assigned_bridge_can_open_real_route(self):
        with self.assertRaises(PermissionError):self.trip.check_permission('read')
        job=self.submit();self.assertNotIn(self.d._cache_key(job['job_name']),self.cache);self.execute_driver(job)
        result=self.result(job);self.assertEqual(result['state'],'Completed')
        self.assertEqual(result['value']['trip']['name'],'TRIP');self.assertEqual(result['value']['stops'][0]['customer'],'CUSTOMER')
        self.assertEqual(self.user,'terminal@example.com')
        with self.assertRaises(PermissionError):self.trip.check_permission('read')
    def test_assistant_opens_the_same_trip_without_employee_user_permission(self):
        self.trip.driver='LEAD';self.trip.assistant_drivers=[Row(employee='EMP')]
        job=self.submit();self.execute_driver(job)
        self.assertEqual(self.result(job)['value']['trip']['driver'],'LEAD')
    def test_driver_role_scope_is_customer_delivery_not_display_role_name(self):
        self.profile.erp_bridge_roles[0].responsibility='Logistic / Driver'
        with self.assertRaises(PermissionError):self.submit()
        self.assertFalse(self.queued)
        self.profile.erp_bridge_roles[0].responsibility='Customer Delivery'
        self.assertEqual([row['name'] for row in self.d.list_trips(self.profile,self.session)['trips']],['TRIP'])
        job=self.submit();self.execute_driver(job)
        self.assertEqual(self.result(job)['value']['trip']['name'],'TRIP')
        self.assertEqual(self.roles,self.initial_roles)

    def test_unassigned_driver_cannot_queue_or_list_trip(self):
        self.trip.driver='OTHER'
        with self.assertRaises(PermissionError):self.submit()
        self.assertEqual(self.d.list_trips(self.profile,self.session)['trips'],[])
        self.assertFalse(self.queued)
    def test_assignment_filtered_listing_works_despite_blank_native_audit_link(self):
        result=self.d.list_trips(self.profile,self.session)
        self.assertEqual([r['name'] for r in result['trips']],['TRIP'])
        self.assertEqual(result['operator']['employee'],'EMP')
    def test_revocation_before_execution_prevents_read_and_action(self):
        job=self.submit(POST,self.request());self.trip.driver='OTHER';self.commit()
        self.assertEqual(self.execute_driver(job)['state'],'Denied');self.assertFalse(self.events)
        with self.assertRaises(PermissionError):self.result(job)
    def test_result_revoked_after_replacement_even_if_browser_has_old_job(self):
        job=self.submit();self.execute_driver(job);self.trip.driver='OTHER';self.commit()
        with self.assertRaises(PermissionError):self.result(job)
    def test_assistant_removal_revokes_the_next_result_request(self):
        self.trip.driver='LEAD';self.trip.assistant_drivers=[Row(employee='EMP')]
        job=self.submit();self.execute_driver(job);self.trip.assistant_drivers=[];self.commit()
        with self.assertRaises(PermissionError):self.result(job)
    def test_company_permissions_and_bridge_assignments_are_both_required(self):
        self.company_permissions=[dict(doc='B',applicable_for=policy.TRIP)]
        with self.assertRaises(PermissionError):self.submit()
        self.company_permissions=[];self.profile.erp_bridge_roles[0].company='B'
        with self.assertRaises(PermissionError):self.submit()
    def test_role_without_trip_read_does_not_gain_it_from_executor(self):
        self.meta[policy.TRIP].permissions[0].read=0
        with self.assertRaises(PermissionError):self.submit()
    def test_read_only_role_cannot_start_route(self):
        self.meta[policy.TRIP].permissions[0].write=0
        with self.assertRaises(PermissionError):self.submit(POST,self.request())
        self.assertFalse(self.queued)
    def test_actual_start_route_is_recorded_once_and_retry_never_starts_again(self):
        request=self.request();job=self.submit(POST,request);self.execute_driver(job);self.execute_driver(job)
        self.assertEqual(self.result(job)['value']['status'],'Recorded');self.assertEqual(len(self.events),1)
        self.assertEqual(self.data[policy.TRIP]['TRIP'].driver_route_state,'In Progress')
        again=self.submit(POST,request,token='request-identity-12345')
        self.assertEqual(again['job_name'],job['job_name']);self.assertEqual(len(self.events),1)
    def test_native_posting_validation_rolls_back_and_retains_private_diagnostic(self):
        def fail(trip_name,operator_session_token):
            self.data[policy.TRIP][trip_name].driver_route_state='CHANGED'
            raise ValueError('private cost 991234')
        self.functions[GET]=fail
        job=self.submit();self.assertEqual(self.execute_driver(job)['state'],'Failed')
        self.assertEqual(self.data[policy.TRIP]['TRIP'].driver_route_state,'Not Started')
        result=self.result(job);self.assertNotIn('991234',json.dumps(result))
    def test_role_revocation_and_source_permission_changes_fence_queued_job(self):
        job=self.submit();self.meta[policy.TRIP].permissions[0].read=0
        self.assertEqual(self.execute_driver(job)['state'],'Denied');self.assertNotIn(self.d._cache_key(job['job_name']),self.cache)
    def test_tampered_payload_never_runs(self):
        job=self.submit();row=self.job_row(job);row.request_hash='bad';self.save_job(row)
        self.assertEqual(self.execute_driver(job)['state'],'Denied');self.assertNotIn(self.d._cache_key(job['job_name']),self.cache)
    def test_other_api_or_extra_payload_is_rejected_before_queue(self):
        with self.assertRaises(PermissionError):self.submit('frappe.client.get_list')
        with self.assertRaises(PermissionError):self.submit(arguments=dict(arbitrary_company='B'))
        self.assertFalse(self.queued)
    def test_worker_never_runs_under_http_or_leaves_execution_identity_active(self):
        job=self.submit();self.f.local.request=object()
        with self.assertRaises(PermissionError):self.execute_driver(job)
        self.assertEqual(self.user,'terminal@example.com');self.assertIsNone(policy.ACTOR.get())
    def test_no_raw_qr_token_in_job_or_queue_and_native_roles_unchanged(self):
        job=self.submit();row=self.job_row(job)
        self.assertNotIn('TOKEN',row.encrypted_request)
        self.assertEqual(set(self.queued[0][1]),{'queue','enqueue_after_commit','job_name','bridge_job'})
        self.assertEqual(self.roles,self.initial_roles)
    def test_permissions_hooks_never_grant_or_filter_native_erp_requests(self):
        self.assertIsNone(self.p.has_permission(self.trip,ptype='read'))
        self.assertIsNone(self.p.query_conditions(policy.TRIP));self.p.validate_write(self.trip)
    def test_privileged_direct_context_is_rejected_inside_http(self):
        actor=self.d._actor(self.trip,self.profile,self.session);self.f.local.request=object()
        with self.assertRaises(PermissionError),self.d._private(actor):pass
    def test_field_permission_levels_are_enforced_on_trip_projection(self):
        self.meta[policy.TRIP].get_field('driver').permlevel=1
        with self.assertRaises(PermissionError):self.submit()
    def test_current_company_restrictions_apply_to_secondary_doctypes(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        self.company_permissions=[dict(doc='B',applicable_for='Delivery Note')]
        with self.assertRaises(PermissionError):self.p.require(actor,'Delivery Note','read')
    def test_private_reader_cannot_open_another_trip_company_or_plan(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        for doc in (Record(self,doctype=policy.TRIP,name='OTHER',company='A'),Record(self,doctype='Delivery Note',name='DN',company='B'),Record(self,doctype='CFG Kanban Dispatch Plan',name='OUTSIDE',company='A')):
            with self.assertRaises(PermissionError):self.p.assert_record(actor,doc)
    def test_running_job_is_uncertain_and_not_reexecuted(self):
        job=self.submit(POST,self.request());row=self.job_row(job);row.state='Running';self.save_job(row)
        self.assertEqual(self.execute_driver(job)['state'],'Needs Reconciliation');self.assertNotIn(self.d._cache_key(job['job_name']),self.cache)


class TestDriverBridgeBoundaries(DriverFixture):
    def test_read_receipts_are_ephemeral_and_create_no_sql_bridge_job(self):
        job=self.submit();self.execute_driver(job)
        self.assertTrue(job['job_name'].startswith('DRB-'))
        self.assertFalse(self.data.get(policy.JOB))
        self.assertFalse(self.events)

    def test_read_role_context_cannot_create_a_business_document(self):
        actor=self.d._actor(self.trip,self.profile,self.session);actor['read_only']=True
        target=Record(self,doctype='Delivery Note',company='A',customer='CUSTOMER',name=None)
        with self.d._private(actor),self.assertRaises(PermissionError):self.p.validate_write(target,'before_insert')

    def test_assistant_cannot_add_another_assistant_even_with_trip_write(self):
        self.trip.driver='LEAD';self.trip.assistant_drivers=[Row(employee='EMP')]
        with self.assertRaises(PermissionError):self.submit(POST,self.request('Add Assistant',payload={'employee':'HELP'}))
        self.assertFalse(self.queued)

    def test_flags_are_rechecked_in_the_private_worker(self):
        job=self.submit(POST,self.request());self.profile.can_start=0;self.commit()
        self.assertEqual(self.execute_driver(job)['state'],'Denied');self.assertFalse(self.events)

    def test_terminal_base_role_revocation_is_not_replaced_by_mirrored_roles(self):
        job=self.submit();self.roles['terminal@example.com']=['All','Desk User'];self.initial_roles=copy.deepcopy(self.roles)
        self.assertEqual(self.execute_driver(job)['state'],'Denied')

    def test_native_execution_user_rights_are_still_an_upper_bound(self):
        self.meta[policy.TRIP].permissions.append(Row(role='Mirror Only',read=1,write=1))
        self.add('Role','Mirror Only',disabled=0);self.profile.erp_bridge_roles=[Row(erp_role='Mirror Only',company='A')]
        self.meta[policy.TRIP].permissions[0].read=0
        self.meta['Company'].permissions.append(Row(role='Mirror Only',read=1))
        job=self.submit();self.assertEqual(self.execute_driver(job)['state'],'Denied')

    def test_returned_document_dict_hides_a_new_confidential_field(self):
        self.meta['CFG Kanban Delivery Proof'].fields.append(Row(fieldname='secret_cost',permlevel=1))
        actor=self.d._actor(self.trip,self.profile,self.session)
        result=self.d._safe_result(actor,dict(doctype='CFG Kanban Delivery Proof',name='P',selling_company='A',customer='CUSTOMER',secret_cost='991234',state='Draft'))
        self.assertNotIn('secret_cost',result);self.assertEqual(result['state'],'Draft')

    def test_read_only_mirror_cannot_see_an_enabled_start_action(self):
        self.meta[policy.TRIP].permissions[0].write=0
        actor=self.d._actor(self.trip,self.profile,self.session)
        result=self.d._safe_result(actor,dict(trip_name='TRIP',next_step='Start Route',can_start=True,can_complete=True))
        self.assertEqual(result['next_step'],'Blocked');self.assertFalse(result['can_start'])

    def test_new_valid_session_can_read_original_result_after_qr_renewal(self):
        job=self.submit();self.execute_driver(job)
        self.session.active=0
        self.session=self.add('CFG Kanban Operator Session','RENEWED',employee='EMP',active=1,operator_profile='OP',terminal_user='terminal@example.com',expires_on=NOW+datetime.timedelta(hours=1))
        self.assertEqual(self.result(job)['state'],'Completed')

    def test_expired_or_cancelled_original_session_prevents_queued_action(self):
        job=self.submit(POST,self.request());self.session.active=0;self.commit()
        self.assertEqual(self.execute_driver(job)['state'],'Denied');self.assertFalse(self.events)

    def test_configured_role_allows_two_companies_without_cross_trip_access(self):
        self.profile.erp_bridge_roles.append(Row(erp_role='Inspection Role',company='B'))
        self.add(self.bridge.BRIDGE,'B-BRIDGE',company='B',enabled=1,allow_driver_routes=1,execution_user='private@example.com',modified='B1')
        self.assertEqual(self.d._actor(self.trip,self.profile,self.session)['context']['company'],'A')
        self.trip.company='B';actor=self.d._actor(self.trip,self.profile,self.session)
        self.assertEqual(actor['context']['company'],'B')
        with self.assertRaises(PermissionError):self.p.assert_record(actor,Record(self,doctype='Delivery Note',company='A',customer='CUSTOMER'))

    def test_default_off_retains_native_denial_without_queuing(self):
        self.setup.allow_driver_routes=0
        with self.assertRaises(PermissionError):self.submit()
        self.assertFalse(self.queued)

    def test_mutation_payload_change_cannot_reuse_original_request_key(self):
        request=self.request();self.submit(POST,request)
        request['payload']={'unexpected':'value'}
        with self.assertRaises((PermissionError,ValueError)):self.submit(POST,request)
        self.assertEqual(len(self.queued),1)

    def test_original_native_permissions_remain_denied_after_worker_error(self):
        job=self.submit(POST,self.request());self.profile.can_start=0;self.commit();self.execute_driver(job)
        with self.assertRaises(PermissionError):self.data[policy.TRIP]['TRIP'].check_permission('read')
        self.assertEqual(self.user,'terminal@example.com');self.assertIsNone(policy.ACTOR.get())

    def test_actor_fingerprint_tracks_child_and_parent_field_levels(self):
        actor=self.d._actor(self.trip,self.profile,self.session);before=self.d._fingerprint(actor)
        self.meta[policy.TRIP].get_field('driver').permlevel=1
        self.assertNotEqual(self.d._fingerprint(actor),before)

    def test_waiting_status_rechecks_trip_access_without_hashing_every_document_type(self):
        job=self.submit()
        with patch.object(self.d,'_fingerprint',wraps=self.d._fingerprint) as fingerprint:
            self.assertEqual(self.result(job)['state'],'Queued')
            row=self.job_row(job);row.state='Running';self.save_job(row)
            self.assertEqual(self.result(job)['state'],'Running')
            fingerprint.assert_not_called()
        self.meta[policy.TRIP].permissions[0].read=0
        with self.assertRaises(PermissionError):self.result(job)

    def test_completed_payload_still_requires_full_current_permission_fingerprint(self):
        job=self.submit();self.execute_driver(job)
        with patch.object(self.d,'_fingerprint',wraps=self.d._fingerprint) as fingerprint:
            self.assertEqual(self.result(job)['state'],'Completed');fingerprint.assert_called_once()
        self.meta['Item'].permissions[0].print=0
        with self.assertRaisesRegex(PermissionError,'permissions changed'):self.result(job)

    def test_location_read_is_limited_to_active_same_company_or_shared_records(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        self.metadata('Location',[Row(fieldname='company',permlevel=0)],
            [Row(role='Inspection Role',read=1)])
        with self.d._private(actor):
            for company in ('A',None,''):
                doc=Record(self,doctype='Location',name='QC',company=company,disabled=0)
                self.p.require(actor,'Location','read',doc)
            with self.assertRaises(PermissionError):
                self.p.require(actor,'Location','read',Record(self,doctype='Location',name='OTHER',company='B'))
            with self.assertRaises(PermissionError):
                self.p.require(actor,'Location','read',Record(self,doctype='Location',name='DISABLED',company='A',disabled=1))
            query=self.p.query_conditions('Location')
            self.assertIn("`tabLocation`.`company`='A'",query)
            self.assertIn("`tabLocation`.`company`=''",query);self.assertIn(' is null',query)
            with self.assertRaisesRegex(PermissionError,'cannot create or change'):
                self.p.validate_write(Record(self,doctype='Location',name='NEW',company='A'),'before_insert')

    def test_child_row_of_existing_trip_uses_parent_write_not_parent_create(self):
        self.meta[policy.TRIP].permissions[0].create=0
        self.metadata('CFG Kanban Trip Assistant',[Row(fieldname='employee',permlevel=0)],[])
        child=Record(self,doctype='CFG Kanban Trip Assistant',name=None,parenttype=policy.TRIP,parent='TRIP',employee='EMP')
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):self.p.validate_write(child,'before_insert')



class TestDriverBridgePrintAndRecovery(DriverFixture):
    def setUp(self):
        super().setUp()
        children = patch.object(Record, 'get_all_children', lambda row: row.get('_print_children') or [], create=True)
        children.start()
        self.addCleanup(children.stop)

    def ticket(self):
        self.f.session.sid='BROWSER-SID'
        actor=self.d._actor(self.trip,self.profile,self.session)
        actor['browser_session_hash']=model.fingerprint(self.f.session.sid)
        actor['authorization_hash']=self.d._fingerprint(actor)
        with self.d._private(actor):return self.d._print_ticket(actor,policy.TRIP,self.trip.name)

    def test_pairing_ticket_authorises_only_exact_driver_print_source_without_native_grants(self):
        ticket=self.ticket();self.assertTrue(ticket)
        result=self.d.authorize_print_ticket(ticket,policy.TRIP,'TRIP')
        self.assertEqual(result.name,'TRIP');self.assertEqual(self.user,'terminal@example.com')
        with self.assertRaises(PermissionError):self.trip.check_permission('read')
        with self.assertRaises(PermissionError):self.d.authorize_print_ticket(ticket,'BOM','BOM-SECRET')

    def test_pairing_ticket_is_bound_to_browser_company_assignment_and_current_role(self):
        ticket=self.ticket();self.f.session.sid='OTHER-BROWSER'
        with self.assertRaises(PermissionError):self.d.authorize_print_ticket(ticket,policy.TRIP,'TRIP')
        self.f.session.sid='BROWSER-SID';self.trip.driver='OTHER'
        with self.assertRaises(PermissionError):self.d.authorize_print_ticket(ticket,policy.TRIP,'TRIP')

    def test_pairing_without_driver_ticket_retains_native_permission_check(self):
        ns=load_functions('services/label_bridge_pairing.py',dict(frappe=self.f))
        with self.assertRaises(PermissionError):ns['_authorize'](policy.TRIP,'TRIP')
        ticket=self.ticket();self.assertEqual(ns['_authorize'](policy.TRIP,'TRIP',ticket).name,'TRIP')

    def test_restricted_fields_cannot_be_rendered_through_privileged_print_executor(self):
        self.meta[policy.TRIP].fields.append(Row(fieldname='private_cost',permlevel=1))
        self.trip.private_cost=991234
        actor=self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor),self.assertRaises(PermissionError):self.d.assert_print_fields(self.trip)

    def test_unchecked_level_one_field_still_requires_read_and_no_write_grant(self):
        field = Row(fieldname='ignore_pricing_rule', permlevel=1)
        self.meta[policy.TRIP].fields.append(field)
        self.trip.ignore_pricing_rule = 0
        actor = self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor), self.assertRaises(self.d.DriverPrintFieldPermissionError):
            self.d.assert_print_fields(self.trip)
        self.meta[policy.TRIP].permissions.append(Row(role='Inspection Role', permlevel=1, read=1, write=0))
        with self.d._private(actor):
            self.d.assert_print_fields(self.trip)
        self.assertFalse(model.field_allowed(self.meta[policy.TRIP].permissions,actor['roles'],field,'write'))
        self.assertEqual(self.trip.ignore_pricing_rule,0)
        with self.assertRaises(PermissionError):
            self.trip.check_permission('read')

    def test_parent_and_child_diagnostic_contains_definitions_and_never_field_values(self):
        self.meta[policy.TRIP].fields.append(Row(fieldname='private_cost', permlevel=1))
        self.trip.private_cost = 991234
        self.metadata('Test Print Item', [Row(fieldname='private_line_cost', permlevel=2)], [])
        self.trip._print_children = [Row(doctype='Test Print Item',private_line_cost=883322)]
        actor = self.d._actor(self.trip,self.profile,self.session)
        with self.d._private(actor):
            try:
                self.d.assert_print_fields(self.trip)
            except self.d.DriverPrintFieldPermissionError as error:
                diagnostic = self.d._diagnostic(error)
                public = str(error)
            else:
                self.fail('Restricted print was permitted')
        self.assertIn('CFG Kanban Delivery Trip.private_cost (permission level 1)',diagnostic)
        self.assertIn('Test Print Item.private_line_cost (permission level 2)',diagnostic)
        for value in ('991234','883322'):
            self.assertNotIn(value,diagnostic)
            self.assertNotIn(value,public)
        self.assertNotIn('private_cost',public)
        self.assertNotIn('private_line_cost',public)

    def _denied_field_print(self, method):
        self.meta[policy.TRIP].fields.append(Row(fieldname='ignore_pricing_rule',permlevel=1))
        self.trip.ignore_pricing_rule = 0
        request = self.request('Prepare Mobile Print',payload={'doctype':policy.TRIP,'name':'TRIP'}) if method==POST else None
        job = self.submit(method,request)
        def render(**kwargs):
            self.d.assert_print_fields(self.trip)
            self.fail('Restricted source reached rendering')
        self.functions[method] = render
        self.execute_driver(job)
        result = self.result(job)
        self.assertEqual(result['state'],'Denied')
        self.assertEqual(result['message'],self.d.PRINT_FIELD_MESSAGE)
        self.assertIn('ignore_pricing_rule (permission level 1)',self.job_row(job).private_error)
        self.assertNotIn('ignore_pricing_rule',json.dumps(result))
        self.assertNotIn('private_error',result)
        self.assertFalse(self.data.get('CFG Kanban Mobile Print Job'))
        for doctype in ('Stock Entry','Delivery Note','Stock Ledger Entry'):
            self.assertFalse(self.data.get(doctype))
        self.assertEqual(self.user,'terminal@example.com')

    def test_prepare_denial_surfaces_safe_field_guidance_without_a_print_or_stock_job(self):
        self._denied_field_print(POST)

    def test_preview_denial_surfaces_same_guidance_without_creating_a_new_job(self):
        self._denied_field_print(GET)

    def test_queued_action_blocks_another_device_from_creating_fresh_action_identity(self):
        first=self.submit(POST,self.request())
        request=self.request();request['event_token']='EVENT-2'
        with self.assertRaises(PermissionError):self.submit(POST,request,token='different-request-12345')
        self.assertEqual(len(self.queued),1);self.assertFalse(self.events)

    def test_existing_native_receipt_reconciliation_retires_uncertain_job(self):
        request=self.request();job=self.submit(POST,request);self.execute_driver(job)
        row=self.job_row(job);row.state='Needs Reconciliation';self.save_job(row)
        receipt=next(iter(self.events.values()))
        actor=self.d._actor(self.trip,self.profile,self.session)
        recovery=Record(self,delivery_trip='TRIP',operation=RECONCILE)
        self.d._resolve_original_action(recovery,request,receipt,actor)
        self.assertEqual(row.state,'Completed');self.assertEqual(row.reconciled_by,'EMP')
        self.assertEqual(len(self.events),1)

    def test_role_permissions_guard_prevents_invoice_submission_even_with_broad_executor(self):
        self.meta['Sales Invoice'].permissions[0].submit=0
        actor=self.d._actor(self.trip,self.profile,self.session)
        doc=Record(self,doctype='Sales Invoice',name='INV',company='A',customer='CUSTOMER',owner='terminal@example.com')
        with self.d._private(actor),self.assertRaises(PermissionError):self.p.validate_write(doc,'before_submit')

    def test_only_fixed_api_surface_can_execute_and_http_is_never_elevated(self):
        with self.assertRaises(PermissionError):self.d.dispatch('frappe.client.insert',{'doc':{}},'TOKEN','identity-12345')
        self.assertEqual(self.user,'terminal@example.com');self.assertIsNone(policy.ACTOR.get())



class TestDriverBridgeSignature(DriverFixture):
    METHOD = 'cfg_kanban.services.delivery_note_printing.driver_signature_view_url'

    def setUp(self):
        super().setUp()
        from urllib.parse import urlencode
        from unittest.mock import Mock
        self.note = self.add('Delivery Note','DN',company='A',customer='CUSTOMER',docstatus=1,
            is_return=0,items=[],modified='2026-12-05 00:00:00')
        class Note(Record):
            @property
            def items(self):
                return self.get('items') or []
        self.note = Note(self,**dict(self.note))
        self.data['Delivery Note']['DN'] = self.note
        self.delivery = self.add('CFG Kanban Delivery Session','DELIVERY',selling_company='A',
            customer='CUSTOMER',delivery_note='DN',delivery_proof='PROOF',state='Closed')
        self.proof = self.add('CFG Kanban Delivery Proof','PROOF',selling_company='A',customer='CUSTOMER',
            delivery_note='DN',delivery_session='DELIVERY',state='Submitted',signature_count=1)
        self.image = self.add('CFG Kanban Media','MEDIA',media_id='IMAGE',reference_doctype=self.proof.doctype,
            reference_name='PROOF',media_class='delivery-proof-evidence',status='available',content_type='image/png',
            size_bytes=128,version_id='VERSION',checksum_value='HASH',confirmed_at='CONFIRMED',modified='IMAGE-V1')
        self.print_job = self.add('CFG Kanban Mobile Print Job','PRINT',company='A',delivery_trip='TRIP',
            operator='EMP',document_type='Delivery Note',document_name='DN',status='Prepared',
            stop_key='S1',source_modified=self.note.modified)
        media = types.ModuleType('cfg_kanban.services.media')
        media._get = lambda name:self.image
        media.list_reference_media = lambda *a:[Row(media_id='IMAGE',evidence_kind='signature')]
        media.create_view_url = Mock(return_value=dict(url='https://private-s3.example/signed',media_id='IMAGE',expires_in=300))
        self.media = media
        ns = load_functions('services/mobile_printing.py',dict(frappe=self.f,math=math,json=json,hashlib=hashlib,
            cint=lambda v:int(v or 0),flt=lambda v:float(v or 0)))
        ns['_sessions'] = lambda trip,stop,operator:[self.delivery] if trip.name=='TRIP' and stop.stop_key=='S1' else []
        ns['get_profile'] = lambda company:Row(company=company)
        printing = types.ModuleType('cfg_kanban.services.mobile_printing')
        printing.__dict__.update(ns)
        definitions = load_functions('services/delivery_note_printing.py',dict(frappe=self.f,
            cint=lambda v:int(v or 0),urlencode=urlencode,canonical_key=lambda *v:model.fingerprint(v)))
        self.signatures = definitions
        self.functions[self.METHOD] = definitions['driver_signature_view_url']
        import cfg_kanban.services as package
        for module in (printing,media):
            p=patch.dict(sys.modules,{module.__name__:module});p.start();self.addCleanup(p.stop)
            p=patch.object(package,module.__name__.rsplit('.',1)[-1],module,create=True);p.start();self.addCleanup(p.stop)
        self.version = model.fingerprint(('dn-signature-image','IMAGE','VERSION','HASH',128,'CONFIRMED','IMAGE-V1'))
        self.arguments = dict(print_job='PRINT',delivery_note='DN',proof_name='PROOF',media_id='IMAGE',version=self.version)
        self.commit()

    def test_native_signature_denied_but_same_assigned_operator_resolves_through_private_read(self):
        with self.assertRaises(PermissionError):
            self.signatures['signature_image'](delivery_note='DN',proof_name='PROOF',media_id='IMAGE',version=self.version)
        self.media.create_view_url.assert_not_called()
        job=self.submit(self.METHOD,self.arguments)
        self.execute_driver(job)
        result=self.result(job)
        self.assertEqual(result['state'],'Completed',self.job_row(job).get('private_error'))
        self.assertEqual(result['value']['url'],'https://private-s3.example/signed')
        self.assertEqual(self.user,'terminal@example.com')
        with self.assertRaises(PermissionError):
            self.note.check_permission('read')
        self.assertEqual(self.print_job.status,'Prepared')
        self.assertEqual(len(self.data['CFG Kanban Mobile Print Job']),1)
        self.assertFalse(self.data.get('Stock Entry'))
        self.assertFalse(self.events)

    def test_assignment_or_media_read_revocation_blocks_signature_without_moving_stock(self):
        job=self.submit(self.METHOD,self.arguments)
        self.trip.driver='OTHER';self.commit();self.execute_driver(job)
        self.assertEqual(self.job_row(job).state,'Denied')
        self.media.create_view_url.assert_not_called()

    def test_mirrored_media_read_is_not_inherited_from_broader_executor(self):
        self.meta['CFG Kanban Media'].permissions[0].read=0
        self.meta['CFG Kanban Media'].permissions.append(Row(role='Executor Extra',read=1))
        self.roles['private@example.com'].append('Executor Extra')
        self.addCleanup(lambda:self.roles['private@example.com'].remove('Executor Extra'))
        job=self.submit(self.METHOD,self.arguments)
        self.execute_driver(job)
        self.assertEqual(self.job_row(job).state,'Denied')
        self.media.create_view_url.assert_not_called()


class TestDriverBridgeChildETA(DriverFixture):
    def eta(self):
        method='cfg_kanban.services.journey_monitoring.request_eta'
        self.f.local.site='site1.local'
        def request_eta(trip_name,request_token,operator_session_token,automatic=0):
            profile,session=self.require_operator(operator_session_token)
            current=policy.ACTOR.get()
            self.add('CFG Kanban Journey ETA','ETA',delivery_trip=trip_name,company='A',employee=profile.employee,
                operator_session=session.name,requested_by=self.d.terminal_user(),driver_bridge_job=current['job_name'],
                request_key=model.fingerprint(dict(site=self.f.local.site,trip=trip_name,user=session.terminal_user,token=request_token)))
            return dict(name='ETA',status='Queued')
        self.functions[method]=request_eta
        job=self.submit(method,{'request_token':'traffic-request-1234567'});self.execute_driver(job)
        self.assertEqual(self.result(job)['state'],'Completed')
        return self.data['CFG Kanban Journey ETA']['ETA']
    def test_child_delegation_retains_original_user_without_a_raw_qr_token(self):
        row=self.eta();self.assertEqual(row.requested_by,'terminal@example.com')
        self.set_user('private@example.com')
        with self.d.child_eta_context(row):
            self.assertEqual(policy.ACTOR.get()['profile'].employee,'EMP')
        self.assertIsNone(policy.ACTOR.get());self.assertEqual(self.user,'private@example.com')
    def test_child_rejects_reassignment_and_mismatched_request_identity(self):
        row=self.eta();self.set_user('private@example.com');row.request_key='forged'
        with self.assertRaises(PermissionError),self.d.child_eta_context(row):pass
        row.request_key=model.fingerprint(dict(site=self.f.local.site,trip='TRIP',user='terminal@example.com',token='traffic-request-1234567'))
        self.trip.driver='OTHER'
        with self.assertRaises(PermissionError),self.d.child_eta_context(row):pass
    def test_child_authority_rechecked_after_provider_wait(self):
        row=self.eta();self.f.set_user('private@example.com')
        with self.d.child_eta_context(row):
            self.profile.erp_bridge_roles[0].company='B'
            with self.assertRaises(PermissionError):self.d.recheck_eta(row)
        self.assertIsNone(policy.ACTOR.get())

    def test_child_never_enters_privileged_context_under_http(self):
        row=self.eta();self.set_user('private@example.com');self.f.local.request=object()
        with self.assertRaises(PermissionError),self.d.child_eta_context(row):pass
        self.assertIsNone(policy.ACTOR.get())





class TestAdditionalDriverBoundaries(DriverFixture):
    def test_higher_level_customer_child_field_cannot_leak_through_trip_dto(self):
        self.metadata('CFG Kanban Delivery Trip Stop',[Row(fieldname='customer',fieldtype='Link',permlevel=1)],[])
        self.meta[policy.TRIP].get_field('stops').update(fieldtype='Table',options='CFG Kanban Delivery Trip Stop')
        with self.assertRaises(PermissionError):self.submit()
        self.assertFalse(self.queued)

    def test_unexpected_action_error_keeps_uncertainty_fence_until_native_reconciliation(self):
        def fail(trip_name,operator_session_token,**kwargs):raise RuntimeError('interrupted controller')
        self.functions[POST]=fail
        # Keep the actual public signature allowlist while forcing a controller crash.
        import inspect
        fail.__signature__=inspect.signature(self.actions.perform_driver_action)
        job=self.submit(POST,self.request())
        self.assertEqual(self.execute_driver(job)['state'],'Needs Reconciliation')
        with self.assertRaises(PermissionError):self.submit(POST,self.request(event_token='new-event'),token='new-request-12345')
        self.assertFalse(self.events)

    def test_state_only_start_requires_native_executor_trip_write(self):
        native=self.f.has_permission
        self.f.has_permission=lambda doctype,ptype='read',**kw:False if doctype==policy.TRIP and ptype=='write' else native(doctype,ptype,**kw)
        with self.assertRaises(PermissionError):self.submit(POST,self.request())
        self.assertFalse(self.queued);self.assertFalse(self.events)

    def test_controlled_insert_cannot_exceed_native_executor_create(self):
        actor=self.d._actor(self.trip,self.profile,self.session)
        doc=Record(self,doctype='Sales Invoice',name='NEW',company='A',customer='CUSTOMER')
        native=self.f.has_permission
        self.f.has_permission=lambda doctype,ptype='read',**kw:False if doctype=='Sales Invoice' and ptype=='create' else native(doctype,ptype,**kw)
        with self.d._private(actor),self.assertRaises(PermissionError):self.p.validate_write(doc,'before_insert')

    def test_telemetry_uses_temporary_receipt_and_native_sequence_handler(self):
        method='cfg_kanban.services.trip_gps.publish_position'
        self.add('CFG Kanban Trip GPS',self.trip.name,terminal_user=self.session.terminal_user,lease_id='LEASE',publish_token_hash='HASH',operator_session=self.session.name,operator_profile=self.profile.name,source_employee=self.profile.employee)
        self.auth.credential_hash=lambda value:'HASH'
        calls=[]
        def publish(trip_name,lease_id,publish_token,position_data,sequence_no):
            calls.append(sequence_no)
            return dict(sequence_no=sequence_no)
        self.functions[method]=publish
        args=dict(trip_name=self.trip.name,lease_id='LEASE',publish_token='DEVICE-SECRET',position_data={},sequence_no=1)
        receipt=self.d.dispatch(method,args,'TOKEN','device-request-12345');self.commit()
        self.assertTrue(receipt['job_name'].startswith('DRB-'))
        self.assertFalse(self.data.get(policy.JOB))
        self.execute_driver(receipt)
        self.execute_driver(receipt)
        result=self.d.result(receipt['job_name'],lease_id='LEASE',publish_token='DEVICE-SECRET')
        self.assertEqual(result['value']['sequence_no'],1)
        self.assertEqual(calls,[1]);self.assertFalse(self.data.get(policy.JOB))

if __name__=='__main__':unittest.main()


class TestNativeDriverRouteWithCompanyBridge(DriverFixture):
    """Native supervisors/drivers coexist with mirror-only shared terminals."""
    def setUp(self):
        super().setUp()
        self.roles['terminal@example.com'].append('Inspection Role')
        self.initial_roles=copy.deepcopy(self.roles)
        self.profile.erp_bridge_roles=[]
        self.profile.kanban_role='Supervisor';self.profile.view_all_responsibilities=1
        self.stop.stop_cancelled_by='EMP'
        self.f.local.request=object()
        self.probes=[]
        def native_probe(doctype,ptype='read',**kwargs):
            self.probes.append((doctype,kwargs.get('raise_exception')))
            return self.native_has_permission(doctype,ptype,**kwargs)
        self.f.permissions.has_permission=native_probe
        self.f.set_user=lambda user:(_ for _ in ()).throw(AssertionError('Native routing must not switch ERP identity'))
        self.commit()

    def test_supervisor_opens_route_with_native_rights_and_no_mirrored_assignment(self):
        self.trip.driver='ANOTHER'
        self.assertTrue(self.f.has_permission(policy.TRIP,'read',doc=self.trip))
        result=self.submit()
        self.assertEqual(result['trip']['name'],'TRIP');self.assertNotIn('_cfg_driver_bridge',result)
        self.assertFalse(self.queued);self.assertEqual(self.user,'terminal@example.com')
        self.assertTrue(self.probes);self.assertTrue(all(silent is False for _,silent in self.probes))

    def test_native_trip_appears_in_list_for_a_bridge_enabled_company(self):
        result=self.d.list_trips(self.profile,self.session)
        self.assertEqual([r['name'] for r in result['trips']],['TRIP'])
        self.assertFalse(self.queued)

    def test_assigned_driver_and_assistant_keep_native_open_access(self):
        self.profile.kanban_role='Operator';self.profile.view_all_responsibilities=0
        self.assertEqual(self.submit()['trip']['name'],'TRIP')
        self.trip.driver='LEAD';self.trip.assistant_drivers=[Row(employee='EMP')]
        self.assertEqual(self.submit()['trip']['driver'],'LEAD')

    def test_unassigned_native_driver_is_still_denied(self):
        self.profile.kanban_role='Operator';self.profile.view_all_responsibilities=0
        self.trip.driver='ANOTHER'
        with self.assertRaisesRegex(PermissionError,'not assigned'):self.submit()
        self.assertEqual(self.d.list_trips(self.profile,self.session)['trips'],[])
        self.assertFalse(self.queued)

    def test_native_assignment_revocation_blocks_next_read(self):
        self.profile.kanban_role='Operator';self.profile.view_all_responsibilities=0
        self.assertEqual(self.submit()['trip']['name'],'TRIP')
        self.trip.driver='REPLACEMENT'
        with self.assertRaisesRegex(PermissionError,'not assigned'):self.submit()

    def test_supervisor_without_view_all_keeps_assignment_gate(self):
        self.profile.view_all_responsibilities=0;self.trip.driver='ANOTHER'
        with self.assertRaisesRegex(PermissionError,'not assigned'):self.submit()

    def test_native_record_read_denial_does_not_borrow_executor_rights(self):
        self.stop.stop_cancelled_by=None
        with self.assertRaisesRegex(PermissionError,'current mirrored ERP Role'):self.submit()
        self.assertFalse(self.queued)

    def test_native_company_read_is_required(self):
        self.meta['Company'].permissions[0].read=0
        with self.assertRaisesRegex(PermissionError,'current mirrored ERP Role'):self.submit()

    def test_company_user_permission_upper_bound_is_preserved(self):
        self.company_permissions=[dict(doc='B',applicable_for=policy.TRIP)]
        with self.assertRaisesRegex(PermissionError,'Company'):self.submit()
        self.assertEqual(self.d.list_trips(self.profile,self.session)['trips'],[])

    def test_native_action_retains_operator_start_gate_and_retry_identity(self):
        self.profile.can_start=0
        with self.assertRaises(PermissionError):self.submit(POST,self.request())
        self.profile.can_start=1
        result=self.submit(POST,self.request())
        self.assertEqual(result['status'],'Recorded');self.assertEqual(self.trip.driver_route_state,'In Progress')
        again=self.submit(POST,self.request(expected_revision=0))
        self.assertEqual(again,result);self.assertEqual(len(self.events),1);self.assertFalse(self.queued)

    def test_linked_source_native_denial_is_not_retried_in_private_worker(self):
        self.meta['Customer'].permissions[0].read=0
        with self.assertRaises(PermissionError):self.submit()
        self.assertFalse(self.queued)

    def test_matching_mirror_role_still_uses_bridge_and_its_restrictions(self):
        self.profile.erp_bridge_roles=[Row(erp_role='Inspection Role',company='A')]
        response=self.submit();self.assertTrue(response['_cfg_driver_bridge']);self.assertEqual(len(self.queued),1)
        self.meta[policy.TRIP].permissions[0].read=0
        # Kanban Terminal still supplies native Trip Read. A failed matching
        # mirror is not retried through native permissions.
        self.assertTrue(self.f.has_permission(policy.TRIP,'read',doc=self.trip))
        with self.assertRaises(PermissionError):self.submit()
        self.assertEqual(len(self.queued),1)

    def test_queued_mirror_result_cannot_switch_to_native_after_role_removal(self):
        self.profile.erp_bridge_roles=[Row(erp_role='Inspection Role',company='A')]
        response=self.submit();self.profile.erp_bridge_roles=[]
        with self.assertRaisesRegex(PermissionError,'current mirrored ERP Role'):self.result(response)

    def test_mobile_device_context_never_selects_native_routing(self):
        with self.assertRaisesRegex(PermissionError,'current mirrored ERP Role'):
            self.d._actor(self.trip,self.profile,self.session,device=True,allow_native=True)

    def test_no_http_worker_context_never_selects_native_routing(self):
        self.f.local.request=None
        with self.assertRaisesRegex(PermissionError,'current mirrored ERP Role'):
            self.d._actor(self.trip,self.profile,self.session,allow_native=True)

    def test_unfinished_bridge_job_cannot_be_bypassed_by_native_mutation(self):
        for state in ('Queued','Running','Needs Reconciliation'):
            with self.subTest(state=state):
                self.add(policy.JOB,'UNFINISHED',delivery_trip='TRIP',state=state)
                with self.assertRaisesRegex(PermissionError,'unfinished Driver bridge job'):
                    self.submit(POST,self.request())
                self.assertFalse(self.events);self.assertFalse(self.queued)

    def test_native_read_still_works_while_office_reviews_an_uncertain_job(self):
        self.add(policy.JOB,'UNFINISHED',delivery_trip='TRIP',state='Needs Reconciliation')
        self.assertEqual(self.submit()['trip']['name'],'TRIP')

    def test_other_trip_job_does_not_block_native_action(self):
        self.add(policy.JOB,'UNFINISHED',delivery_trip='OTHER',state='Needs Reconciliation')
        self.assertEqual(self.submit(POST,self.request())['status'],'Recorded')

    def test_outer_operator_token_is_passed_to_original_native_api(self):
        result=self.d.dispatch(GET,{'trip_name':'TRIP'},operator_session_token='TOKEN')
        self.assertEqual(result['trip']['name'],'TRIP');self.assertFalse(self.queued)


class TestDriverNativeCheckboxDefaults(DriverFixture):
    def setUp(self):
        super().setUp()
        self.field=Row(fieldname='ignore_pricing_rule',fieldtype='Check',permlevel=1,default='0')
        self.meta['Delivery Note'].fields.append(self.field)
        self.doc=Record(self,doctype='Delivery Note',company='A',customer='CUSTOMER',ignore_pricing_rule=0)
        self.actor=self.d._actor(self.trip,self.profile,self.session)

    def validate(self,method='before_insert'):
        with self.d._private(self.actor):self.p.validate_write(self.doc,method)

    def test_native_unchecked_default_allows_create_without_field_write(self):
        self.validate();self.assertEqual(self.doc.ignore_pricing_rule,0)
        self.assertFalse(model.field_allowed(self.meta['Delivery Note'].permissions,self.actor['roles'],self.field,'create'))

    def test_no_read_grant_is_added_for_the_restricted_checkbox(self):
        self.validate()
        with self.assertRaises(PermissionError):self.p.require(self.actor,'Delivery Note','read',self.doc,['ignore_pricing_rule'])

    def test_enabled_value_is_still_denied(self):
        self.doc.ignore_pricing_rule=1
        with self.assertRaises(PermissionError):self.validate()

    def test_false_override_of_an_enabled_default_is_still_denied(self):
        self.field.default='1'
        with self.assertRaises(PermissionError):self.validate()

    def test_zero_non_checkbox_field_is_still_denied(self):
        self.field.fieldtype='Int'
        with self.assertRaises(PermissionError):self.validate()

    def test_existing_document_change_to_zero_still_requires_field_write(self):
        self.doc.name='DN';self.data.setdefault('Delivery Note',{})['DN']=self.doc
        self.doc._before=Row(ignore_pricing_rule=1)
        with self.assertRaises(PermissionError):self.validate('validate')

    def test_unchanged_saved_default_does_not_become_a_new_edit_on_submit(self):
        self.doc.name='DN';self.data.setdefault('Delivery Note',{})['DN']=self.doc
        self.doc._before=Row(ignore_pricing_rule=0)
        self.validate('before_submit')

    def test_unrelated_populated_restricted_field_is_not_skipped(self):
        self.meta['Delivery Note'].fields.append(Row(fieldname='private_rate',fieldtype='Currency',permlevel=1))
        self.doc.private_rate=25
        with self.assertRaises(PermissionError):self.validate()

    def test_explicit_level_one_write_keeps_the_existing_authorised_behavior(self):
        self.meta['Delivery Note'].permissions.append(Row(role='Inspection Role',permlevel=1,write=1))
        self.doc.ignore_pricing_rule=1;self.validate()
