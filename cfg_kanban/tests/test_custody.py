"""Offline custody transactions and authorization. Native SQL/HTTP/device checks remain live acceptance."""
import ast
import contextlib
import contextvars
import copy
import datetime as dt
import hashlib
import functools
import json
from pathlib import Path
import re
import secrets
import sys
import threading
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)
    def __setattr__(self, key, value):
        self[key] = value
    def as_dict(self):
        return dict(self)


class ValidationError(ValueError):
    pass


def load(relative, namespace):
    tree = ast.parse((ROOT / relative).read_text())
    tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    module = types.ModuleType(relative.replace('/', '.'))
    module.__dict__.update(namespace)
    exec(compile(tree, relative, 'exec'), module.__dict__)
    return module


def datetime(value):
    return value if isinstance(value, dt.datetime) else dt.datetime.fromisoformat(str(value))


class DB:
    def __init__(self, environment):
        self.e = environment
        self.local = threading.local()
        self.locks = {}
        self.guard = threading.Lock()
    def savepoint(self, name):
        self.local.undo = []
    def remember(self, kind, name):
        previous = copy.deepcopy(self.e.docs.get(kind, {}).get(name))
        self.local.undo = getattr(self.local, 'undo', [])
        self.local.undo.append((kind, name, previous))
    def rollback(self, save_point=None):
        for kind, name, previous in reversed(getattr(self.local, 'undo', [])):
            if previous is None:
                self.e.docs.get(kind, {}).pop(name, None)
            else:
                self.e.docs[kind][name] = previous
        self.local.undo = []
        if not save_point:
            self.release()
    def release(self):
        for lock in reversed(getattr(self.local, 'held', [])):
            lock.release()
        self.local.held = []
        self.local.undo = []
    def commit(self):
        self.release()
    def get_single_value(self, doctype, field):
        return self.e.settings.get(field)
    def exists(self, doctype, filters):
        return bool(self.get_value(doctype, filters, 'name'))
    def get_value(self, doctype, filters, fields='name', as_dict=False, **kwargs):
        values = self.e.get_all(doctype, filters=filters if isinstance(filters, dict) else {'name': filters})
        if not values:
            return None
        row = values[0]
        if isinstance(fields, list):
            return Row({f: row.get(f) for f in fields}) if as_dict else tuple(row.get(f) for f in fields)
        return row.get(fields)
    def sql(self, query, args, as_dict=False):
        if 'recent.item = i.name' in query:
            latest={}
            for event in self.e.get_all(self.e.custody.EVENT,order_by='creation desc'):
                if event.item in args['items'] and event.item not in latest:
                    latest[event.item]=Row(item=event.item,event_type=event.event_type,occurred_on=event.occurred_on)
            return list(latest.values())
        kind = query.split('`tab', 1)[1].split('`', 1)[0]
        if kind == self.e.custody.ITEM:
            key = ('item', args[0])
        elif kind in (self.e.custody.LOAN,self.e.model.HANDOVER_DOC) and 'WHERE name=' in query:
            key = ('loan', args[0])
        else:
            key = None
        if key:
            with self.guard:
                lock = self.locks.setdefault(key, threading.RLock())
            lock.acquire()
            self.local.held = getattr(self.local, 'held', []) + [lock]
        if kind == self.e.custody.PERSON:
            item = self.e.docs[self.e.custody.ITEM].get(args[0])
            return copy.deepcopy(item.borrowers if item else [])
        filters = ({'open_item_key': args[0]} if 'WHERE open_item_key=' in query else
                   {'request_key': args[0]} if 'WHERE request_key=' in query else {'name': args[0]})
        return self.e.get_all(kind, filters=filters)


