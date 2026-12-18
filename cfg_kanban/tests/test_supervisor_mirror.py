"""Real Supervisor adapter and original approval/gateway with offline DB doubles.

No live ERP documents are posted. Native controllers, worker scheduling and browser
sessions are acceptance checks; the existing native session suite runs separately.
"""
import copy
import datetime as dt
import json
import hashlib
import secrets
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from cfg_kanban.services import permission_bridge_model as model
from cfg_kanban.tests import test_replenishment_permissions as base

ROOT = Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        return self.get(name)
    def __setattr__(self, name, value): self[name] = value


class Fixture:
    def __init__(self):
        import cfg_kanban.services
        self.services = cfg_kanban.services
        self.service_attributes = dict(self.services.__dict__)
        self.e = base.Env()
        self.f = self.e.frappe
        self.f.session.user = 'terminal'
        self.f.local = Row(request=Row(method='POST'))
        self.now = dt.datetime(2026, 12, 17, 10)
        self.native = False
        self.disabled = set()
        self.native_denied = set()
        self.fields_denied = set()
        self.queues = []
        self.locks = []
        self.records = []
        self.matrix = {}
        self.current_role = 'CFG Kanban Stock Manager'
        self.role(self.current_role)
        self.profile = self.e.add('CFG Kanban Operator Profile', 'OP', employee='EMP', active=1,
            kanban_role='Supervisor', can_override=1, can_verify_tasks=1, can_complete=1,
            view_all_responsibilities=1, allowed_operations=[], allowed_workstations=[], responsibilities=[],
            erp_bridge_roles=[Row(erp_role=self.current_role, company='A')])
        self.session = self.e.add('CFG Kanban Operator Session', 'SESSION', active=1, employee='EMP',
            operator_profile='OP', terminal_user='terminal', expires_on=self.now + dt.timedelta(hours=1), development_proxy=0)
        self.setup = self.e.add('CFG Kanban Permission Bridge', 'BRIDGE', company='A', enabled=1,
            allow_supervisor_panel=1, allow_driver_routes=1, execution_user='executor', modified='revision-one')
        for user in ('terminal', 'executor'):
            self.e.add('User', user, enabled=1, user_type='System User')
        self.e.add('Employee', 'EMP', status='Active', employee_name='Sara')
        self.e.add('Company', 'A', company='A', owner='Administrator')
        self.e.add('Item', 'ITEM', item_name='Product', item_group='Products')
        self.e.master.update(company='A', control_type='Production', stock_uom='Nos', bom='BOM',
            wip_warehouse='WIP', source_warehouse='SOURCE', default_priority='Normal', kanban_name='Master')
        self.e.signal.update(item_code='ITEM', automation_level='Approval', priority='Normal',
            requested_on=self.now, signal_type='Production Replenishment')
        self.e.cycle.update(planned_qty=5)
        self.allowed_companies = []
        self.f.permissions = Row(get_user_permissions=lambda user: {'Company': self.allowed_companies},
            get_allowed_docs_for_doctype=lambda values, doctype: values)
        self.f.get_roles = lambda user=None: (['Stock Manager'] if self.native and (user or self.f.session.user) == 'terminal'
            else ['Kanban Terminal', 'All', 'Desk User'] if (user or self.f.session.user) == 'terminal' else ['Custom Executor'])
        self.f.only_for = lambda values: None if set(values) & set(self.f.get_roles()) else self.f.throw('Native manager role required', PermissionError)
        original_doc = self.e.get_doc
        def get_doc(doctype, name=None, **kwargs):
            if kwargs.get('for_update'): self.locks.append((doctype, name))
            return original_doc(doctype, name)
        self.f.get_doc = get_doc
        self.f.get_cached_doc = get_doc
        self.f.get_meta = self.meta
        self.f.get_all = self.query
        self.f.set_user = lambda user: setattr(self.f.session, 'user', user)
        self.f.enqueue = lambda method, **kwargs: self.queues.append((method, kwargs))
        self.f.UniqueValidationError = type('UniqueValidationError', (Exception,), {})
        self.f.get_traceback = lambda: 'Private worker diagnostic'
        self.f._dict = lambda values=None, **kwargs: Row(values or {}, **kwargs)
        self.e.db.table_exists = lambda name: name in self.e.data or name in (self.bridge_job, 'CFG Kanban Route Change Request')
        self.e.db.escape = lambda value: "'" + str(value).replace("'", "''") + "'"
        self.original_value = self.e.db.get_value
        self.e.db.get_value = self.value
        env = dict(frappe=self.f, model=model, json=json, secrets=secrets, contextmanager=contextmanager,
            cint=lambda value:int(value or 0), getdate=lambda:self.now.date(), now_datetime=lambda:self.now,
            get_datetime=lambda value: dt.datetime.fromisoformat(value) if isinstance(value, str) else value)
        self.bridge = base.load('services/supervisor_bridge.py', env)
        self.bridge._private = contextmanager(self.bridge._private)
        self.masks = base.load('services/supervisor_bridge_permissions.py', {'frappe':self.f,'bridge':self.bridge})
        self.reads = base.load('services/supervisor_bridge_reads.py', {'frappe':self.f,'bridge':self.bridge,'cint':lambda value:int(value or 0)})
        # Reader is the real class, not a substitute permission algorithm.
        tree = __import__('ast').parse((ROOT/'services/supervisor_bridge_reads.py').read_text())
        node = next(n for n in tree.body if isinstance(n, __import__('ast').ClassDef))
        exec(compile(__import__('ast').Module(body=[node], type_ignores=[]), 'reader', 'exec'), self.reads.__dict__)
        self.f.has_permission = self.has_permission
        self.e.allowed = self.has_permission
        auth = types.ModuleType('cfg_kanban.services.operator_auth')
        self.auth_checks=[]
        def require_operator(token, **kwargs):
            self.auth_checks.append(kwargs)
            if token != 'SESSION-TOKEN': raise PermissionError('Wrong browser or session')
            return self.profile, self.session
        auth.require_operator = require_operator
        auth.terminal_user_allowed = lambda user: user == 'terminal'
        auth._require_terminal_user = lambda: None
        events = types.ModuleType('cfg_kanban.services.events')
        events.record = lambda *args, **kwargs: self.records.append((args, kwargs))
        self.supervisor = base.load('api/supervisor.py', {'frappe':self.f,'cint':int,'_':lambda value:value})
        self.e.trigger.get_card_automation_policy_snapshot = lambda *args: {'effective_level':'Approval'}
        sequence = base.load('services/trip_sequence.py', {'frappe':self.f, 'TRIP':'CFG Kanban Delivery Trip', 'REQUEST':'CFG Kanban Route Change Request'}, names={'supervisor_requests'})
        access = base.load('services/task_access.py', {'frappe': self.f, 'cint': lambda value:int(value or 0)})
        cancel = lambda name, reason: (self.e.signal.db_set('status', 'Cancelled') or self.e.signal)
        self.e.operator = base.load('api/operator.py', dict(self.e.operator.__dict__, cancel_and_rollback=cancel), names={'approve_signal', 'cancel_signal'})
        self.e.gateway.HANDLERS['Cancel Signal and Rollback'] = lambda command, values: cancel(values['signal'], values['reason'])
        self.once = base.load('services/idempotency.py', {'frappe':self.f, 'json':json, 'hashlib':hashlib})
        for service in (self.e.trigger, self.e.purchase, self.e.operator):
            service.insert_once = self.once.insert_once
        self.modules = patch.dict(sys.modules, {
            self.bridge.__name__:self.bridge, self.reads.__name__:self.reads,
            auth.__name__:auth, events.__name__:events, access.__name__:access, sequence.__name__:sequence, self.supervisor.__name__:self.supervisor,
            'cfg_kanban.api.operator':self.e.operator})
        self.modules.start()
        # `from cfg_kanban.api import operator` may reuse the package attribute.
        import cfg_kanban.api
        self.package = cfg_kanban.api
        self.previous_operator = getattr(self.package, 'operator', None)
        self.package.operator = self.e.operator
        self.previous_supervisor = getattr(self.package, 'supervisor', None)
        self.package.supervisor = self.supervisor

    bridge_job = 'CFG Kanban Supervisor Bridge Job'

    def close(self):
        if self.previous_operator is None:
            delattr(self.package, 'operator')
        else:
            self.package.operator = self.previous_operator
        if self.previous_supervisor is None:
            delattr(self.package, 'supervisor')
        else:
            self.package.supervisor = self.previous_supervisor
        self.modules.stop()
        self.e.close()
        # Imports under a fake frappe can also leave package attributes behind,
        # even after sys.modules is restored by patch.dict. Restore both layers.
        for name in list(self.services.__dict__):
            if name not in self.service_attributes:
                delattr(self.services, name)
        self.services.__dict__.update(self.service_attributes)

    def role(self, role):
        self.e.add('Role', role, disabled=0)
        for doctype in ('Company','CFG Kanban Signal','CFG Kanban Master','CFG Kanban Cycle','Item',
                'Work Order','Material Request','Purchase Order','CFG Kanban Task','CFG Kanban Process Task',
                'CFG ERP Command','CFG Kanban Event'):
            actions = {'read'} if doctype == 'CFG Kanban Signal' else {'read','write','create','submit','cancel','delete'}
            self.matrix.setdefault(doctype, {})[role] = actions

    def meta(self, doctype):
        known = {'name','owner','docstatus'}
        file = ROOT/'cfg_kanban/doctype'/doctype.lower().replace(' ','_')/(doctype.lower().replace(' ','_')+'.json')
        if file.exists(): known |= {r['fieldname'] for r in json.loads(file.read_text())['fields']}
        elif doctype == 'Company': known |= {'company_name','abbr'}
        else: known |= {key for doc in self.e.data.get(doctype,{}).values() for key in doc}
        fields = {name: Row(fieldname=name, fieldtype='Data', permlevel=1 if (doctype,name) in self.fields_denied else 0) for name in known}
        return Row(name=doctype, is_submittable=1, fields=list(fields.values()),
            permissions=[Row(role=role, permlevel=0, **{action:1 for action in actions})
                for role, actions in self.matrix.get(doctype,{}).items()], get_field=lambda name: fields.get(name))

    def has_permission(self, doctype, ptype='read', doc=None, user=None, **kwargs):
        user = user or self.f.session.user
        if user == 'terminal': return self.native
        if (doctype,ptype) in self.native_denied: return False
        if self.bridge.ACTOR.get() is not None and doc is not None:
            if self.masks.has_permission(doc, user=user, ptype=ptype) is False: return False
        return True

    def value(self, doctype, name, field, **kwargs):
        if isinstance(name,dict):
            row=next((doc for doc in self.e.data.get(doctype,{}).values() if self.match(doc,name)),None)
        else: row=self.e.data.get(doctype,{}).get(name)
        if isinstance(field,(list,tuple)):
            return Row({key:row.get(key) for key in field}) if row else None
        return row.get(field) if row else None

    def match(self, doc, filters):
        for key,value in filters.items():
            if isinstance(value,(list,tuple)):
                if value[0]=='in' and doc.get(key) not in value[1]: return False
                if value[0]=='not in' and doc.get(key) in value[1]: return False
                if value[0]=='!=' and doc.get(key)==value[1]: return False
            elif doc.get(key)!=value: return False
        return True

    def query(self, doctype, filters=None, fields=None, pluck=None, **kwargs):
        rows=[doc for doc in self.e.data.get(doctype,{}).values() if self.match(doc,filters or {})]
        if pluck:return [doc.get(pluck) for doc in rows]
        return [Row({key:doc.get(key) for key in fields or ['name']}) for doc in rows]

    def submit(self, action='Approve Signal', key='request-0000000000000001', reason=None):
        return self.bridge.route_signal(action,'SIGNAL','SESSION-TOKEN',key,reason)

    def execute(self, response):
        self.f.local.request = None
        self.bridge.execute_job(response['supervisor_bridge_job'])
        self.f.local.request = Row(method='POST')


