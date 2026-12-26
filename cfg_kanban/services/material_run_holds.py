"""Unposted floor use holds its original source identity against unrelated movements."""
from contextlib import contextmanager
from contextvars import ContextVar
import frappe
from frappe.utils import flt

ADOPTION = ContextVar('cfg_material_draw_adoption',default=None)
EPS = 0.000001


@contextmanager
def adopting(draw, stock_entry):
    """Trusted exact-draw bridge from operational hold to native trace reservation."""
    marker=ADOPTION.set(dict(draw=draw.name,unit=draw.source_handling_unit,
        qty=flt(draw.used_qty),entry=stock_entry))
    try:
        yield
    finally:
        ADOPTION.reset(marker)


def assert_movement(event_type, unit_name, deltas, qty, destination_warehouse=None,
                    reference_doctype=None, reference_name=None):
    if not unit_name or not frappe.db.table_exists('CFG Kanban Operation Material Draw'):
        return
    if not (flt(deltas['source_qty_delta'])<0 or flt(deltas['source_reserved_delta'])>0
            or event_type in ('Location Transfer','Return to Warehouse')):
        return
    rows=frappe.db.sql('''
        select name, source_warehouse, used_qty, remaining_qty, material_trace
        from `tabCFG Kanban Operation Material Draw`
        where source_handling_unit=%s
          and status in ('Open','Partially Used','Carry Forward','Used')
        order by name for update
    ''',unit_name,as_dict=True)
    held=sum(flt(r.remaining_qty)+(0 if r.material_trace else flt(r.used_qty)) for r in rows)
    if held<=EPS:
        return
    unit=frappe.get_doc('CFG Kanban Handling Unit',unit_name)
    originals={r.source_warehouse for r in rows if flt(r.remaining_qty)+(0 if r.material_trace else flt(r.used_qty))>EPS}
    if (event_type == 'Reserve' and reference_doctype == 'CFG Kanban Movement Manifest'
            and len(originals)==1 and unit.current_warehouse not in originals):
        manifest=frappe.get_doc(reference_doctype,reference_name)
        if (manifest.source_warehouse==unit.current_warehouse and manifest.destination_warehouse in originals
                and manifest.source_company==unit.inventory_company and manifest.destination_company==unit.inventory_company
                and abs(flt(qty)-flt(unit.current_qty))<=EPS and flt(qty)+EPS>=held
                and any(line.handling_unit==unit_name for line in manifest.lines)):
            # This is the ordinary authorised, whole-tag compensating transfer back
            # to the original draw source, never a permission or quantity bypass.
            return
    if event_type in ('Location Transfer','Return to Warehouse'):
        if (originals=={destination_warehouse} and unit.current_warehouse!=destination_warehouse
                and reference_doctype=='Stock Entry' and reference_name):
            native=frappe.get_doc('Stock Entry',reference_name)
            if native.docstatus==1 and native.purpose=='Material Transfer' and native.company==unit.inventory_company:
                return
        frappe.throw(f'Tag {unit.handling_unit_id} has {held} {unit.stock_uom} held by unposted Material Runs. Settle used material or release unused reservations before moving its warehouse.')
    actor=ADOPTION.get()
    exempt=0
    own_entry = reference_doctype=='Stock Entry' and actor and reference_name==actor['entry']
    if actor and reference_doctype=='CFG Kanban Material Trace' and reference_name:
        trace=frappe.get_doc(reference_doctype,reference_name)
        own_entry=trace.stock_entry==actor['entry']
    if actor and actor['unit']==unit_name and own_entry:
        draw=next((r for r in rows if r.name==actor['draw'] and not r.material_trace),None)
        if not draw or abs(flt(draw.used_qty)-actor['qty'])>EPS or abs(flt(qty)-actor['qty'])>EPS:
            frappe.throw('Material Draw adoption does not match its exact held quantity')
        exempt=actor['qty']
    free=max(0,flt(unit.available_qty)-held+exempt)
    # Available already excludes native reservations. A reserved outflow reduces
    # current and reserved together, leaving other floor claims untouched. Only
    # its unreserved portion needs free stock; native balance math checks release.
    reserved_delta=flt(deltas['source_reserved_delta'])
    requested=max(0,-flt(deltas['source_qty_delta'])+min(0,reserved_delta),reserved_delta)
    if requested>free+EPS:
        frappe.throw(f'Tag {unit.handling_unit_id} has {held} {unit.stock_uom} held by unposted Material Runs; only {free} remains for another reservation or movement.')