class Doc(Row):
    def __init__(self, environment, values, new=False):
        super().__init__(copy.deepcopy(values))
        object.__setattr__(self, '_environment', environment)
        object.__setattr__(self, '_new', new)
        object.__setattr__(self, '_before', copy.deepcopy(environment.docs.get(self.doctype, {}).get(self.name)))
    def is_new(self):
        return self._new
    def get_doc_before_save(self):
        return copy.deepcopy(self._before)
    def set(self, name, value):
        self[name] = [Row(r) for r in value] if isinstance(value, list) else value
    def update(self, *args, **kwargs):
        super().update(*args, **kwargs)
        return self
    def insert(self, **kwargs):
        e = self._environment
        if not self.name:
            with e.name_lock:
                e.counter += 1
                self.name = self.doctype.rsplit(' ', 1)[-1] + '-' + str(e.counter)
        return self.save(**kwargs)
    def save(self, **kwargs):
        e = self._environment
        if self.doctype in (e.custody.LOAN, e.custody.EVENT, e.model.HANDOVER_DOC):
            e.setup.guard_transaction(self)
        if self.doctype == e.custody.ITEM:
            e.setup.validate_item(self)
        unique = 'open_item_key' if self.doctype in (e.custody.LOAN,e.model.HANDOVER_DOC) else 'request_key' if self.doctype == e.custody.EVENT else 'scan_id'
        value = self.get(unique)
        if value and any(r.get(unique) == value and r.name != self.name for r in e.docs.get(self.doctype, {}).values()):
            raise ValueError('Unique identity collision')
        e.db.remember(self.doctype, self.name)
        self.creation = self.creation or e.now
        e.docs.setdefault(self.doctype, {})[self.name] = Row(copy.deepcopy(dict(self)))
        object.__setattr__(self, '_new', False)
        if self.doctype == e.custody.ITEM:
            e.setup.updated_item(self)
        return self
    def check_permission(self, permission):
        if self._environment.user != 'Administrator':
            raise PermissionError('Native Desk permission denied')


