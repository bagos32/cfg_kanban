"""Approved, read-only stock/claim facts for floor scans. No stock reconciliation."""
import frappe
from frappe.utils import flt

from cfg_kanban.services.stock_certificate_view import Reader, HU, RUN, OUTPUT

DRAW = 'CFG Kanban Operation Material Draw'
INPUT = 'CFG Certificate Input'
DECLARATION = 'CFG Kanban Output Declaration'
LEDGER = 'CFG Kanban Handling Unit Quantity Ledger'
PRODUCTION_CLAIM = 'CFG Kanban Production Output Claim'
LIMIT = 20
TOTAL_LIMIT = 1000
UNIT_FIELDS = ['name','owner','handling_unit_id','item_code','stock_uom','inventory_company',
    'current_warehouse','current_qty','reserved_qty','available_qty','identity_state','quality_state']


def _rows(doctype, filters, fields, *, or_filters=None, limit=LIMIT):
    if not frappe.db.table_exists(doctype):
        return [], False
    rows = frappe.get_all(doctype, filters=filters, or_filters=or_filters,
        fields=list(dict.fromkeys(['name','owner',*fields])),
        order_by='creation desc, name desc', limit_page_length=limit+1)
    return rows[:limit], len(rows)>limit


def _project(reader, doctype, row, company, fields):
    if not reader.read(doctype,row,company):
        return None
    return {field:row.get(field) for field in dict.fromkeys(['name',*fields])
        if field=='docstatus' or reader.read(doctype,row,company,field)}


def _native(reader, name, company):
    if not name:
        return None
    row = frappe.db.get_value('Stock Entry',name,
        ['name','owner','company','docstatus','purpose','work_order'],as_dict=True)
    if not row or row.company!=company:
        return None
    return _project(reader,'Stock Entry',row,company,['name','docstatus','purpose','work_order'])


def _trace_reference(reader, name, company):
    if not name:
        return None
    cache=getattr(reader,'stock_trace_cache',{})
    reader.stock_trace_cache=cache
    key=(name,company)
    if key not in cache:
        row=frappe.db.get_value('CFG Kanban Material Trace',name,['name','owner','stock_entry','status'],as_dict=True)
        value=None
        if row and frappe.db.get_value('Stock Entry',row.stock_entry,'company')==company:
            value=_project(reader,'CFG Kanban Material Trace',row,company,['stock_entry','status'])
            if value:
                value['erp']=_native(reader,value.get('stock_entry'),company)
        cache[key]=value
    return cache[key]


def _run_reference(reader, name, company):
    if not name:
        return None
    row=frappe.db.get_value(RUN,name,['name','owner','company','status','repack_stock_entry','item_code','stock_uom'],as_dict=True)
    if not row or row.company!=company:
        return None
    view=_project(reader,RUN,row,company,['name','status','repack_stock_entry','item_code','stock_uom'])
    if view:
        view['erp']=_native(reader,view.get('repack_stock_entry'),company)
        fields=['source_code','status','qty','released_qty','source_declaration',
            'source_handling_unit','bound_handling_unit','bound_stock_entry']
        rows,more=_rows(INPUT,{'certificate_process_run':name},fields)
        view['sources_limited']=more
        view['sources']=[]
        for claim in rows:
            source=_project(reader,INPUT,claim,company,fields)
            if not source:
                continue
            source['erp']=_native(reader,source.get('bound_stock_entry'),company)
            source['balance']=_source_balance(reader,source,company)
            view['sources'].append(source)
    return view


def _source_balance(reader, source, company):
    """Current balance of an exact claim, without following a reused physical bin."""
    name=source.get('bound_handling_unit') or source.get('source_handling_unit')
    if name:
        unit=frappe.db.get_value(HU,name,UNIT_FIELDS,as_dict=True)
        if not unit or unit.inventory_company!=company:
            return None
        view=_project(reader,HU,unit,company,['handling_unit_id','current_qty','reserved_qty','available_qty'])
        if not view:
            return None
        fields=['used_qty','remaining_qty','material_trace']
        rows,more=_rows(DRAW,{'source_handling_unit':name,
            'status':['in',['Open','Partially Used','Carry Forward','Used']]},fields,limit=TOTAL_LIMIT)
        if not more and view.get('available_qty') is not None:
            held=sum(flt(row.remaining_qty)+(0 if row.material_trace else flt(row.used_qty)) for row in rows)
            view['free_qty']=max(0,flt(view['available_qty'])-held)
        return view
    name=source.get('source_declaration')
    if name:
        declaration=frappe.db.get_value(DECLARATION,name,
            ['name','owner','company','qty','status'],as_dict=True)
        if not declaration or declaration.company!=company:
            return None
        view=_project(reader,DECLARATION,declaration,company,['qty','status'])
        if not view:
            return None
        rows,more=_rows(INPUT,{'source_declaration':name,'status':['in',['Pending ERP','Reserved']]},
            ['qty','released_qty'],limit=TOTAL_LIMIT)
        claims=[_project(reader,INPUT,row,company,['qty','released_qty']) for row in rows]
        if not more and all(row and 'qty' in row and 'released_qty' in row for row in claims) and view.get('qty') is not None:
            view['free_qty']=max(0,flt(view['qty'])-sum(flt(row['qty'])-flt(row['released_qty']) for row in claims))
        return view
    return None


