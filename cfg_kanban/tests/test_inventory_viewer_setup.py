"""Exercise the additive setup against native-permission utility adapters."""
import copy
import sys
import unittest
from unittest.mock import patch

from cfg_kanban.tests import test_inventory_report_routes as route_fixture
from cfg_kanban.tests.test_material_run_inventory_balance import AttrDict


class TestInventoryViewerSetup(unittest.TestCase):
    def setUp(self):
        self.env=route_fixture.TestInventoryReportRoutes();self.env.setUp();self.addCleanup(self.env.doCleanups)
        self.fx,self.f,self.routes=self.env.fx,self.env.f,self.env.routes
        helper=self.fx.load('cfg_kanban.services.read_permission_setup','services/read_permission_setup.py')
        self.helper_patch=patch.dict(sys.modules,{'cfg_kanban.services.read_permission_setup':helper})
        self.helper_patch.start();self.addCleanup(self.helper_patch.stop)
        self.setup=self.fx.load('inventory_setup_subject','services/inventory_viewer_setup.py')
        self.roles=set();self.custom={};self.calls=[];self.comments=[]
        self.standard={dt:[AttrDict(role='Stock Manager',permlevel=0,read=1,write=1,create=1)] for dt in self.fx.access.FIELDS}
        self.standard['Stock Entry']=[AttrDict(role='Stock Manager',read=1,create=1,write=1,submit=1,cancel=1,delete=1)]
        self.custom['Item']=[AttrDict(role='Custom Inventory Manager',read=1,permlevel=0,export=1)]
        self.original=copy.deepcopy((self.standard,self.custom))
        self.root=AttrDict(name=self.fx.access.REPORT,roles=[AttrDict(role='Stock Manager')],prepared_report=0)
        self.root.append=lambda field,row:self.root[field].append(AttrDict(row))
        self.root.save=lambda **kwargs:self.root
        self.custom_role=AttrDict(roles=[AttrDict(role='Stock Manager')])
        self.custom_role.append=lambda field,row:self.custom_role[field].append(AttrDict(row))
        self.custom_role.save=lambda **kwargs:self.custom_role
        self.f.get_hooks=lambda key: self.setup.CONTROLLERS if key=='override_doctype_class' else self.routes.OVERRIDES
        self.f.get_meta=lambda dt,**kwargs:AttrDict(permissions=self.custom.get(dt,self.standard.get(dt,[])))
        self.f.clear_cache=lambda **kwargs:None
        self.f.get_all=self.get_all
        self.f.get_doc=self.get_doc
        self.f.db.exists=lambda dt,name: (name in self.roles if dt=='Role' else name in self.fx.access.FIELDS if dt=='DocType' else False)
        self.original_get_value=self.f.db.get_value
        self.f.db.get_value=self.get_value
        self.f.db.set_value=lambda dt,name,key,value,**kwargs:self.fx.documents[name].__setitem__(key,value)
        self.f.permissions.setup_custom_perms=self.copy_permissions
        self.f.permissions.update_permission_property=self.update_permission
        self.perms=patch.dict(sys.modules,{'frappe.permissions':self.f.permissions});self.perms.start();self.addCleanup(self.perms.stop)
        self.fx.documents[self.fx.access.REPORT]=AttrDict(report_type='Script Report',reference_report=None,prepared_report=0)
        self.fx.documents['CUSTOM']=AttrDict(report_type='Custom Report',reference_report=self.fx.access.REPORT,prepared_report=1)
        self.fx.documents['OTHER']=AttrDict(report_type='Script Report',reference_report=None,prepared_report=1)

    def get_all(self,doctype,filters=None,fields=None,pluck=None,**kwargs):
        if doctype in ('DocPerm','Custom DocPerm'):
            source=self.standard if doctype=='DocPerm' else self.custom
            return [AttrDict(dict(row),parent=dt) for dt,rows in source.items() for row in rows if row.role==filters['role']]
        if doctype=='Custom Role':return ['CUSTOM-ROLE']
        if doctype=='Report':return [AttrDict(name=name,prepared_report=row.prepared_report) for name,row in self.fx.documents.items()]
        if doctype=='File':
            return [AttrDict({key:row.get(key) for key in fields}) for row in self.fx.files.values()
                    if all(row.get(key)==value for key,value in (filters or {}).items())]
        raise AssertionError(doctype)

    def get_doc(self,doctype,name=None):
        if isinstance(doctype,dict):
            if doctype['doctype']=='Role':
                doc=AttrDict(doctype);doc.insert=lambda **kwargs:self.roles.add(doc.role_name) or doc
                return doc
            self.assertEqual(doctype['doctype'],'Custom DocPerm')
            doc=AttrDict(export=1,read=1);doc.update(doctype)
            def insert(**kwargs):
                row=AttrDict({key:value for key,value in doc.items() if not callable(value)})
                self.custom[doc.parent].append(row);return doc
            doc.insert=insert;return doc
        if doctype=='Report':return self.root
        if doctype=='Custom Role':return self.custom_role
        if doctype=='File':return self.fx.files[name]
        raise AssertionError(doctype)

    def get_value(self,doctype,name,fields,**kwargs):
        if doctype=='Custom DocPerm':
            row=next((r for r in self.custom.get(name['parent'],[]) if all(r.get(k,0)==v for k,v in name.items() if k!='parent')),None)
            if not row:return None
            return AttrDict({key:row.get(key) for key in fields}) if kwargs.get('as_dict') else 'EXISTS'
        return self.original_get_value(doctype,name,fields,**kwargs)

    def copy_permissions(self,doctype):
        if not self.custom.get(doctype):self.custom[doctype]=copy.deepcopy(self.standard[doctype])

    def update_permission(self,doctype,role,level,right,value,*,validate=True,if_owner=0):
        self.assertFalse(validate);self.assertEqual(if_owner,0)
        self.calls.append(('update',doctype,role,right,value))
        next(row for row in self.custom[doctype] if row.role==role and not row.get('permlevel') and not row.get('if_owner'))[right]=value

    def test_role_grants_only_read_and_hu_report_and_never_stock_entry_or_user_roles(self):
        self.setup.ensure_viewer()
        self.assertEqual(self.roles,{self.fx.access.VIEWER})
        for doctype,rows in self.custom.items():
            viewer=[r for r in rows if r.role==self.fx.access.VIEWER]
            self.assertEqual(len(viewer),1)
            self.assertEqual(viewer[0].read,1)
            self.assertFalse(any(viewer[0].get(right) for right in self.setup.MUTATIONS))
            self.assertFalse(viewer[0].get('export'))
        self.assertNotIn('Stock Entry',self.custom)
        self.assertTrue(all(call[1] not in ('User','Has Role','Stock Entry') for call in self.calls))
        self.assertEqual([r.role for r in self.custom_role.roles],['Stock Manager',self.fx.access.VIEWER])

    def test_repeated_migration_preserves_custom_manager_permissions_and_adds_no_duplicates(self):
        self.setup.ensure_viewer();once=copy.deepcopy(self.custom);self.setup.ensure_viewer()
        self.assertEqual(self.custom,once)
        for dt,rows in self.custom.items():
            old=self.original[1].get(dt,self.original[0].get(dt,[]))
            self.assertEqual([dict(r) for r in rows if r.role!=self.fx.access.VIEWER],old)
        self.assertEqual([r.role for r in self.root.roles],['Stock Manager',self.fx.access.VIEWER])

    def test_existing_unsafe_viewer_role_is_rejected_before_adding_any_permission(self):
        self.standard['Stock Entry'].append(AttrDict(role=self.fx.access.VIEWER,create=1))
        with self.assertRaisesRegex(ValueError,'mutation permissions'):self.setup.ensure_viewer()
        self.assertEqual(self.calls,[])

    def test_losing_controller_or_entry_override_rejects_incomplete_fresh_only_installation(self):
        for key in ('override_doctype_class','override_whitelisted_methods'):
            original=self.f.get_hooks
            def hooks(name):
                result={k:([v] if isinstance(v,str) else list(v)) for k,v in original(name).items()}
                if name==key:result[next(iter(result))].append('other.app.override')
                return result
            self.f.get_hooks=hooks
            with self.subTest(key=key),self.assertRaises(ValueError):self.setup.ensure_viewer()
            self.f.get_hooks=original
        self.assertEqual(self.calls,[])

    def test_prior_compatible_overrides_are_kept_when_inventory_guards_win(self):
        original=self.f.get_hooks
        self.f.get_hooks=lambda key:{name:['other.previous',value] for name,value in original(key).items()}
        self.setup.ensure_viewer();self.assertTrue(self.roles)

    def test_legacy_public_cache_is_made_private_with_native_save_and_unchanged_bytes(self):
        self.fx.prepared['SAVED']=self.fx.access.REPORT
        file=AttrDict(name='CACHE',attached_to_doctype='Prepared Report',attached_to_name='SAVED',
                      is_private=0,file_url='/files/old.json.gz',content_hash='HASH')
        def save(**kwargs):
            self.assertTrue(self.routes.PRIVACY_REPAIR.get())
            self.assertEqual(self.env.controllers.CFGInventoryFile(file).get_content(),b'native-bytes')
            self.routes.protect_file(file)
            return file
        file.save=save;file.add_comment=lambda *args:self.comments.append(args)
        file.is_new=lambda:False;file.get_doc_before_save=lambda:None
        self.fx.files['CACHE']=file
        self.setup.ensure_viewer()
        self.assertEqual(file.is_private,1);self.assertEqual(file.content_hash,'HASH');self.assertTrue(self.comments)
        self.assertFalse(self.routes.PRIVACY_REPAIR.get())
        self.assertEqual(self.fx.documents['CUSTOM'].prepared_report,0)
        self.assertEqual(self.fx.documents['OTHER'].prepared_report,1)


if __name__=='__main__':unittest.main()