class Environment:
    def __init__(self):
        self.docs = {}
        self.now = dt.datetime(2026, 12, 10, 9)
        self.settings = {'enabled': 1, 'enable_take_return': 1, 'time_zone': 'Asia/Kuala_Lumpur'}
        self.counter = 0
        self.name_lock = threading.Lock()
        self.user = 'terminal'
        self.fail_audit = False
        self.audit = []
        self.allowed_companies = []
        self.db = DB(self)
        self.frappe = Row(db=self.db, get_doc=self.get_doc, get_all=self.get_all,
            throw=self.throw, only_for=self.only_for, session=Row(user='terminal'),
            DoesNotExistError=KeyError, PermissionError=PermissionError,
            as_json=lambda value: json.dumps(value, default=str, sort_keys=True),
            parse_json=lambda value: json.loads(value) if isinstance(value, str) else value,
            local=Row(request=None),log_error=lambda **kw:None,
            permissions=Row(get_user_permissions=lambda user: {'Company': []},
                get_allowed_docs_for_doctype=lambda restrictions,doctype:self.allowed_companies))
        common = dict(frappe=self.frappe, cint=lambda v:int(v or 0), now_datetime=lambda:self.now,
                      get_datetime=datetime, add_to_date=lambda date,**parts:date+dt.timedelta(**parts))
        import math
        self.model = load('services/custody_model.py', {'math': math})
        self.access = load('services/custody_access.py', {**common, 'model': self.model, 'contextlib':contextlib, 'contextvars':contextvars, 'functools':functools})
        canonical = lambda ns,*parts:hashlib.sha256(json.dumps([ns,*parts],sort_keys=True,default=str).encode()).hexdigest()
        self.custody = load('services/custody.py', {**common, 'access': self.access, 'model': self.model,
            'contextlib':contextlib,'contextvars':contextvars,'json':json,'re':re,'secrets':secrets,
            'canonical_key':canonical,'record':self.record,'require_operator':self.operator})
        from cfg_kanban.services import custody_scans
        self.custody.scans=custody_scans
        self.handover = load('services/custody_handover.py', {**common,'core':self.custody,'access':self.access,'model':self.model,
            'contextlib':contextlib,'contextvars':contextvars})
        self.custody.handover=self.handover
        self.assignment = load('services/custody_assignment.py', {**common,'core':self.custody,'access':self.access,'model':self.model})
        self.custody.assignment=self.assignment
        self.setup = load('services/custody_setup.py', {**common,'custody':self.custody,'access':self.access,'model':self.model,'secrets':secrets})
        self.tokens = {}
        for employee, role, groups, company in [('Aina','Operator',['Borrowers'],'C1'),('Kumar','Operator',['Borrowers'],'C1'),
             ('Farah','Operator',['Custodians'],'C1'),('Lim','Supervisor',['Supervisors'],'C1'),
             ('Outsider','Operator',[],'C1'),('OtherCompany','Operator',['Borrowers','Custodians','Supervisors'],'C2')]:
            self.add('Employee',employee,company=company,status='Active',employee_name=employee)
            self.add('CFG Kanban Operator Profile',employee,employee=employee,active=1,kanban_role=role,
                     can_start=1,can_complete=1,can_override=1,responsibilities=[Row(responsibility=r)for r in groups])
            self.tokens[employee]=Row(name='SESSION-'+employee,employee=employee,operator_profile=employee,active=1,development_proxy=0)
        self.add('Company','C1')
        self.add('Company','C2')
        for role in ('Borrowers','Custodians','Supervisors'):
            self.add('CFG Kanban Responsibility',role,active=1)
        self.add('CFG Kanban Card','HOME',card_type='Location Card',active=1,company='C1',card_number='Office-QR')
        self.add_item('KEY')
    def add(self, kind, name, **values):
        row = Row(doctype=kind,name=name,**values)
        self.docs.setdefault(kind,{})[name]=row
        return row
    def add_item(self, name, **values):
        base=dict(item_reference=name,display_name='Test '+name,company='C1',active=1,card_type=self.model.TYPE,
            home_point='Office Key Desk',borrower_responsibility='Borrowers',borrowers=[],custodian_employee='Farah',
            custodian_responsibility='Custodians',supervisor_responsibility='Supervisors',supervisor_can_receive=0,
            return_policy='Custodian Confirmation',allow_return_report=1,require_home_scan=0,home_location_card=None,
            due_policy='Fixed Minutes',due_minutes=60,availability='Available',state_revision=1,current_loan=None,
            hold_kind=None,scan_id=secrets.token_hex(16),allow_shift_handover=0,handover_expiry_minutes=30,
            assignment_review_days=90,assignment_acceptance_minutes=1440)
        base.update(values)
        base['qr_payload']=self.custody.PREFIX+base['scan_id']
        return self.add(self.custody.ITEM,name,**base)
    def get_doc(self, kind, name=None, **kwargs):
        if isinstance(kind,dict):
            return Doc(self,Row(kind),True)
        if getattr(self,'simulate_old_snapshot',False) and kind in (self.custody.LOAN,self.custody.EVENT,self.model.HANDOVER_DOC) and not kwargs.get('for_update'):
            raise KeyError('Old consistent snapshot cannot see the new row')
        if name not in self.docs.get(kind,{}):
            raise KeyError(name)
        return Doc(self,self.docs[kind][name])
    def get_all(self, kind, filters=None, fields=None, limit_page_length=None, order_by=None, **kwargs):
        if hasattr(self,'custody') and kind == self.custody.PERSON:
            rows=[Row(parent=i.name,parenttype=self.custody.ITEM,employee=p.employee) for i in self.docs[self.custody.ITEM].values() for p in i.borrowers]
        else:
            rows=[Row(copy.deepcopy(r))for r in self.docs.get(kind,{}).values()]
        for field,value in (filters or {}).items():
            if isinstance(value,list) and value[0]=='in':rows=[r for r in rows if r.get(field) in value[1]]
            elif isinstance(value,list) and value[0]=='<=':rows=[r for r in rows if r.get(field) is not None and r.get(field)<=value[1]]
            else:rows=[r for r in rows if r.get(field)==value]
        if order_by and 'desc' in order_by:
            rows.reverse()
        return rows[:limit_page_length] if limit_page_length else rows
    def throw(self, message, exception=ValidationError):
        raise exception(message)
    def only_for(self, role):
        if self.user!='Administrator':raise PermissionError('Administrator required')
    def operator(self, token, touch_activity=True):
        session=self.tokens.get(token)
        profile=self.get_doc('CFG Kanban Operator Profile',token) if session else None
        if not session or not session.active or not profile.active:
            raise PermissionError('Operator session is not active')
        return profile,session
    def record(self, *args, **kwargs):
        if self.fail_audit:raise RuntimeError('Synthetic audit failure')
        self.audit.append((args,kwargs))
    def perform(self, employee, action, item='KEY', request=None, expected=None, **values):
        current=self.docs[self.custody.ITEM][item]
        args=dict(item_name=item,action=action,expected_revision=current.state_revision,
                  expected_loan=current.current_loan,request_token=request or secrets.token_hex(16),
                  operator_session_token=employee,values=values)
        if expected:args.update(expected)
        try:
            result=self.custody.perform(**args)
            self.db.commit()
            return result,args
        except Exception:
            self.db.rollback()
            raise
    def replay(self,args):
        try:return self.custody.perform(**args)
        finally:self.db.commit()


