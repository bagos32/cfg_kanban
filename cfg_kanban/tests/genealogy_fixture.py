"""SQLite/native-permission adapters for actual genealogy code; not Bench acceptance."""
from contextlib import ExitStack
from datetime import date, datetime, timedelta
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ROLE = 'CFG Kanban Stock User'
DRIVER_ROLE = 'CFG Driver Route Operator'


class Row(dict):
    def __getattr__(self, key): return self.get(key)
    def __setattr__(self, key, value): self[key] = value
    def as_dict(self): return dict(self)


class Meta:
    def __init__(self, data):
        self.name=data['name'];self.fields=[Row(row) for row in data.get('fields', [])]
        self.permissions=[Row(row) for row in data.get('permissions', [])]
        self.istable=data.get('istable',0)
    def get_field(self, key):return next((row for row in self.fields if row.fieldname==key),None)
    def has_field(self, key):return self.get_field(key) is not None


class Fixture:
    def __init__(self):
        self.stack=ExitStack();self.db=sqlite3.connect(':memory:');self.stack.callback(self.db.close)
        self.now=datetime(2026,12,31,10);self.meta={};self.documents={};self.denied=set();self.field_denials={};self.native_calls=[];self.stock_writes=[]
        self.cache_data={};self.native_roles={'stock-a':[ROLE],'manager':['Stock Manager'],'terminal':['Kanban Terminal'],'executor':['Stock Manager',ROLE]}
        self.user_permissions={'stock-a':{'Company':[Row(doc='A',applicable_for=None)]}}
        self.f=types.ModuleType('frappe');f=self.f
        f._dict=Row;f._=lambda text:text;f.whitelist=lambda *a,**k:lambda fn:fn
        f.PermissionError=PermissionError;f.ValidationError=ValueError;f.DoesNotExistError=KeyError
        f.throw=self.throw;f.clear_messages=lambda:None;f.parse_json=lambda v:json.loads(v) if isinstance(v,str) else v
        f.get_roles=lambda user=None:list(self.native_roles.get(user or f.session.user,[]))
        f.get_meta=lambda dt,**kwargs:self.meta[dt];f.get_doc=self.doc;f.get_all=self.all
        f.has_permission=self.has_permission
        f.session=Row(user='stock-a',sid='BROWSER-A')
        f.local=Row(request=Row(path='/api/method/cfg_kanban.services.genealogy.get_handling_unit_genealogy'),
            session_obj=Row(user='stock-a',sid='BROWSER-A'),form_dict=Row())
        f.cache=types.SimpleNamespace(get_value=self.cache_data.get,set_value=self.cache_set)
        f.permissions=types.SimpleNamespace(get_user_permissions=lambda user:self.user_permissions.get(user,{}),
            get_allowed_docs_for_doctype=lambda rows,dt:[r['doc'] for r in rows if not r.get('applicable_for') or r['applicable_for']==dt])
        f.db=types.SimpleNamespace(sql=self.sql,get_value=self.value,exists=self.exists,table_exists=lambda dt:dt in self.meta,
                                   get_single_value=lambda dt,field:30)
        utils=types.ModuleType('frappe.utils');utils.getdate=lambda v=None:date.fromisoformat(str(v)[:10]) if v else self.now.date()
        utils.get_datetime=self.datetime;utils.now_datetime=lambda:self.now;utils.cint=lambda v:int(v or 0)
        utils.add_to_date=lambda value,minutes=0,**k:self.datetime(value)+timedelta(minutes=minutes)
        model=types.ModuleType('frappe.model');model.get_permitted_fields=self.permitted
        self.stack.enter_context(patch.dict(sys.modules,{'frappe':f,'frappe.utils':utils,'frappe.model':model}))
        self._schemas();self._seed()
        driver=types.ModuleType('cfg_kanban.services.driver_bridge_policy');driver.ACTOR=types.SimpleNamespace(get=lambda:None)
        mobile=types.ModuleType('cfg_kanban.services.mobile_identity');mobile.ACTOR=types.SimpleNamespace(get=lambda:None);mobile.worker_operator=lambda *a,**k:None
        resolver=types.ModuleType('cfg_kanban.services.logistics_foundation')
        def resolve(value):
            name=self.value('CFG Kanban Handling Unit',{'handling_unit_id':value}) or self.value('CFG Kanban Handling Unit',{'opaque_token':value})
            return {'identity_type':'Handling Unit','name':name} if name else None
        resolver.resolve_logistics_scan=resolve
        self.stack.enter_context(patch.dict(sys.modules,{driver.__name__:driver,mobile.__name__:mobile,resolver.__name__:resolver}))
        self.auth=self.load('operator_auth');self.access=self.load('genealogy_access');self.graph=self.load('genealogy_graph')
        self.evidence=self.load('genealogy_evidence');self.cert=self.load('genealogy_certificate_evidence')
        self.printing=self.load('genealogy_printing');self.overview=self.load('genealogy_overview');self.history=self.load('genealogy_history');self.service=self.load('genealogy')

    def close(self):self.stack.close()
    @staticmethod
    def throw(message,exception=ValueError):raise exception(message)
    @staticmethod
    def datetime(value):return value if isinstance(value,datetime) else datetime.fromisoformat(str(value))
    def cache_set(self,key,value,**kwargs):self.cache_data[key]=value

    def load(self,name):
        fullname='cfg_kanban.services.'+name;spec=importlib.util.spec_from_file_location(fullname,ROOT/'services'/(name+'.py'))
        module=importlib.util.module_from_spec(spec)
        self.stack.enter_context(patch.dict(sys.modules,{fullname:module}));spec.loader.exec_module(module)
        import cfg_kanban.services as package
        self.stack.enter_context(patch.object(package,name,module,create=True));return module

    def _schemas(self):
        for path in (ROOT/'cfg_kanban/doctype').glob('*/*.json'):
            data=json.loads(path.read_text());self.meta[data['name']]=Meta(data)
        extra={
          'Company':['company_name','abbr'], 'Warehouse':['company'], 'Item':['item_name','stock_uom','is_stock_item'], 'UOM':[], 'Batch':['item','expiry_date'],
          'Role':['disabled','role_name'], 'User':['enabled','user_type'], 'Employee':['company','status'],
          'Work Order':['company','production_item','qty','produced_qty','status'],
          'Job Card':['company','work_order','operation','status'],
          'Stock Entry':['company','docstatus','purpose','work_order','job_card','cfg_kanban_job_card','posting_date','posting_time','fg_completed_qty','basic_rate'],
          'Purchase Receipt':['company','docstatus'], 'Delivery Note':['company','docstatus']}
        for dt,fields in extra.items():
            self.meta[dt]=Meta(dict(name=dt,fields=[dict(fieldname=key,fieldtype='Data') for key in fields],
                permissions=[dict(role='Stock Manager',read=1)]))
        for dt in ('Company','Warehouse','Item','UOM','Batch'):
            for role in (ROLE, DRIVER_ROLE):
                self.meta[dt].permissions.append(Row(role=role,read=1))
        role_read=['CFG Kanban Handling Unit','CFG Kanban Handling Unit Quantity Ledger','CFG Kanban Material Trace',
          'CFG Kanban Container Content','CFG Kanban Handling Unit Serial','CFG Kanban Movement Manifest','CFG Kanban Delivery Allocation',
          'CFG Kanban Delivery Session','CFG Process Certificate Set','CFG Process Certificate Type','CFG Process Certificate','CFG Process Certificate Run',
          'CFG Certificate Input','CFG Certificate Output','CFG Certificate Process Progress','CFG Kanban Process Execution',
          'CFG Kanban Operation Material Run','CFG Kanban Operation Material Draw','CFG Kanban Operation Progress','CFG Kanban Output Declaration']
        for dt in role_read:
            for role in (ROLE, DRIVER_ROLE):self.meta[dt].permissions.append(Row(role=role,read=1,permlevel=0))
        for dt,meta in self.meta.items():
            columns={'name','owner','creation','modified','docstatus','parent','parenttype','parentfield'}|{f.fieldname for f in meta.fields}
            self.db.execute('create table `tab'+dt+'` ('+','.join('`'+k+'` text' for k in sorted(columns))+')')

    def put(self,dt,name,**values):
        values=dict(name=name,owner='stock-a',**values)
        cols=list(values);self.db.execute('insert into `tab'+dt+'` ('+','.join('`'+c+'`' for c in cols)+') values ('+','.join('?' for _ in cols)+')',
            [json.dumps(v) if isinstance(v,(dict,list)) else str(v) if isinstance(v,(datetime,date)) else v for v in values.values()])
        self.documents.pop((dt,name),None)

    def update(self,dt,name,**values):
        self.db.execute('update `tab'+dt+'` set '+','.join('`'+k+'`=?' for k in values)+' where name=?',(*values.values(),name))
        self.documents.pop((dt,name),None)

    def sql(self,sql,values=(),as_dict=False,**kwargs):
        assert sql.lstrip().lower().startswith(('select','with')),sql
        if not isinstance(values,(tuple,list)):values=(values,)
        cursor=self.db.execute(sql.replace('%s','?'),values)
        rows=[Row(zip([c[0] for c in cursor.description],r)) for r in cursor.fetchall()]
        return rows if as_dict else [tuple(row.values()) for row in rows]

    def filters(self,filters):
        values=[];parts=[]
        for field,value in (filters.items() if isinstance(filters,dict) else ((r[0],r[1:]) for r in filters or [])):
            if isinstance(value,(list,tuple)):
                op,value=value
                if op in ('in','not in'):
                    parts.append('`'+field+'` '+op+' ('+','.join('?' for _ in value)+')' if value else ('1=0' if op=='in' else '1=1'));values.extend(value)
                elif op=='is':parts.append('coalesce(`'+field+'`,\'\') '+('!=' if value=='set' else '=')+"''")
                else:parts.append('cast(`'+field+'` as real) '+op+' ?' if isinstance(value,(int,float)) else '`'+field+'` '+op+' ?');values.append(value)
            else:parts.append('`'+field+'`=?');values.append(value)
        return parts,values

    def all(self,dt,filters=None,or_filters=None,fields=None,pluck=None,limit_page_length=20,limit_start=0,order_by=None,group_by=None,**kwargs):
        parts,values=self.filters(filters);other,extra=self.filters(or_filters)
        if other:parts.append('('+' or '.join(other)+')');values+=extra
        sql='select '+','.join(fields or [pluck or 'name'])+' from `tab'+dt+'`'
        if parts:sql+=' where '+' and '.join(parts)
        if group_by:sql+=' group by '+group_by
        if order_by:sql+=' order by '+order_by
        if limit_page_length:sql+=' limit '+str(limit_page_length)+' offset '+str(limit_start or 0)
        rows=self.sql(sql,values,as_dict=True)
        return [row.get(pluck) for row in rows] if pluck else rows

    def value(self,dt,name,fields='name',as_dict=False,**kwargs):
        rows=self.all(dt,filters=name if isinstance(name,dict) else {'name':name},fields=[fields] if isinstance(fields,str) else fields,limit_page_length=1)
        if not rows:return None
        return rows[0] if as_dict else rows[0].get(fields) if isinstance(fields,str) else tuple(rows[0].get(f) for f in fields)

    def exists(self,dt,name):
        if dt=='DocType':return name if name in self.meta else None
        return self.value(dt,name) if dt in self.meta else None

    def doc(self,dt,name):
        key=(dt,name)
        if key not in self.documents:
            cursor=self.db.execute('select * from `tab'+dt+'` where name=?',(name,));row=cursor.fetchone()
            if row is None:raise KeyError(name)
            data=Row(zip([c[0] for c in cursor.description],row));data.doctype=dt
            for field in self.meta[dt].fields:
                if field.fieldtype in ('Check','Int','Float','Currency','Percent') and data.get(field.fieldname) is not None:
                    data[field.fieldname]=float(data[field.fieldname]) if field.fieldtype not in ('Check','Int') else int(data[field.fieldname])
            for key_name in ('active','enabled','disabled','development_proxy'):
                if data.get(key_name) is not None:data[key_name]=int(data[key_name])
            for key_name in ('allowed_operations','allowed_workstations','erp_bridge_roles'):
                if isinstance(data.get(key_name),str):data[key_name]=[Row(r) for r in json.loads(data[key_name])]
                elif dt=='CFG Kanban Operator Profile':data[key_name]=[]
            def db_set(values,**kwargs):
                assert dt=='CFG Kanban Operator Session','Unexpected business write'
                self.update(dt,name,**{k:str(v) if isinstance(v,datetime) else v for k,v in values.items()})
            data.db_set=db_set
            self.documents[(dt,name)]=data
        return self.documents[(dt,name)]

    def has_permission(self,dt,ptype='read',doc=None,user=None,**kwargs):
        user=user or self.f.session.user;self.native_calls.append((dt,ptype,user,getattr(doc,'name',None)))
        if ptype!='read' or (dt,user) in self.denied:return False
        if user=='Administrator':return True
        roles=set(self.native_roles.get(user,[]))
        return any(row.role in roles and row.get('read') and not row.get('permlevel') for row in self.meta[dt].permissions)

    def permitted(self,dt,user=None,parenttype=None,**kwargs):
        roles=set(self.native_roles.get(user,[]));perms=self.meta[parenttype or dt].permissions
        denied=self.field_denials.get((dt,user),set())
        return [f.fieldname for f in self.meta[dt].fields if f.fieldname not in denied and (user=='Administrator' or any(
            p.role in roles and p.get('read') and int(p.get('permlevel') or 0)==int(f.get('permlevel') or 0) for p in perms))]

    def _seed(self):
        for role in (ROLE,DRIVER_ROLE,'Stock Manager','Kanban Terminal','All','Desk User'):self.put('Role',role,disabled=0)
        for user in ('stock-a','manager','terminal','executor'):self.put('User',user,enabled=1,user_type='System User')
        for company in ('A','B','C'):
            self.put('Company',company);self.put('Warehouse','WH-'+company,company=company)
        self.put('UOM','Nos');self.put('Item','FG',item_name='Finished',stock_uom='Nos',is_stock_item=1);self.put('Item','RAW',stock_uom='Nos')
        self.put('Employee','EMP-A',company='A',status='Active')
        self.put('CFG Kanban Operator Profile','PROFILE-A',active=1,employee='EMP-A',allowed_operations=[],allowed_workstations=[],
            erp_bridge_roles=[dict(erp_role=ROLE,company='A')])
        binding=hashlib.sha256(b'cfg-kanban-terminal-v1:BROWSER-A').hexdigest()
        self.put('CFG Kanban Operator Session','SESSION-A',active=1,employee='EMP-A',operator_profile='PROFILE-A',terminal_user='terminal',
            session_token_hash=hashlib.sha256(b'OP-A').hexdigest(),terminal_browser_hash=binding,development_proxy=0,expires_on=self.now+timedelta(hours=1))
        self.put('CFG Kanban Permission Bridge','A',company='A',enabled=1,execution_user='executor',allow_material_genealogy=1)
        for name,company,qty in (('A','A',20),('B','B',99999),('C','C',5)):
            self.put('CFG Kanban Handling Unit','HU-'+name,handling_unit_id='SECRET-B' if name=='B' else 'TAG-'+name,inventory_company=company,
                current_warehouse='WH-'+company,item_code='FG',stock_uom='Nos',current_qty=qty,reserved_qty=0,available_qty=qty,
                identity_state='Active',quality_state='Released',movement_state='Received',tag_kind='Main Stock Tag')
        self.put('Stock Entry','SECRET-STE-B',company='B',docstatus=1,purpose='Repack',basic_rate=123456)
        for name,a,b in (('AB','A','B'),('BC','B','C')):
            self.put('CFG Kanban Handling Unit Quantity Ledger','L-'+name,event_type='Split',posting_datetime='2026-12-30 10:00:00',
                source_handling_unit='HU-'+a,destination_handling_unit='HU-'+b,source_company=a,destination_company=b,
                source_warehouse='WH-'+a,destination_warehouse='WH-'+b,stock_qty=2,stock_uom='Nos',reference_doctype='Stock Entry',
                reference_name='SECRET-STE-B',operator='SECRET-EMP-B',reason='SECRET-NOTE-B')

    def terminal(self,extra_roles=()):
        self.f.session.user='terminal';self.f.local.session_obj.user='terminal'
        self.native_roles['terminal']=['Kanban Terminal',*extra_roles]
        self.user_permissions['terminal']={'Company':[Row(doc=c,applicable_for=None) for c in ('A','B','C')]}

    def production(self):
        self.put('Work Order','WO-A',company='A',production_item='FG',qty=100,produced_qty=100)
        self.put('Job Card','JOB-A',company='A',work_order='WO-A',operation='Pack',status='Completed')
        self.put('CFG Kanban Cycle','CYCLE-A',company='A',work_order='WO-A')
        self.put('CFG Kanban Process Execution','EXEC-A',kanban_cycle='CYCLE-A',operation='Pack',job_card='JOB-A',status='Completed',processed_qty=100)
        self.put('CFG Kanban Handling Unit','RAW-A',handling_unit_id='RAW-TAG',inventory_company='A',current_warehouse='WH-A',item_code='RAW',
            stock_uom='Nos',current_qty=0,identity_state='Empty',tag_kind='Main Stock Tag')
        self.update('CFG Kanban Handling Unit','HU-A',work_order='WO-A',kanban_cycle='CYCLE-A')
        for name,purpose in (('STE-C','Material Consumption for Manufacture'),('STE-M','Manufacture')):
            self.put('Stock Entry',name,company='A',docstatus=1,purpose=purpose,work_order='WO-A',cfg_kanban_job_card='JOB-A',fg_completed_qty=100,basic_rate=98765)
            self.put('CFG Kanban Material Trace','TRACE-'+name,company='A',status='Confirmed',purpose=purpose,work_order='WO-A',kanban_cycle='CYCLE-A',stock_entry_reference=name)
        for name,parent,direction,hu,item in (('IN','TRACE-STE-C','Input','RAW-A','RAW'),('OUT','TRACE-STE-M','Output','HU-A','FG')):
            self.put('CFG Kanban Material Trace Line',name,parent=parent,parenttype='CFG Kanban Material Trace',parentfield='lines',
                direction=direction,status='Confirmed',handling_unit=hu,qty=100,stock_uom='Nos',item_code=item,warehouse='WH-A')
        self.put('CFG Kanban Operation Material Draw','DRAW-A',work_order='WO-A',kanban_cycle='CYCLE-A',job_card='JOB-A',status='Bound',
            source_handling_unit='RAW-A',source_warehouse='WH-A',item_code='RAW',stock_uom='Nos',used_qty=100,remaining_qty=0,material_trace='TRACE-STE-C')

    def certificates(self, *, extra_reports=0):
        """Exact persisted certificate increments and a signed expiry snapshot."""
        from cfg_kanban.services import certificate_data_model as capture
        from cfg_kanban.services import finished_certificate_model as inherited
        self.put('CFG Process Certificate Type','TYPE-A',certificate_code='PRINT',certificate_name='Print check',revision=2,active=1)
        self.put('CFG Process Certificate Set','SET-A',set_code='PRINT-R2',member_codes='PRINT-R2',active=1,created_on=self.now)
        self.update('CFG Kanban Handling Unit','HU-A',process_certificate_set='SET-A',expiry_date='2027-01-10')
        self.put('CFG Kanban Handling Unit','SRC-A',handling_unit_id='SOURCE-A',inventory_company='A',current_warehouse='WH-A',
            item_code='FG',stock_uom='Nos',current_qty=0,identity_state='Empty')
        schema=dict(version=1,fields=capture.definitions([
            dict(field_key='printed_expiry',label='Printed Expiry',data_type='Date',scan_identifier='D',required=1),
            dict(field_key='output_serial',label='Printed serial',data_type='Data',scan_identifier='B',value_scope='Per Report'),
            dict(field_key='internal_note',label='Internal note',data_type='Data',scan_identifier='I')]))
        schema['schema_hash']=capture.signature(schema)
        for number,status in ((1,'Completed'),(2,'Awaiting ERP Settlement')):
            name='RUN-'+str(number)
            self.put('CFG Process Certificate Run',name,company='A',status=status,item_code='FG',stock_uom='Nos',
                source_handling_unit='SRC-A',output_handling_unit='HU-A',good_qty=10,selected_qty=10,
                certificate_data_schema_json=schema,repack_stock_entry='STE-REP' if number==1 else None,
                settlement_authorization_json='PRIVATE-AUTH',settlement_state='Completed' if number==1 else 'Queued')
            self.put('CFG Certificate Output','OUT-'+str(number),company='A',certificate_process_run=name,
                handling_unit='HU-A',tag_code='TAG-A',good_qty=10,status='ERP Posted' if number==1 else 'Pending',result_certificate_set='SET-A')
            self.put('CFG Certificate Input','IN-'+str(number),company='A',certificate_process_run=name,
                source_handling_unit='SRC-A',qty=10,stock_uom='Nos',status='Consumed' if number==1 else 'Pending ERP',
                source_declaration='DECL-A' if number==2 else None)
        self.put('Stock Entry','STE-REP',company='A',purpose='Repack',docstatus=1,basic_rate=989898)
        self.put('CFG Kanban Output Declaration','DECL-A',company='A',warehouse='WH-A',qty=75,status='Bound to Draft',item_code='FG',stock_uom='Nos')
        for i in range(2+extra_reports):
            saved=dict(schema_hash=schema['schema_hash'],values=dict(printed_expiry='2027-01-10',output_serial=f'{i:04}',internal_note='PRIVATE-CAPTURE'))
            self.put('CFG Certificate Process Progress',f'PROGRESS-{i:04}',company='A',certificate_process_run='RUN-1' if not i else 'RUN-2',
                good_qty=10,reject_qty=0,stock_uom='Nos',status='Recorded',recorded_on=self.now,certificate_data_json=saved)
        for number,status in ((1,'Superseded'),(2,'Issued')):
            self.put('CFG Process Certificate','CERT-'+str(number),inventory_company='A',handling_unit='HU-A',warehouse='WH-A',
                certificate_type='TYPE-A',certificate_set='SET-A',certificate_code_snapshot='PRINT',revision_snapshot=number,
                status=status,certified_qty=10,stock_uom='Nos',superseded_by='CERT-2' if number==1 else None,
                source_reference_doctype='CFG Process Certificate Run',source_reference_name='RUN-1')
        snapshot=inherited.seal(dict(version=1,fields=[dict(key='PRINT.printed_expiry',field_key='printed_expiry',
            label='Printed Expiry',data_type='Date',target_field='expiry_date',value_scope='Shared Value',value='2027-01-10',
            source_proofs=[dict(handling_unit='HU-B',certificate_process_run='PRIVATE-RUN-B',operator='PRIVATE-PERSON')])],evidence=[]))
        self.update('CFG Kanban Handling Unit','HU-A',inherited_certificate_data_json=json.dumps(snapshot))