def activity(identity, unit, container_status, profile, session, expected=None, declaration_name=None):
    """Only exact current fills, active declarations and their approved references."""
    reader=Reader(profile,session,context=expected)
    result=dict(items=[],notices=[],truncated=False)
    run_cache={}
    def run_reference(name,company):
        cache_key=(name,company)
        if cache_key not in run_cache:
            run_cache[cache_key]=_run_reference(reader,name,company)
        return run_cache[cache_key]
    code=identity.get('visible_code') or (unit.handling_unit_id if unit else identity.get('name'))
    company=unit.inventory_company if unit else (expected or {}).get('company')
    if company and not reader.allowed_company(company):
        result['notices'].append('Stock activity is outside this operator or terminal Company scope.')
        return result
    units=[unit] if unit and unit.tag_kind!='Reusable Container' else []
    if unit and unit.tag_kind=='Reusable Container':
        names=list(dict.fromkeys(row['content_handling_unit'] for row in
            (container_status or {}).get('current_contents') or []
            if row.get('state')=='Loaded' and row.get('content_handling_unit')))
        result['truncated']=len(names)>LIMIT
        found={row.name:row for row in frappe.get_all(HU,filters={'name':['in',names[:LIMIT]]},
            fields=UNIT_FIELDS,limit_page_length=LIMIT)} if names else {}
        units=[found[name] for name in names[:LIMIT] if name in found]
    candidates=[(item.handling_unit_id,item,None) for item in units]
    # A pending source has no ERP stock yet. Match its active physical identity,
    # never a previous declaration on an emptied/reused container.
    from cfg_kanban.services.output_declarations import identity_key
    declaration_filters={'status':['in',['Declared','Bound to Draft']]}
    if declaration_name:
        declaration_filters['name']=declaration_name
    declarations,more=_rows(DECLARATION,declaration_filters,
        ['company','item_code','stock_uom','qty','warehouse','work_order','stock_entry','status','source_progress'],
        or_filters=None if declaration_name else {'active_tag_key':identity_key(code),'active_container_key':identity_key(code)},limit=2) if code else ([],False)
    result['truncated'] |= more
    candidates.extend((code,None,row) for row in declarations)
    if code and not any(key==code for key,_,_ in candidates) and not (unit and unit.tag_kind=='Reusable Container'):
        candidates.append((code,None,None))
    for key,item,declaration in candidates:
        company=item.inventory_company if item else declaration.company if declaration else (expected or {}).get('company')
        # Unactivated output tags get their Company from their actual output claim.
        if not company:
            claims,_=_rows(OUTPUT,{'tag_code':key,'status':'Pending','active_tag_key':['is','set']},['company'],limit=2)
            scoped=[row.company for row in claims if reader.allowed_company(row.company)]
            company=scoped[0] if len(set(scoped))==1 else None
        if not reader.allowed_company(company) or (expected and company!=expected['company']):
            continue
        if expected and ((item and item.item_code!=expected['item_code']) or
                         (declaration and declaration.item_code!=expected['item_code'])):
            continue
        if item and unit and unit.tag_kind=='Reusable Container' and (
                item.inventory_company!=unit.inventory_company or item.current_warehouse!=unit.current_warehouse):
            result['notices'].append('Current bin contents require Company/location reconciliation.')
            continue
        values=_project(reader,HU,item,company,UNIT_FIELDS) if item else {}
        if item and values is None:
            result['notices'].append('Stock balance details require Handling Unit Read permission.')
            continue
        if declaration:
            values=_project(reader,DECLARATION,declaration,company,
                ['name','item_code','stock_uom','qty','warehouse','work_order','stock_entry','status','source_progress'])
            if values is None:
                continue
        item_code=(values or {}).get('item_code')
        if expected and item_code and item_code!=expected['item_code']:
            continue
        view=dict(code=key,item_code=item_code,stock_uom=values.get('stock_uom'),
            warehouse=values.get('current_warehouse') or values.get('warehouse'),
            posted_qty=values.get('current_qty'),reserved_qty=values.get('reserved_qty'),
            unreserved_qty=values.get('available_qty'),material_held=None,free_qty=None,
            pending_declared_qty=values.get('qty') if declaration else None,
            pending_claimed_qty=None,pending_output_qty=None,records=[],restricted=False)
        result['items'].append(view)
        if declaration:
            view['records'].append(dict(kind='Production declaration',**values,
                erp=_native(reader,values.get('stock_entry'),company)))
        if item:
            fields=['work_order','material_run','status','used_qty','remaining_qty','material_trace']
            draws,more=_rows(DRAW,{'source_handling_unit':item.name,
                'status':['in',['Open','Partially Used','Carry Forward','Used']]},fields,limit=TOTAL_LIMIT)
            result['truncated'] |= more
            projected=[_project(reader,DRAW,row,company,fields) for row in draws]
            if any(row is None for row in projected):
                view['restricted']=True
            result['truncated'] |= len(draws)>LIMIT
            # This total is part of stock availability, also used by scan
            # validation. Individual Draw/WO identities still require Draw Read.
            if not more and reader.read(HU,item,company,'available_qty'):
                view['material_held']=sum(flt(row.remaining_qty)+(0 if row.material_trace else flt(row.used_qty)) for row in draws)
                if view['unreserved_qty'] is not None:
                    view['free_qty']=max(0,flt(view['unreserved_qty'])-view['material_held'])
            else:
                view['restricted']=True
            view['records'].extend(dict(kind='Material Run claim',**row,
                trace=_trace_reference(reader,row.get('material_trace'),company)) for row in projected[:LIMIT] if row)
        input_fields=['certificate_process_run','status','source_code','qty','released_qty','bound_stock_entry','source_declaration']
        filters={'company':company}
        if declaration:
            filters['source_declaration']=declaration.name
        matching={'source_handling_unit':item.name,'bound_handling_unit':item.name} if item else None
        inputs,more=_rows(INPUT,filters,input_fields,or_filters=matching,limit=TOTAL_LIMIT) if declaration or item else ([],False)
        result['truncated'] |= more
        claims=[_project(reader,INPUT,row,company,input_fields) for row in inputs]
        result['truncated'] |= len(claims)>LIMIT
        if declaration and not more and all(row and all(k in row for k in ('status','qty','released_qty')) for row in claims):
            view['pending_claimed_qty']=sum(flt(row['qty'])-flt(row['released_qty']) for row in claims if row['status'] in ('Pending ERP','Reserved'))
            if view['pending_declared_qty'] is not None:
                view['free_qty']=max(0,flt(view['pending_declared_qty'])-view['pending_claimed_qty'])
        for row in claims[:LIMIT]:
            if row:
                view['records'].append(dict(kind='Certification input',**row,
                    run=run_reference(row.get('certificate_process_run'),company),
                    erp=_native(reader,row.get('bound_stock_entry'),company)))
            else:
                view['restricted']=True
        output_fields=['company','certificate_process_run','status','good_qty','output_tag_mode','active_tag_key']
        groups,more=_rows(OUTPUT,{'tag_code':key,'company':company,'status':['!=','Cancelled']},output_fields,limit=TOTAL_LIMIT)
        result['truncated'] |= more
        outputs=[]
        for group in groups:
            reference=run_reference(group.certificate_process_run,company)
            if expected and (not reference or reference.get('item_code')!=expected['item_code']):
                view['restricted']=True
                outputs.append(None)
                continue
            row=_project(reader,OUTPUT,group,company,output_fields)
            outputs.append(row)
        result['truncated'] |= len(outputs)>LIMIT
        if not more and all(row and all(k in row for k in ('status','good_qty','active_tag_key')) for row in outputs):
            view['pending_output_qty']=sum(flt(row['good_qty']) for row in outputs if row['status']=='Pending' and row['active_tag_key'])
        for row in outputs[:LIMIT]:
            if not row:
                view['restricted']=True
                continue
            reference=run_reference(row.get('certificate_process_run'),company)
            view['item_code']=view['item_code'] or (reference or {}).get('item_code')
            view['stock_uom']=view['stock_uom'] or (reference or {}).get('stock_uom')
            public={k:v for k,v in row.items() if k not in ('company','active_tag_key')}
            view['records'].append(dict(kind='Certification output',**public,
                run=reference))
        if item:
            fields=['event_type','posting_datetime','source_qty_delta','destination_qty_delta',
                'source_reserved_delta','destination_reserved_delta','source_handling_unit','destination_handling_unit',
                'reference_doctype','reference_name']
            movements,more=_rows(LEDGER,{},fields,
                or_filters={'source_handling_unit':item.name,'destination_handling_unit':item.name})
            result['truncated'] |= more
            for movement in movements:
                row=_project(reader,LEDGER,movement,company,fields)
                if row:
                    row['quantity_delta']=row.get('source_qty_delta') if row.get('source_handling_unit')==item.name else row.get('destination_qty_delta')
                    row['reservation_delta']=row.get('source_reserved_delta') if row.get('source_handling_unit')==item.name else row.get('destination_reserved_delta')
                    if row.get('reference_doctype')=='Stock Entry':
                        row['erp']=_native(reader,row.get('reference_name'),company)
                    elif row.get('reference_doctype')==RUN:
                        row['run']=run_reference(row.get('reference_name'),company)
                    elif row.get('reference_doctype')=='CFG Kanban Material Trace':
                        row['trace']=_trace_reference(reader,row.get('reference_name'),company)
                    view['records'].append(dict(kind='Posted tag movement',**row))
                else:
                    view['restricted']=True
        production_held=bool(item and frappe.db.table_exists(PRODUCTION_CLAIM) and
            frappe.db.exists(PRODUCTION_CLAIM,{'stock_tag':item.name,'status':'Pending','active_tag_key':['is','set']}))
        view['blocked']=bool(production_held or flt(view['pending_output_qty'])>0 or
            (item and ((values.get('identity_state') and values['identity_state']!='Active') or
                       (values.get('quality_state') and values['quality_state']!='Released'))))
        if view['blocked']:
            view['free_qty']=0
    return result


