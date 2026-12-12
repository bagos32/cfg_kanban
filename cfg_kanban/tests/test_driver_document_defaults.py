"""Actual read-only route defaults with native/mirrored permission doubles."""
import copy
import datetime
import types
import unittest
from unittest.mock import Mock

from cfg_kanban.services import driver_bridge_policy as policy
from cfg_kanban.services import permission_bridge_model as roles
from cfg_kanban.tests.test_vehicle_overview import Row, load


class TestDriverDocumentDefaults(unittest.TestCase):
    def setUp(self):
        self.trip = Row(name='TRIP', company='A', driver='LEAD',
            assistant_drivers=[Row(employee='HELPER')])
        self.people = {key: Row(doctype='Sales Person', name=key, employee=employee,
            enabled=1, is_group=0, owner='office', commission_rate='PRIVATE', targets=['PRIVATE'])
            for key, employee in [('SP-LEAD', 'LEAD'), ('SP-HELPER', 'HELPER'), ('SP-OTHER', 'OTHER')]}
        self.fields = {name: Row(fieldname=name, permlevel=0) for name in ('employee', 'enabled')}
        self.meta = Row(permissions=[Row(role='Mirror', read=1, select=1)], get_field=self.fields.get)
        self.allowed = {'read', 'select'}; self.denied = set(); self.company_permissions = []
        self.calls = []
        self.f = Row(PermissionError=PermissionError, local=Row(request=object()), session=Row(user='terminal'),
            get_meta=lambda doctype:self.meta, get_all=Mock(side_effect=self.query),
            get_doc=lambda doctype,name:self.people[name], get_roles=lambda user:['Native'])
        self.f.permissions = Row(has_permission=self.permission,
            get_user_permissions=lambda user:{'Company':self.company_permissions},
            get_allowed_docs_for_doctype=lambda rows,doctype:[row['doc'] for row in rows])
        self.ns = load('services/driver_document_defaults.py', dict(frappe=self.f,
            deepcopy=copy.deepcopy, now_datetime=lambda:datetime.datetime(2026,12,12,14,37,22),
            policy=policy, roles=roles))
        self.mark = policy.ACTOR.set(None); self.addCleanup(policy.ACTOR.reset, self.mark)
        self.generic_mark = roles.ACTOR.set(None); self.addCleanup(roles.ACTOR.reset, self.generic_mark)

    def query(self, doctype, filters, fields, **kwargs):
        self.assertEqual(doctype, 'Sales Person'); self.assertEqual(fields, ['name', 'employee'])
        self.assertEqual(filters['is_group'], 0)
        return [Row(name=row.name, employee=row.employee) for row in self.people.values()
            if row.employee in filters['employee'][1] and not row.is_group
            and ('enabled' not in filters or row.enabled)]

    def permission(self, doctype, right, doc=None, user=None, raise_exception=True):
        self.assertFalse(raise_exception); self.assertEqual(doctype, 'Sales Person')
        self.calls.append((right, doc.name, user))
        return right in self.allowed and doc.name not in self.denied

    def requirements(self):
        return dict(doctype='Delivery Note', fields=[
            dict(scope='parent',fieldname='posting_time',fieldtype='Time',default=None),
            dict(scope='table',fieldname='sales_team',fields=[
                dict(fieldname='sales_person',fieldtype='Link',options='Sales Person'),
                dict(fieldname='allocated_percentage',fieldtype='Float')],default=[])])

    def defaults(self, req=None):
        return self.ns['delivery_note_requirements'](self.trip, req or self.requirements())

    def team(self):return self.defaults()['fields'][1]['default']

    def mirrored(self):
        actor = dict(trip=self.trip, roles=['Mirror'], setup=Row(execution_user='private'),
            session=Row(terminal_user='terminal'))
        policy.ACTOR.set(actor); self.f.local.request=None; self.f.session.user='private'
        return actor

    def test_now_and_55_45_come_from_site_clock_and_actual_assigned_crew(self):
        req=self.requirements(); result=self.defaults(req)
        self.assertEqual(result['fields'][0]['default'], '14:37:22')
        self.assertEqual(result['fields'][1]['default'], [
            {'sales_person':'SP-LEAD','allocated_percentage':55},
            {'sales_person':'SP-HELPER','allocated_percentage':45}])
        self.assertIsNone(req['fields'][0]['default']); self.assertEqual(req['fields'][1]['default'], [])
        self.assertNotIn('PRIVATE', str(result)); self.assertNotIn('SP-OTHER', str(result))
        self.assertEqual(self.f.get_all.call_args.kwargs['filters']['employee'], ['in',['LEAD','HELPER']])

    def test_driver_only_is_100_and_two_assistants_are_40_30_30(self):
        self.trip.assistant_drivers=[]; self.assertEqual(self.team()[0]['allocated_percentage'],100)
        self.trip.assistant_drivers=[Row(employee='HELPER'),Row(employee='SECOND')]
        self.people['SP-SECOND']=Row(self.people['SP-HELPER'],name='SP-SECOND',employee='SECOND')
        self.assertEqual([row['allocated_percentage'] for row in self.team()], [40,30,30])

    def test_rounding_totals_exactly_100_and_duplicates_do_not_change_the_split(self):
        for count in range(1,21):
            self.trip.assistant_drivers=[Row(employee='H'+str(i)) for i in range(count-1)]
            points=[round(row['allocated_percentage']*100) for row in self.team()]
            self.assertEqual(sum(points),10000)
            self.assertTrue(all(points[0]>value for value in points[1:]))
        self.trip.assistant_drivers=[Row(employee='LEAD'),Row(employee='HELPER'),Row(employee='HELPER')]
        self.assertEqual([row['allocated_percentage'] for row in self.team()],[55,45])

    def test_existing_team_and_existing_draft_are_preserved(self):
        req=self.requirements(); req['fields'][1]['default']=[dict(sales_person='MANUAL',allocated_percentage=100)]
        self.assertEqual(self.defaults(req)['fields'][1]['default'],req['fields'][1]['default'])
        self.f.get_all.assert_not_called()
        req['existing_draft']='DN-EXISTING'; self.assertEqual(self.defaults(req),req)

    def test_only_the_existing_missing_fields_are_defaulted(self):
        req=dict(doctype='Delivery Note',fields=[dict(scope='parent',fieldname='custom_note',default='Keep')])
        self.assertEqual(self.defaults(req),req); self.f.get_all.assert_not_called()

    def test_missing_or_ambiguous_mapping_keeps_blank_row_and_suggested_share(self):
        del self.people['SP-HELPER']
        result=self.defaults(); self.assertIsNone(result['fields'][1]['default'][1]['sales_person'])
        self.assertEqual(result['fields'][1]['default'][1]['allocated_percentage'],45)
        self.assertIn('HELPER',result['default_warnings'][0])
        self.people['DUPLICATE']=Row(self.people['SP-LEAD'],name='DUPLICATE')
        self.assertIsNone(self.team()[0]['sales_person'])

    def test_disabled_group_and_unmapped_schema_are_not_guessed(self):
        self.people['SP-HELPER'].enabled=0; self.assertIsNone(self.team()[1]['sales_person'])
        self.people['SP-HELPER'].enabled=1; self.people['SP-HELPER'].is_group=1
        self.assertIsNone(self.team()[1]['sales_person'])
        del self.fields['employee']; self.f.get_all.reset_mock()
        self.assertTrue(all(row['sales_person'] is None for row in self.team()))
        self.f.get_all.assert_not_called()

    def test_native_select_permission_is_sufficient_without_full_sales_person_read(self):
        self.allowed={'select'}; self.assertEqual(self.team()[0]['sales_person'],'SP-LEAD')
        self.denied.add('SP-LEAD'); self.assertIsNone(self.team()[0]['sales_person'])

    def test_mirror_select_and_executor_rights_both_apply(self):
        self.mirrored(); self.meta.permissions=[Row(role='Mirror',select=1)]
        self.assertEqual(self.team()[0]['sales_person'],'SP-LEAD')
        self.assertTrue(all(user=='private' for right,name,user in self.calls))
        self.denied.add('SP-HELPER'); self.assertIsNone(self.team()[1]['sales_person'])

    def test_broader_executor_rights_cannot_bypass_mirror_field_or_company_ceiling(self):
        self.mirrored(); self.meta.permissions=[]
        self.assertTrue(all(row['sales_person'] is None for row in self.team()))
        self.assertEqual(self.calls,[])
        self.meta.permissions=[Row(role='Mirror',read=1)]; self.fields['employee'].permlevel=1
        self.assertIsNone(self.team()[0]['sales_person']); self.fields['employee'].permlevel=0
        self.company_permissions=[{'doc':'B'}]; self.assertIsNone(self.team()[0]['sales_person'])

    def test_wrong_trip_or_public_executor_context_cannot_use_mirror_lookup(self):
        actor=self.mirrored(); actor['trip']=Row(name='OTHER',company='A')
        self.assertIsNone(self.team()[0]['sales_person'])
        actor['trip']=self.trip; self.f.local.request=object()
        self.assertIsNone(self.team()[0]['sales_person'])

    def test_an_unrelated_private_or_mobile_actor_cannot_borrow_native_lookup_rights(self):
        self.f.local.request=None; self.assertIsNone(self.team()[0]['sales_person'])
        self.f.local.request=object(); self.f.local.cfg_mobile_actor=Row(employee='OTHER')
        self.assertIsNone(self.team()[0]['sales_person'])
        self.f.local.cfg_mobile_actor=None; roles.ACTOR.set({'executor':'private'})
        self.assertIsNone(self.team()[0]['sales_person'])

    def test_no_driver_does_not_promote_an_assistant_to_lead_sales_person(self):
        self.trip.driver=None; result=self.defaults()
        self.assertEqual(result['fields'][1]['default'],[]); self.assertIn('driver',result['default_warnings'][0])

    def test_action_context_decorator_applies_to_prepared_and_open_sale_but_not_existing_draft(self):
        self.f.ValidationError=ValueError
        fn=load('services/driver_route_actions.py',dict(frappe=self.f))['_document_defaults']
        module=types.ModuleType('cfg_kanban.services.driver_document_defaults')
        module.delivery_note_requirements=self.ns['delivery_note_requirements']
        from unittest.mock import patch
        import sys
        with patch.dict(sys.modules,{module.__name__:module}):
            for open_sale in (False,True):
                context=dict(next_step='Create Delivery Note',open_sale=open_sale,requirements=self.requirements())
                self.assertEqual(fn(self.trip,context)['requirements']['fields'][1]['default'][0]['allocated_percentage'],55)
            context=dict(next_step='Await ERP',requirements=dict(self.requirements(),existing_draft='DN'))
            self.assertIs(fn(self.trip,context),context)


if __name__=='__main__':unittest.main()