class SupervisorMirrorTests(unittest.TestCase):
    def setUp(self):
        self.x=Fixture();self.addCleanup(self.x.close)

    def test_before_fix_manager_check_rejects_custom_mirrored_stock_role(self):
        self.assertFalse(self.x.bridge.native_manager())
        with self.assertRaisesRegex(PermissionError,'Native manager'):
            self.x.f.only_for(self.x.bridge.NATIVE_ROLES)
        self.assertEqual(self.x.supervisor.get_action_centre()['counts']['signals'],0)

    def test_each_standard_and_copied_manager_matrix_is_supported_without_native_grant(self):
        for role in ('Stock Manager','Manufacturing Manager','Purchase Manager','System Manager',
                     'Kanban Stock Manager','CFG Kanban Stock Manager'):
            self.x.role(role)
            self.x.profile.erp_bridge_roles=[Row(erp_role=role,company='A')]
            actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
            self.assertIn(role,actor['roles'])
            self.assertNotIn('Stock Manager',self.x.f.get_roles('terminal'))

    def test_signal_read_only_matrix_uses_master_and_cycle_management_authority(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        self.assertFalse(model.allowed(self.x.meta('CFG Kanban Signal').permissions,actor['roles'],'write'))
        self.assertEqual(actor['action'],'Approve Signal')
        self.x.matrix['CFG Kanban Master'][self.x.current_role].remove('write')
        with self.assertRaises(PermissionError):self.x.submit()

    def test_missing_cycle_write_does_not_create_job(self):
        self.x.matrix['CFG Kanban Cycle'][self.x.current_role].remove('write')
        with self.assertRaises(PermissionError):self.x.submit()
        self.assertNotIn(self.x.bridge_job,self.x.e.data)

    def test_real_approval_and_gateway_run_under_custom_private_executor_without_native_manager_role(self):
        result=self.x.submit();self.x.execute(result)
        job=self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job'])
        self.assertEqual(job.state,'Completed',job.message)
        self.assertEqual(len(self.x.e.data.get('Work Order',{})),1)
        self.assertEqual(self.x.f.session.user,'terminal')
        self.assertIsNone(self.x.bridge.ACTOR.get())
        self.assertEqual(self.x.records[-1][1]['operator'],'EMP')
        self.assertEqual(self.x.records[-1][1]['terminal_user'],'terminal')
        self.assertNotIn('Stock Manager',self.x.f.get_roles('executor'))

    def test_duplicate_submit_and_duplicate_worker_do_not_repeat_erp_creation(self):
        first=self.x.submit();again=self.x.submit()
        self.assertEqual(first['supervisor_bridge_job'],again['supervisor_bridge_job'])
        self.assertEqual(len(self.x.queues),1)
        self.x.execute(first);self.x.execute(first)
        self.assertEqual(len(self.x.e.data['Work Order']),1)
        self.assertIn(('CFG Kanban Signal','SIGNAL'),self.x.locks)
        self.assertTrue(self.x.queues[0][1]['enqueue_after_commit'])

    def test_retry_cannot_change_cancellation_reason(self):
        self.x.submit('Cancel Signal',reason='Mistaken scan')
        with self.assertRaisesRegex(PermissionError,'different inputs'):
            self.x.submit('Cancel Signal',reason='Other reason')

    def test_unscanned_non_supervisor_or_missing_override_cannot_approve(self):
        with self.assertRaises(PermissionError):self.x.bridge.route_signal('Approve Signal','SIGNAL',None,'request-0000000000001')
        self.x.profile.kanban_role='Operator'
        with self.assertRaises(PermissionError):self.x.submit()
        self.x.profile.kanban_role='Supervisor';self.x.profile.can_override=0
        with self.assertRaises(PermissionError):self.x.submit()

    def test_company_date_role_disabled_and_bridge_enablement_are_authoritative(self):
        row=self.x.profile.erp_bridge_roles[0]
        for field,value in [('company','B'),('effective_from','2099-01-01'),('effective_until','2000-01-01')]:
            previous=row.get(field);row[field]=value
            with self.assertRaises(PermissionError):self.x.submit()
            row[field]=previous
        self.x.e.data['Role'][self.x.current_role].disabled=1
        with self.assertRaises(PermissionError):self.x.submit()
        self.x.e.data['Role'][self.x.current_role].disabled=0
        self.x.setup.allow_supervisor_panel=0
        with self.assertRaises(PermissionError):self.x.submit()

    def test_terminal_company_and_profile_operation_workstation_scope_are_preserved(self):
        self.x.allowed_companies=['B']
        with self.assertRaises(PermissionError):self.x.submit()
        self.x.allowed_companies=[]
        self.x.profile.allowed_operations=[Row(operation='Packing')]
        with self.assertRaises(PermissionError):self.x.submit()
        self.x.profile.allowed_operations=[];self.x.profile.allowed_workstations=[Row(workstation='WS')]
        with self.assertRaises(PermissionError):self.x.submit()

    def test_verification_only_supervisor_can_read_but_cannot_approve(self):
        self.x.profile.can_override=0
        actor=self.x.bridge._actor(self.x.profile,self.x.session,self.x.e.signal)
        self.assertTrue(actor)
        with self.assertRaises(PermissionError):self.x.submit()

    def test_worker_rechecks_revoked_role_scope_and_session_before_any_erp_write(self):
        result=self.x.submit();self.x.profile.erp_bridge_roles=[]
        self.x.execute(result)
        job=self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job'])
        self.assertEqual(job.state,'Denied');self.assertNotIn('Work Order',self.x.e.data)
        self.assertEqual(self.x.f.session.user,'terminal')

    def test_expired_or_switched_original_session_denies_queued_action(self):
        for field,value in [('active',0),('expires_on',self.x.now),('employee','OTHER')]:
            with self.subTest(field=field):
                self.x.session.active=1;self.x.session.expires_on=self.x.now+dt.timedelta(hours=1);self.x.session.employee='EMP'
                result=self.x.submit(key='request-'+field+'-0000000000000000')
                self.x.session[field]=value;self.x.execute(result)
                self.assertEqual(self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job']).state,'Denied')
        self.assertNotIn('Work Order',self.x.e.data)

    def test_disabled_employee_and_development_proxy_are_refused(self):
        self.x.e.data['Employee']['EMP'].status='Inactive'
        with self.assertRaises(PermissionError):self.x.submit()
        self.x.e.data['Employee']['EMP'].status='Active';self.x.session.development_proxy=1
        with self.assertRaises(PermissionError):self.x.submit()

    def test_executor_erp_permissions_remain_upper_bound_and_failed_post_rolls_back(self):
        result=self.x.submit();self.x.native_denied.add(('Work Order','create'))
        self.x.execute(result)
        job=self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job'])
        self.assertEqual(job.state,'Denied');self.assertFalse(self.x.e.data.get('Work Order'))
        self.assertEqual(self.x.e.signal.status,'Waiting Approval')
        self.assertEqual(job.private_error,'Private worker diagnostic')
        self.assertNotIn('private_error',self.x.bridge._public(job))

    def test_mirror_erp_permission_denial_cannot_be_rescued_by_broader_executor(self):
        self.x.matrix['Work Order'][self.x.current_role].remove('create')
        result=self.x.submit();self.x.execute(result)
        self.assertEqual(self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job']).state,'Denied')
        self.assertFalse(self.x.e.data.get('Work Order'))

    def test_result_rechecks_identity_and_revoked_authority(self):
        response=self.x.submit();self.x.execute(response)
        self.assertEqual(self.x.bridge.get_job(response['supervisor_bridge_job'],'SESSION-TOKEN')['state'],'Completed')
        self.x.session.name='OTHER-SESSION'
        with self.assertRaises(PermissionError):self.x.bridge.get_job(response['supervisor_bridge_job'],'SESSION-TOKEN')
        self.x.session.name='SESSION';self.x.profile.erp_bridge_roles=[]
        with self.assertRaises(PermissionError):self.x.bridge.get_job(response['supervisor_bridge_job'],'SESSION-TOKEN')

    def test_worker_is_not_an_http_or_arbitrary_method_gateway(self):
        result=self.x.submit()
        with self.assertRaises(PermissionError):self.x.bridge.execute_job(result['supervisor_bridge_job'])
        with self.assertRaises(PermissionError):self.x.submit('Delete User')
        self.assertFalse(self.x.bridge.private_authorized('Approve Signal','SIGNAL','forged'))

    def test_private_action_token_cannot_change_signal_or_action(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            self.assertTrue(self.x.bridge.private_authorized('Approve Signal','SIGNAL',actor['token']))
            for action,signal in [('Cancel Signal','SIGNAL'),('Approve Signal','OTHER')]:
                with self.assertRaises(PermissionError):self.x.bridge.private_authorized(action,signal,actor['token'])

    def test_native_manager_keeps_original_path_without_bridge_or_operator(self):
        self.x.native=True;self.x.setup.allow_supervisor_panel=0
        self.assertIsNone(self.x.bridge.route_signal('Approve Signal','SIGNAL',None))
        self.x.e.operator.approve_signal('SIGNAL')
        self.assertEqual(len(self.x.e.data['Work Order']),1)
        self.assertNotIn(self.x.bridge_job,self.x.e.data)

    def test_scoped_reader_projects_signal_without_native_terminal_read(self):
        reader=self.x.reads.Reader(self.x.profile,self.x.session)
        rows=self.x.supervisor._signal_actions(100,reader=reader)
        self.assertEqual([r['name'] for r in rows],['SIGNAL'])
        self.assertEqual(rows[0]['company'],'A');self.assertEqual(rows[0]['item_name'],'Product')
        self.assertFalse(self.x.has_permission('CFG Kanban Signal',user='terminal'))

    def test_reader_hides_wrong_company_expired_roles_and_restricted_fields(self):
        self.x.profile.erp_bridge_roles[0].company='B'
        self.assertFalse(self.x.supervisor._signal_actions(100,reader=self.x.reads.Reader(self.x.profile,self.x.session)))
        self.x.profile.erp_bridge_roles[0].company='A';self.x.fields_denied.add(('CFG Kanban Signal','requested_qty'))
        self.assertFalse(self.x.supervisor._signal_actions(100,reader=self.x.reads.Reader(self.x.profile,self.x.session)))

    def test_denial_hooks_do_not_grant_or_interfere_with_native_access(self):
        self.assertIsNone(self.x.masks.has_permission(self.x.e.signal))
        self.assertIsNone(self.x.masks.query_conditions('CFG Kanban Signal'))
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        marker=self.x.bridge.ACTOR.set(actor)
        try:
            self.assertFalse(self.x.masks.has_permission(self.x.e.signal))
            self.assertEqual(self.x.masks.query_conditions('CFG Kanban Signal'),'1=0')
        finally:self.x.bridge.ACTOR.reset(marker)

    def test_job_and_bridge_opt_in_metadata_are_private_and_default_off(self):
        path=ROOT/'cfg_kanban/doctype/cfg_kanban_permission_bridge/cfg_kanban_permission_bridge.json'
        settings=json.loads(path.read_text())
        self.assertEqual(next(f for f in settings['fields'] if f['fieldname']=='allow_supervisor_panel')['default'],'0')
        job=json.loads((ROOT/'cfg_kanban/doctype/cfg_kanban_supervisor_bridge_job/cfg_kanban_supervisor_bridge_job.json').read_text())
        self.assertTrue(all(not p.get('write') and not p.get('create') for p in job['permissions']))
        self.assertEqual({p['role'] for p in job['permissions']},{'System Manager'})

    def test_full_centre_returns_the_authorized_queue_and_per_row_actions(self):
        result=self.x.reads.action_centre('SESSION-TOKEN')
        self.assertEqual(result['permission_mode'],'Mirrored ERP Roles')
        self.assertEqual(result['operator']['employee'],'EMP')
        self.assertEqual(result['counts']['signals'],1)
        self.assertTrue(result['signals'][0]['can_approve'])
        self.assertEqual(result['service_verifications'],[])

    def test_verification_task_queue_retains_employee_assignment_visibility(self):
        task=self.x.e.add('CFG Kanban Task','TASK',company='A',task_name='Inspect',status='Awaiting Verification',
            assigned_employee='OTHER', responsible_role='Inspection', workstation=None, assigned_supervisor=None)
        self.x.profile.view_all_responsibilities=0
        self.x.profile.can_verify_tasks=0
        self.x.profile.responsibilities=[Row(responsibility='Inspection')]
        reader=self.x.reads.Reader(self.x.profile,self.x.session)
        self.assertEqual(self.x.supervisor._service_verifications(100,reader=reader),[])
        self.x.profile.view_all_responsibilities=1
        rows=self.x.supervisor._service_verifications(100,reader=self.x.reads.Reader(self.x.profile,self.x.session))
        self.assertEqual([r.name for r in rows],['TASK'])

    def test_cancel_is_routed_with_reason_through_the_existing_api(self):
        response=self.x.submit('Cancel Signal',reason='Mistaken scan')
        self.x.execute(response)
        job=self.x.e.get_doc(self.x.bridge_job,response['supervisor_bridge_job'])
        self.assertEqual(job.state,'Completed',job.message)
        self.assertEqual(self.x.e.signal.status,'Cancelled')
        self.assertEqual(self.x.records[-1][1]['notes'],'Mistaken scan')

    def test_changed_bridge_and_tampered_job_payload_are_denied_before_posting(self):
        result=self.x.submit();self.x.setup.modified='changed'
        self.x.execute(result)
        self.assertEqual(self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job']).state,'Denied')
        self.x.setup.modified='revision-one'
        other=self.x.submit(key='other-request-00000000001')
        self.x.e.get_doc(self.x.bridge_job,other['supervisor_bridge_job']).payload_json='{}'
        self.x.execute(other)
        self.assertEqual(self.x.e.get_doc(self.x.bridge_job,other['supervisor_bridge_job']).state,'Denied')
        self.assertNotIn('Work Order',self.x.e.data)

    def test_private_read_masks_reject_another_signal_cycle_or_company(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            for doctype,name,values in [('CFG Kanban Signal','OTHER',{}),('CFG Kanban Cycle','OTHER',{}),
                    ('Work Order','WO',{'company':'B'})]:
                doc=self.x.e.add(doctype,name,**values)
                with self.assertRaises(PermissionError):self.x.bridge.require(actor,doctype,'read',doc)
            condition=self.x.masks.query_conditions('CFG Kanban Signal')
            self.assertIn("'SIGNAL'",condition)
            self.assertIn("'MASTER'",condition)

    def test_mirrored_signal_restricted_output_fields_are_checked_on_direct_actions(self):
        self.x.fields_denied.add(('CFG Kanban Signal','erp_reference_name'))
        with self.assertRaises(PermissionError):self.x.submit()

    def test_result_requires_the_validated_browser_session(self):
        result=self.x.submit()
        with self.assertRaisesRegex(PermissionError,'browser or session'):
            self.x.bridge.get_job(result['supervisor_bridge_job'],'OTHER-BROWSER-TOKEN')

    def test_mirrored_system_manager_is_not_a_setup_or_user_administration_grant(self):
        setup=(ROOT/'services/permission_bridge.py').read_text()
        profile=(ROOT/'services/doctype_actions.py').read_text()
        self.assertIn("frappe.only_for('System Manager')",setup)
        self.assertNotIn('supervisor_bridge',setup)
        self.assertNotIn('User',self.x.masks.READ_TYPES)
        self.assertEqual(self.x.bridge.ACTIONS,{'Approve Signal','Cancel Signal'})

    def test_exact_route_summary_uses_company_and_driver_supervisor_scope(self):
        for doctype in ('CFG Kanban Route Change Request','CFG Kanban Delivery Trip'):
            self.x.matrix[doctype]={self.x.current_role:{'read'}}
        self.x.e.add('CFG Kanban Delivery Trip','TRIP',company='A')
        self.x.e.add('CFG Kanban Route Change Request','REQUEST',company='A',delivery_trip='TRIP',state='Pending')
        with patch.dict(sys.modules, {'cfg_kanban.services.supervisor_bridge_reads':self.x.reads}):
            result=self.x.supervisor.get_route_change_request('REQUEST','SESSION-TOKEN')
            self.assertEqual(result['name'],'REQUEST')
            self.x.profile.can_complete=0
            with self.assertRaises(PermissionError):self.x.supervisor.get_route_change_request('REQUEST','SESSION-TOKEN')

    def test_private_erp_source_from_another_cycle_is_refused(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.add('Work Order','OTHER-WO',company='A',cfg_kanban_cycle='OTHER-CYCLE')
        with self.assertRaisesRegex(PermissionError,'another Cycle'):
            self.x.bridge.require(actor,'Work Order','read',doc)

    def test_private_write_hook_still_blocks_restricted_fields_with_ignore_permissions(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.add('Work Order','NEW-WO',company='A',sensitive_cost=10)
        doc.is_new=lambda:True
        doc.flags.ignore_permissions=True
        self.x.fields_denied.add(('Work Order','sensitive_cost'))
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            with self.assertRaises(PermissionError):self.x.masks.validate_write(doc,'before_insert')

    def test_setup_workspace_exposes_admin_diagnostics_without_new_native_grants(self):
        workspace=json.loads((ROOT/'cfg_kanban/workspace/cfg_kanban_setup_and_permissions/cfg_kanban_setup_and_permissions.json').read_text())
        self.assertIn(self.x.bridge_job,{row.get('link_to') for row in workspace['links']})

    def test_task_exception_cannot_bypass_employee_visibility(self):
        self.x.matrix['CFG Kanban Exception']={self.x.current_role:{'read'}}
        self.x.e.add('CFG Kanban Task','PRIVATE-TASK',company='A',assigned_employee='OTHER',
            responsible_role='Inspection',status='In Progress',assigned_supervisor=None,workstation=None)
        self.x.e.add('CFG Kanban Exception','EXCEPTION',standalone_task='PRIVATE-TASK',status='Open',message='Private progress')
        self.x.profile.view_all_responsibilities=0
        self.x.profile.can_verify_tasks=0
        self.x.profile.responsibilities=[Row(responsibility='Inspection')]
        reader=self.x.reads.Reader(self.x.profile,self.x.session)
        self.assertEqual(self.x.supervisor._open_exceptions(100,reader=reader),[])

    def test_purchase_attention_is_reported_without_releasing_an_unauthorized_po(self):
        self.x.e.master.control_type='Purchase Replenishment'
        self.x.e.fail_insert='Purchase Order'
        result=self.x.submit();self.x.execute(result)
        job=self.x.e.get_doc(self.x.bridge_job,result['supervisor_bridge_job'])
        self.assertEqual(job.state,'Completed',job.message)
        info=json.loads(job.result_json)['purchase_execution']
        self.assertTrue(info['attention_required'])
        self.assertFalse(self.x.e.data.get('Purchase Order'))
        self.assertNotIn('error',info)

    def test_new_mirrored_writes_are_post_only(self):
        self.x.f.local.request=Row(method='GET')
        with self.assertRaisesRegex(PermissionError,'POST'):
            self.x.submit()
        self.assertNotIn(self.x.bridge_job,self.x.e.data)

    def test_native_executor_check_survives_ignore_permissions_flag(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.add('Work Order','NEW',company='A')
        doc.is_new=lambda:True
        doc.flags.ignore_permissions=True
        self.x.native_denied.add(('Work Order','create'))
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            with self.assertRaises(PermissionError):self.x.masks.validate_write(doc,'before_insert')

    def test_operator_entry_is_not_reused_from_another_private_worker(self):
        self.x.f.local.request=None
        with self.assertRaises(PermissionError):self.x.bridge._operator('SESSION-TOKEN')

    def test_even_an_explicit_mirrored_user_create_grant_cannot_turn_a_signal_into_setup(self):
        self.x.matrix['User']={self.x.current_role:{'read','write','create'}}
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.add('User','OTHER',enabled=1)
        doc.is_new=lambda:True
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            with self.assertRaisesRegex(PermissionError,'users, permissions or setup'):
                self.x.masks.validate_write(doc,'before_insert')

    def test_user_decision_touches_activity_but_result_poll_is_passive(self):
        response=self.x.submit()
        self.assertEqual(self.x.auth_checks[-1],{'action':'override','touch_activity':True})
        self.x.bridge.get_job(response['supervisor_bridge_job'],'SESSION-TOKEN')
        self.assertEqual(self.x.auth_checks[-1],{'action':None,'touch_activity':False})

    def test_readonly_command_matrix_does_not_require_a_browser_or_executor_crud_grant(self):
        self.x.matrix['CFG ERP Command'][self.x.current_role]={'read'}
        self.x.native_denied.add(('CFG ERP Command','create'))
        response=self.x.submit();self.x.execute(response)
        job=self.x.e.get_doc(self.x.bridge_job,response['supervisor_bridge_job'])
        self.assertEqual(job.state,'Completed',job.message)
        self.assertEqual(len(self.x.e.data.get('Work Order',{})),1)
        self.assertFalse(self.x.has_permission('CFG ERP Command','create',user='executor'))
        self.assertFalse(self.x.has_permission('CFG ERP Command','create',user='terminal'))

    def test_internal_command_exception_is_exact_and_cannot_post_arbitrary_erp_operations(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            doc=self.x.e.get_doc({'doctype':'CFG ERP Command','command_type':'Create Work Order',
                'source_signal':'SIGNAL','kanban_cycle':'CYCLE','created_by_system':1})
            self.assertTrue(self.x.bridge.internal_command(doc))
            for field,value in [('source_signal','OTHER'),('kanban_cycle','OTHER'),('command_type','Create Stock Entry'),('created_by_system',0)]:
                old=doc.get(field);doc[field]=value
                with self.assertRaises(PermissionError):self.x.bridge.internal_command(doc)
                doc[field]=old

    def test_transfer_release_can_create_only_its_exact_readonly_manifest_projection(self):
        self.x.e.master.update(control_type='Transfer',logistics_route='ROUTE')
        self.x.matrix['CFG Kanban Movement Manifest']={self.x.current_role:{'read'}}
        self.x.native_denied.add(('CFG Kanban Movement Manifest','create'))
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.get_doc({'doctype':'CFG Kanban Movement Manifest','source_signal':'SIGNAL',
            'kanban_cycle':'CYCLE','logistics_route':'ROUTE'})
        doc.is_new=lambda:True;doc.flags.ignore_permissions=True
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            self.x.masks.validate_write(doc,'before_insert')
            doc.kanban_cycle='OTHER'
            with self.assertRaises(PermissionError):self.x.masks.validate_write(doc,'before_insert')

    def test_system_command_creation_is_not_an_http_permission_override(self):
        doc=self.x.e.get_doc({'doctype':'CFG ERP Command','created_by_system':1})
        self.assertFalse(self.x.bridge.internal_command(doc))

    def test_internal_hook_does_not_accept_a_direct_unrelated_system_command(self):
        actor=self.x.bridge._signal_actor(self.x.profile,self.x.session,self.x.e.signal,'Approve Signal')
        doc=self.x.e.get_doc({'doctype':'CFG ERP Command','command_type':'Create Stock Entry',
            'source_signal':'SIGNAL','kanban_cycle':'CYCLE','created_by_system':1})
        self.x.f.local.request=None
        with self.x.bridge._private(actor):
            with self.assertRaises(PermissionError):self.x.masks.validate_write(doc,'before_insert')
