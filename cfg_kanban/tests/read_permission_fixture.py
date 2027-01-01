"""Pinned native helper/default behavior with isolated permission persistence."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import types
from unittest.mock import patch

from cfg_kanban.tests.genealogy_fixture import Fixture, Row, ROLE


class NativeReadPermissionFixture:
    def __init__(self):
        self.fx=Fixture();self.f=self.fx.f
        self.roles=set();self.custom={};self.writes=[];self.validations=[];self.snapshots={};self.cache_clears=[]
        self.page_roles={};self.on_page_save=None
        self.on_insert=None;self.on_update=None;self.sequence=0
        self.helper=self.fx.load('read_permission_setup');self.setup=self.fx.load('genealogy_setup')
        self.standard={dt:deepcopy(self.fx.meta[dt].permissions) for dt in self.setup.READ_TYPES}
        for rows in self.standard.values():rows[:]=[row for row in rows if row.role not in self.setup.READ_ROLES]
        self.standard['Item'] += [Row(role=ROLE,permlevel=0,read=0,create=1,write=1,export=1),
            Row(role=ROLE,permlevel=1,read=1,write=0),Row(role=ROLE,permlevel=0,if_owner=1,read=1,write=1)]
        self.original=deepcopy(self.standard)
        self.defaults=json.loads((Path(__file__).parent/'fixtures/frappe_custom_docperm_defaults_v15.json').read_text())['defaults']
        self.f.get_meta=lambda dt,**kwargs:Row(permissions=self.custom.get(dt,self.standard[dt]))
        self.f.clear_cache=lambda **kwargs:self.cache_clears.append(kwargs)
        self.f.msgprint=lambda *args,**kwargs:None
        self.f.get_doc=self.doc;self.f.new_doc=lambda dt:self.doc(dict(doctype=dt))
        self.f.get_all=self.all
        self.f.db.exists=self.exists;self.f.db.get_value=self.value
        self.f.db.savepoint=self.savepoint;self.f.db.rollback=self.rollback
        table=types.ModuleType('frappe.query_builder')
        class Column:
            def __eq__(self,value):return ('name',value)
        table.DocType=lambda dt:Row(name=Column(),table=dt)
        self.f.qb=types.SimpleNamespace(update=lambda table:self.query(table))
        validator=types.ModuleType('frappe.core.doctype.doctype.doctype')
        validator.validate_permissions_for_doctype=lambda dt:self.validations.append(dt)
        self.fx.stack.enter_context(patch.dict(sys.modules,{table.__name__:table,validator.__name__:validator}))
        filename=Path(__file__).parent/'fixtures/frappe_read_permissions_v15.py'
        spec=importlib.util.spec_from_file_location('cfg_native_permission_helpers',filename)
        self.native=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.native)
        self.fx.stack.enter_context(patch.dict(sys.modules,{'frappe.permissions':self.native}))
    def close(self):self.fx.close()
    def exists(self,dt,scope):
        if dt=='Role':return scope in self.roles
        if dt=='DocType':return scope in self.standard
        if dt=='Custom DocPerm':return bool(self.custom.get(scope['parent']))
        raise AssertionError(dt)
    def all(self,dt,filters=None,fields=None,**kwargs):
        if dt=='Custom Role':
            assert filters=={'page':'material-genealogy'}
            return list(self.page_roles)
        assert dt=='DocPerm',dt
        return [Row(dict.fromkeys(self.helper.RIGHTS,0),permlevel=0,if_owner=0,
            parent=filters['parent'],parenttype='DocType',parentfield='permissions') | dict(row)
            for row in self.standard[filters['parent']]]
    def value(self,dt,filters,fields='name',as_dict=False,**kwargs):
        assert dt=='Custom DocPerm',dt
        row=next((r for r in self.custom.get(filters['parent'],[]) if all(r.get(k,0)==v for k,v in filters.items() if k!='parent')),None)
        if not row:return None
        if as_dict:return Row({k:row.get(k) for k in fields})
        return row.get(fields)
    def doc(self,values,name=None):
        if values=='Custom Role':
            data=Row(name=name,roles=deepcopy(self.page_roles[name]))
            data.append=lambda field,row:data[field].append(Row(row))
            def save(**kwargs):
                if self.on_page_save:self.on_page_save(data)
                self.page_roles[name]=deepcopy(data.roles)
                self.writes.append(('Custom Role',name,'roles',tuple(row.role for row in data.roles)))
                return data
            data.save=save
            return data
        assert isinstance(values,dict),values
        dt=values['doctype'];assert dt in ('Role','Custom DocPerm'),dt
        data=Row(self.defaults if dt=='Custom DocPerm' else {})
        data.update(dict(permlevel=0,if_owner=0));data.update(values)
        def insert(**kwargs):
            if dt=='Role':self.roles.add(data.role_name)
            else:
                self.sequence+=1
                stored=Row({k:v for k,v in data.items() if not callable(v)})
                stored['name']='CUSTOM-'+str(self.sequence)
                self.custom.setdefault(data.parent,[]).append(stored)
                self.writes.append((data.parent,stored.role,'insert',stored.name))
                if self.on_insert:self.on_insert(stored)
            return data
        data.insert=insert;data.save=insert;return data
    def query(self,table):
        assert table.table=='Custom DocPerm'
        f=self
        class Query:
            def set(self,right,value):self.right,self.value=right,value;return self
            def where(self,condition):self.name=condition[1];return self
            def run(self):
                for dt,rows in f.custom.items():
                    for row in rows:
                        if row.name==self.name:
                            row[self.right]=self.value;f.writes.append((dt,row.role,self.right,self.value))
                            if f.on_update:f.on_update(row)
        return Query()
    def savepoint(self,point):self.snapshots[point]=deepcopy((self.custom,self.roles,self.page_roles))
    def rollback(self,save_point):self.custom,self.roles,self.page_roles=deepcopy(self.snapshots[save_point])