class CustodyTests(unittest.TestCase):
    def setUp(self):
        self.e=Environment()
        authority=types.ModuleType('cfg_kanban.services.authority')
        authority.resolve_authorities=lambda *args,**kwargs:dict(roles=[])
        scans=types.ModuleType('cfg_kanban.services.doctype_action_runs')
        scans._scan_identity=lambda raw:raw
        self.patcher=patch.dict(sys.modules,{'cfg_kanban.services.authority':authority,'cfg_kanban.services.doctype_action_runs':scans})
        self.patcher.start();self.addCleanup(self.patcher.stop)
    def context(self, employee='Aina', item='KEY'):
        return self.e.custody.context(employee,item_name=item)
    def test_lookup_is_read_only_and_redacts_other_holders(self):
        self.assertEqual(self.context()['availability'],'Available')
        self.assertFalse(self.e.docs.get(self.e.custody.LOAN))
        self.e.perform('Aina','take')
        other=self.context('Kumar')
        self.assertEqual(other['availability'],'On Loan')
        self.assertIsNone(other['loan'])
        self.assertFalse(other['actions']['take'])
    def test_custodian_report_and_exact_receipt(self):
        first,_=self.e.perform('Aina','take')
        self.assertEqual(first['current']['loan']['holder'],'Aina')
        self.e.perform('Aina','report_return')
        self.assertEqual(self.context()['availability'],'Awaiting Return Confirmation')
        with self.assertRaises(PermissionError):self.e.perform('Aina','return')
        done,_=self.e.perform('Farah','return',handed_in_by='Aina')
        loan=self.e.docs[self.e.custody.LOAN][first['receipt']['loan']]
        self.assertEqual((loan.holder,loan.handed_in_by,loan.accepted_by),('Aina','Aina','Farah'))
        self.assertEqual(done['current']['availability'],'Available')
        self.assertEqual(self.e.custody.list_items('Aina')['rows'],[])
    def test_custodian_can_issue_and_receive_without_prior_report(self):
        result,_=self.e.perform('Farah','take',borrower='Kumar')
        self.assertEqual(result['current']['loan']['holder'],'Kumar')
        self.e.perform('Farah','return')
        loan=self.e.docs[self.e.custody.LOAN][result['receipt']['loan']]
        self.assertIsNone(loan.handed_in_by)
        self.assertEqual(loan.issued_by,'Farah')
    def test_other_employee_cannot_choose_borrower_or_read_details(self):
        with self.assertRaises(PermissionError):self.e.perform('Aina','take',borrower='Kumar')
        with self.assertRaises(PermissionError):self.context('Outsider')
        self.e.perform('Aina','take')
        with self.assertRaises(PermissionError):self.e.perform('Kumar','return')
        with self.assertRaises(PermissionError):self.e.custody.people('KEY','borrower','Kumar')
    def test_company_limits_and_revocation_apply_next_request(self):
        with self.assertRaises(PermissionError):self.context('OtherCompany')
        self.e.perform('Aina','take')
        self.e.allowed_companies=['C2']
        with self.assertRaises(PermissionError):self.context()
        self.e.allowed_companies=[]
        self.e.docs['CFG Kanban Operator Profile']['Aina'].responsibilities=[]
        with self.assertRaises(PermissionError):self.context()
        with self.assertRaises(PermissionError):self.e.perform('Aina','report_return')
    def test_take_and_return_replays_do_not_touch_later_loan(self):
        first,take=self.e.perform('Aina','take')
        repeated=self.e.replay(take)
        self.assertTrue(repeated['replayed'])
        done,returned=self.e.perform('Farah','return')
        second,_=self.e.perform('Kumar','take')
        replay=self.e.replay(returned)
        self.assertEqual(replay['receipt']['loan'],first['receipt']['loan'])
        self.assertEqual(replay['current']['loan']['name'],second['receipt']['loan'])
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),2)
    def test_stale_return_and_changed_payload_are_rejected(self):
        result,take=self.e.perform('Aina','take')
        old=dict(expected_revision=self.context('Farah')['state_revision'],expected_loan=result['receipt']['loan'])
        self.e.perform('Farah','return');self.e.perform('Kumar','take')
        with self.assertRaisesRegex(ValidationError,'changed since'):self.e.perform('Farah','return',expected=old)
        changed=dict(take,values={'borrower':'Kumar'})
        with self.assertRaises(PermissionError):self.e.replay(changed)
    def test_retry_uses_current_event_and_loan_reads_after_waiting_for_item(self):
        first,args=self.e.perform('Aina','take')
        self.e.simulate_old_snapshot=True
        replay=self.e.replay(args)
        self.assertTrue(replay['replayed'])
        self.assertEqual(replay['current']['loan']['name'],first['receipt']['loan'])
    def test_concurrent_checkout_commits_exactly_one_loan(self):
        barrier=threading.Barrier(2);results=[]
        def work(employee):
            barrier.wait()
            try:
                self.e.perform(employee,'take',expected={'expected_revision':1,'expected_loan':None})
                results.append('taken')
            except ValidationError:results.append('conflict')
        threads=[threading.Thread(target=work,args=(name,))for name in ('Aina','Kumar')]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertEqual(sorted(results),['conflict','taken'])
        self.assertEqual(len(self.e.docs[self.e.custody.LOAN]),1)
    def test_audit_failure_rolls_back_item_loan_and_event(self):
        original=copy.deepcopy(self.e.docs[self.e.custody.ITEM]['KEY'])
        self.e.fail_audit=True
        with self.assertRaises(RuntimeError):self.e.perform('Aina','take')
        self.assertEqual(self.e.docs[self.e.custody.ITEM]['KEY'],original)
        self.assertFalse(self.e.docs.get(self.e.custody.LOAN))
        self.assertFalse(self.e.docs.get(self.e.custody.EVENT))
    def test_policy_is_snapshotted_and_lost_recovery_keeps_accountability(self):
        result,_=self.e.perform('Aina','take')
        item=self.e.docs[self.e.custody.ITEM]['KEY'];item.due_minutes=10;item.return_policy='Self-service Return'
        self.e.perform('Lim','lost',reason='Physical item missing')
        held=self.context('Lim')
        self.assertEqual(held['availability'],'Unavailable')
        self.assertEqual(held['loan']['return_policy'],'Custodian Confirmation')
        self.assertEqual(datetime(held['due_on']),self.e.now+dt.timedelta(minutes=60))
        with self.assertRaises(PermissionError):self.e.perform('Kumar','take')
        with self.assertRaises(ValidationError):self.e.perform('Lim','recover',reason='Found',physical_verified=False,loan_disposition='Keep Current Loan')
        self.e.perform('Lim','recover',reason='Found with holder',physical_verified=True,loan_disposition='Keep Current Loan')
        self.assertEqual(self.context()['availability'],'On Loan')
        self.assertEqual(self.context()['loan']['name'],result['receipt']['loan'])
    def test_supervisor_needs_explicit_receiving_authority_to_close_recovery(self):
        self.e.perform('Aina','take');self.e.perform('Lim','damaged',reason='Broken ring')
        with self.assertRaises(PermissionError):self.e.perform('Lim','recover',reason='Repaired',physical_verified=True,loan_disposition='Confirm Physical Return')
        self.e.docs[self.e.custody.ITEM]['KEY'].supervisor_can_receive=1
        result,_=self.e.perform('Lim','recover',reason='Repaired and received',physical_verified=True,loan_disposition='Confirm Physical Return')
        self.assertEqual(result['current']['availability'],'Available')
    def test_self_service_home_card_and_wrong_person(self):
        self.e.add_item('RADIO',return_policy='Self-service Return',due_policy='No Deadline',require_home_scan=1,home_location_card='HOME')
        self.e.perform('Aina','take',item='RADIO')
        with self.assertRaises(PermissionError):self.e.perform('Kumar','return',item='RADIO',location_scan='HOME')
        with self.assertRaises(ValidationError):self.e.perform('Aina','return',item='RADIO',location_scan='WRONG')
        result,_=self.e.perform('Aina','return',item='RADIO',location_scan='Office-QR')
        self.assertEqual(result['current']['availability'],'Available')
    def test_due_order_pending_return_and_undated(self):
        self.e.add_item('UNDATED',due_policy='No Deadline');self.e.add_item('EARLY',due_minutes=10)
        self.e.perform('Aina','take');self.e.perform('Aina','take',item='UNDATED');self.e.perform('Aina','take',item='EARLY')
        self.e.now+=dt.timedelta(minutes=20);self.e.perform('Aina','report_return',item='EARLY')
        mine=self.e.custody.list_items('Aina')['rows']
        self.assertEqual([r['item']for r in mine],['EARLY','KEY','UNDATED'])
        self.assertTrue(mine[0]['overdue']);self.assertFalse(mine[-1]['overdue'])
        self.assertEqual([r['item']for r in self.e.custody.list_items('Farah',mode='Overdue')['rows']],['EARLY'])
    def test_custodian_reassignment_is_audited_and_uses_exact_loan(self):
        result,_=self.e.perform('Aina','take')
        self.e.perform('Lim','reassign_custodian',reason='Cover office absence',custodian_employee='Kumar')
        self.e.perform('Kumar','return')
        loan=self.e.docs[self.e.custody.LOAN][result['receipt']['loan']]
        self.assertEqual(loan.accepted_by,'Kumar')
        self.assertEqual(json.loads(loan.policy_json)['custodian_employee'],'Farah')
    def test_disabled_feature_unknown_identity_wrong_type_and_foreign_fields(self):
        with self.assertRaises(PermissionError):self.e.custody.context('Aina',scan_value=self.e.custody.PREFIX+'0'*32)
        with self.assertRaises(ValidationError):self.e.perform('Aina','take',provider='external')
        self.e.settings['enable_take_return']=0
        with self.assertRaises(PermissionError):self.context()
        self.e.settings['enable_take_return']=1
        self.e.docs[self.e.custody.ITEM]['KEY'].card_type='Reservation'
        with self.assertRaises(PermissionError):self.context()
    def test_direct_transaction_edits_and_deletion_are_denied(self):
        result,_=self.e.perform('Aina','take')
        doc=self.e.get_doc(self.e.custody.LOAN,result['receipt']['loan'])
        with self.assertRaises(PermissionError):doc.save()
        with self.assertRaises(ValidationError):self.e.setup.prevent_delete(doc)
    def test_replacement_rotates_qr_without_losing_active_loan(self):
        self.e.perform('Aina','take')
        original=self.e.docs[self.e.custody.ITEM]['KEY'].qr_payload
        self.e.user=self.e.frappe.session.user='Administrator'
        try:self.e.setup.replace_identity('KEY','Compromised printed label')
        finally:self.e.db.commit();self.e.user=self.e.frappe.session.user='terminal'
        with self.assertRaises(PermissionError):self.e.custody.context('Aina',scan_value=original)
        self.assertEqual(self.context()['loan']['holder'],'Aina')
    def test_supervised_due_correction_retains_original_deadline(self):
        result,_=self.e.perform('Aina','take')
        self.e.perform('Lim','correct_due',reason='Approved extra hour',due_on='2026-12-10 11:00:00')
        loan=self.e.docs[self.e.custody.LOAN][result['receipt']['loan']]
        self.assertEqual(loan.initial_due_on,self.e.now+dt.timedelta(minutes=60))
        self.assertEqual(loan.due_on,dt.datetime(2026,12,10,11))

    def test_history_is_exact_loan_scoped_and_records_receiving_actors(self):
        self.e.perform('Aina','take')
        self.e.perform('Farah','return',handed_in_by='Aina')
        second,_=self.e.perform('Kumar','take')
        own=self.e.custody.history('KEY','Aina')
        self.assertEqual({r['holder_name'] for r in own},{'Aina'})
        self.assertTrue(any(r['accepted_by_name']=='Farah' and r['handed_in_name']=='Aina' for r in own))
        self.assertNotIn(second['receipt']['loan'],{r['loan'] for r in own})
        self.assertEqual({r['holder_name'] for r in self.e.custody.history('KEY','Farah')},{'Aina','Kumar'})
        loan=self.e.get_doc(self.e.custody.LOAN,second['receipt']['loan'])
        self.e.custody._event(self.e.get_doc(self.e.custody.ITEM,'KEY'),loan,'Configuration Updated',
                             details={'policy':{'borrowers':['Outsider']},'due_on':'2026-12-10 12:00:00'})
        projected=self.e.custody.history('KEY','Kumar')
        self.assertFalse(any('details_json' in row or 'policy' in row['details'] for row in projected))
        self.assertTrue(any(row['details'].get('due_on')=='2026-12-10 12:00:00' for row in projected))

    def test_batched_lists_reuse_scope_only_inside_one_request(self):
        for number in range(60):self.e.add_item('KEY-'+str(number))
        original=self.e.db.get_value;employee_reads=[]
        def counted(kind,*args,**kwargs):
            if kind=='Employee':employee_reads.append(args[0])
            return original(kind,*args,**kwargs)
        self.e.db.get_value=counted
        self.assertEqual(len(self.e.custody.list_items('Aina',mode='Available Items')['rows']),61)
        self.assertEqual(employee_reads,['Aina'])
        self.e.allowed_companies=['C2']
        self.assertEqual(self.e.custody.list_items('Aina',mode='Available Items')['rows'],[])
        self.assertIsNone(self.e.access.READS.get())

    def test_named_borrowers_are_included_without_role_and_outsiders_filter_silently(self):
        item=self.e.docs[self.e.custody.ITEM]['KEY']
        item.borrower_responsibility=None;item.borrowers=[Row(employee='Aina')]
        self.assertEqual(len(self.e.custody.list_items('Aina',mode='Available Items')['rows']),1)
        with patch.object(self.e.access,'deny',side_effect=AssertionError('A list filter must not emit permission messages')):
            self.assertEqual(self.e.custody.list_items('Outsider',mode='Available Items')['rows'],[])
        self.assertFalse(self.e.custody.list_items('Kumar',mode='Available Items')['rows'])

    def test_latest_action_is_display_safe_and_changes_with_exact_loan(self):
        self.e.perform('Aina','take');self.e.perform('Aina','report_return')
        row=self.e.custody.list_items('Farah',mode='Open Loans')['rows'][0]
        self.assertEqual(row['last_action']['event_type'],'Report Returned')
        self.assertEqual(set(row['last_action']),{'event_type','occurred_on'})
        self.assertEqual(row['loan']['issued_on'],self.e.now)
        self.e.docs['CFG Kanban Responsibility']['Borrowers'].active=0
        with self.assertRaises(PermissionError):self.context()

    def test_structured_item_selector_cannot_replace_an_exact_identity(self):
        with self.assertRaises(PermissionError):self.e.custody.context('Aina',item_name={'company':'C1'})
        with self.assertRaises(PermissionError):self.e.custody.perform({'company':'C1'},'take',1,None,'exact-request-0000001','Aina')
        self.assertFalse(self.e.docs.get(self.e.custody.LOAN))


if __name__ == '__main__':
    unittest.main()
