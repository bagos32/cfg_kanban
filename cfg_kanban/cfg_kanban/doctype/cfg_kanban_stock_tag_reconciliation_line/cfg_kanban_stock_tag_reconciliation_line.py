import frappe
from frappe.model.document import Document


class CFGKanbanStockTagReconciliationLine(Document):
    def validate(self):
        from cfg_kanban.services.stock_tag_reconciliation import _WRITE, DOC
        if _WRITE.get():
            return
        if frappe.db.get_value(DOC, self.parent, 'state') == 'Applied':
            frappe.throw('Applied tag reconciliation lines are immutable')
        before = self.get_doc_before_save()
        if not before or any(self.get(k) != before.get(k) for k in (
                'handling_unit', 'tag_code', 'item_code', 'batch_no', 'stock_uom', 'before_qty',
                'source_warehouse', 'snapshot_hash', 'process_certificate_set', 'parent')):
            frappe.throw('Loaded tag snapshots are controlled by the reconciliation')

    def on_trash(self):
        from cfg_kanban.services.stock_tag_reconciliation import DOC
        if not getattr(frappe.flags, 'in_uninstall', False) and frappe.db.get_value(DOC, self.parent, 'state') == 'Applied':
            frappe.throw('Applied reconciliation lines are audit evidence')