@frappe.whitelist()
def inspect_certificate_scan(cycle_name, scan_value=None, operator_session_token=None, input_name=None):
    """Passive dialog read; normal Start/Report actions retain all validation."""
    from cfg_kanban.services.certificate_process import _require_run_operator
    from cfg_kanban.services.certificate_inputs import assert_scope
    from cfg_kanban.services.logistics_foundation import resolve_logistics_scan
    from cfg_kanban.services.container_contents import container_status_for_unit
    name=frappe.db.get_value(RUN,{'kanban_cycle':cycle_name},'name')
    if not name:
        frappe.throw('Certificate Process Run was not found')
    run=frappe.get_doc(RUN,name)
    profile,session=_require_run_operator(run,operator_session_token)
    assert_scope(run,profile)
    declaration_name=None
    if input_name:
        claim=frappe.get_doc(INPUT,input_name)
        if claim.certificate_process_run!=run.name or claim.company!=run.company:
            frappe.throw('Input is outside this Certificate Process',frappe.PermissionError)
        exact=claim.bound_handling_unit or claim.source_handling_unit
        if not exact and claim.source_declaration:
            declaration=frappe.get_doc(DECLARATION,claim.source_declaration)
            if declaration.company!=run.company or declaration.item_code!=run.item_code:
                frappe.throw('Original declaration is outside this Certificate Item or Company',frappe.PermissionError)
            if declaration.status=='Posted':
                exact=declaration.handling_unit
            elif declaration.status in ('Declared','Bound to Draft'):
                declaration_name=declaration.name
            else:
                return dict(items=[],notices=['Original source declaration is no longer available; review its exact claim.'],truncated=False)
        if exact:
            unit=frappe.get_doc(HU,exact)
            identity=dict(identity_type='Handling Unit',name=unit.name,visible_code=unit.handling_unit_id)
        elif declaration_name:
            unit=None
            identity=dict(identity_type='Registered Tag Identity',visible_code=claim.source_code)
        else:
            return dict(items=[],notices=['Exact original source stock is not yet bound; no other fill was substituted.'],truncated=False)
    else:
        identity=resolve_logistics_scan(scan_value)
        unit=frappe.get_doc(HU,identity['name']) if identity and identity.get('identity_type')=='Handling Unit' else None
    if not identity or identity.get('identity_type') not in ('Handling Unit','Registered Tag Identity','Tag Range Candidate'):
        frappe.throw('Scan a registered Stock Tag or bin identity')
    if unit and (unit.inventory_company!=run.company or (unit.item_code and unit.tag_kind!='Reusable Container' and unit.item_code!=run.item_code)):
        frappe.throw('Stock identity is outside this Certificate Item or Company',frappe.PermissionError)
    return activity(identity,unit,container_status_for_unit(unit) if unit else None,profile,session,
        expected=dict(company=run.company,item_code=run.item_code,operation=run.operation,
            workstation=run.get('workstation')),declaration_name=declaration_name)
