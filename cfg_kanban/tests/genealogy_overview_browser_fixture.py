"""Build synthetic DTOs for the actual browser Page without a Frappe site."""
import json
from pathlib import Path
import sys

from cfg_kanban.tests.genealogy_fixture import Fixture


def generate(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    fx = Fixture()
    try:
        fx.f.session.user = 'manager'
        fx.f.local.session_obj.user = 'manager'
        fx.put('CFG Kanban Handling Unit', 'AUDIT-TANK', handling_unit_id='AUDIT TANK',
            tag_kind='Reusable Container', reusable_container_role='Production Output Container',
            inventory_company='A', current_warehouse='WH-A', current_qty=0, reserved_qty=0,
            available_qty=0, identity_state='Active')
        fx.update('CFG Kanban Handling Unit', 'HU-A', current_qty=45, available_qty=45,
                  virtual_content=1, physical_container='AUDIT-TANK')
        fx.put('CFG Kanban Container Content', 'CURRENT', container_handling_unit='AUDIT-TANK',
            content_handling_unit='HU-A', company='A', warehouse='WH-A', state='Loaded',
            item_code='FG', stock_uom='Nos', qty=50, loaded_on='2026-12-30 10:00:00')
        for i in range(8):
            fx.put('CFG Kanban Handling Unit Quantity Ledger', 'RECENT-'+str(i),
                source_handling_unit='HU-A', source_company='A', source_warehouse='WH-A',
                item_code='FG', stock_uom='Nos', event_type='Production Consume', stock_qty=1,
                posting_datetime='2026-12-31 09:00:00')
        context = fx.service.get_genealogy_access_context()
        full = fx.service.get_handling_unit_genealogy(handling_unit='AUDIT-TANK')
        (destination/'context.json').write_text(json.dumps(context, default=str))
        (destination/'full.json').write_text(json.dumps(full, default=str))
        for name in ('episodes', 'lineage', 'parallel_refs'):
            # Same bounded state contracts; large-history provider benchmarking
            # is separate from UI event/focus tests. No lifetime fixture downloads.
            data = fx.service.get_handling_unit_overview(handling_unit='AUDIT-TANK')
            (destination/('payload_'+name+'.json')).write_text(json.dumps(data, default=str))
    finally:
        fx.close()


if __name__ == '__main__':
    generate(sys.argv[1])
