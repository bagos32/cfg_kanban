"""Read captured printing metadata from posted certificate provenance.

Printed expiry is distinct from certificate validity. Operational serial boundaries
are source evidence, never invented ERPNext Serial Number membership for child tags.
"""
import frappe


def certificate_output_evidence(handling_unit, certificate_set, item_code, stock_uom, history_limit=None):
    if not certificate_set or not frappe.db.table_exists("CFG Process Certificate Run"):
        return []
    limit = min(max(int(history_limit), 1), 50) if history_limit is not None else None
    proofs = frappe.get_all("CFG Process Certificate", filters={
        "handling_unit": handling_unit, "certificate_set": certificate_set},
        fields=["name", "handling_unit", "certificate_type", "certificate_set", "item_code", "stock_uom",
                "kanban_cycle", "status", "source_reference_doctype", "source_reference_name", "valid_until"],
        order_by="issued_on desc, name desc" if limit else "name asc", limit_page_length=limit*4 if limit else 0)
    documents, runs_by_posting, posted_entries, result = {}, {}, {}, {}
    for proof in proofs:
        if limit and len(result) >= limit:
            break
        lineage = []
        root = _certificate_origin(proof, item_code, stock_uom, documents, lineage)
        if not root or root.source_reference_doctype != "Stock Entry" or not root.source_reference_name:
            continue
        posting = root.source_reference_name
        if posting not in posted_entries:
            posted_entries[posting] = frappe.db.get_value("Stock Entry", posting,
                ["docstatus", "purpose"], as_dict=True)
        native = posted_entries[posting]
        if not native or native.docstatus != 1 or native.purpose != "Repack":
            continue
        if posting not in runs_by_posting:
            runs_by_posting[posting] = frappe.get_all("CFG Process Certificate Run", filters={
                "repack_stock_entry": posting, "status": "Completed"},
                fields=["name", "kanban_cycle", "item_code", "stock_uom", "output_handling_unit",
                    "result_certificate_set", "printed_expiry", "first_output_serial", "last_output_serial",
                    "unified_inputs", "certificate_data_json"],
                order_by="name asc", limit_page_length=0)
        for run in runs_by_posting[posting]:
            if (run.item_code != item_code or run.stock_uom != stock_uom or run.kanban_cycle != root.kanban_cycle):
                continue
            group = None
            if run.get("unified_inputs"):
                groups = frappe.get_all("CFG Certificate Output", filters={
                    "certificate_process_run":run.name,"status":"ERP Posted",
                    "handling_unit":root.handling_unit,"result_certificate_set":root.certificate_set},
                    fields=["name","printed_expiry","certificate_data_json"], order_by="name asc", limit_page_length=0)
                if len(groups) != 1:
                    continue
                group = groups[0]
            elif run.output_handling_unit != root.handling_unit or run.result_certificate_set != root.certificate_set:
                continue
            key = run.name + (":" + group.name if group else "")
            if key in result:
                known = {row["name"]:row for row in result[key]["certificate_provenance"]}
                known.update({row["name"]:row for row in lineage})
                result[key]["certificate_provenance"] = [known[name] for name in sorted(known)]
                result[key]["certificate_types"] = sorted(set(result[key]["certificate_types"]) | {root.certificate_type})
                continue
            progress_filters = {"certificate_process_run":run.name,"status":"ERP Posted"}
            if group:
                progress_filters["output_group"] = group.name
            progress = frappe.get_all("CFG Certificate Process Progress", filters={
                **progress_filters},
                fields=["name","sequence","printed_expiry","first_output_serial","last_output_serial",
                        "certificate_data_json","good_qty","recorded_on","recorded_by_operator"],
                order_by="sequence desc, name desc" if limit else "sequence asc, name asc",
                limit_page_length=limit+1 if limit else 0
            ) if frappe.db.table_exists("CFG Certificate Process Progress") else []
            more_reports = bool(limit and len(progress) > limit)
            if limit:
                progress = list(reversed(progress[:limit]))
            if not any(run.get(field) for field in ("printed_expiry","first_output_serial","last_output_serial")) and not progress and not (limit and (group or run).get("certificate_data_json")):
                continue
            selected = group or run
            result[key] = {
                "certificate_process_run":run.name, "repack_stock_entry":posting,
                "output_group":group.name if group else None,
                "certificate_types":[root.certificate_type],
                "certificate_data_json":selected.get("certificate_data_json"),
                "source_handling_unit":root.handling_unit,
                "certificate_provenance":sorted(lineage,key=lambda row:row["name"]),
                "printed_expiry":str(selected.printed_expiry)[:10] if selected.printed_expiry else None,
                "first_output_serial":(progress[0].first_output_serial if progress else None) if group else run.first_output_serial or None,
                "last_output_serial":(progress[-1].last_output_serial if progress else None) if group else run.last_output_serial or None,
                "progress":[{
                    "name":row.name,"sequence":row.sequence,
                    "printed_expiry":str(row.printed_expiry)[:10] if row.printed_expiry else None,
                    "first_output_serial":row.first_output_serial or None,
                    "last_output_serial":row.last_output_serial or None,
                    "certificate_data_json":row.get("certificate_data_json"),
                    "good_qty":row.get("good_qty"),"recorded_on":str(row.get("recorded_on") or ""),
                    "recorded_by_operator":row.get("recorded_by_operator"),
                } for row in progress],
            }
            if limit:
                result[key]["reports_truncated"] = more_reports
                result[key]["history_limited"] = True
    return [result[name] for name in sorted(result)]


def _certificate_origin(proof, item_code, stock_uom, documents, lineage=None):
    seen = set()
    current = proof
    while current:
        if (current.name in seen or len(seen) >= 64 or current.status not in ("Active","Expired","Revoked","Superseded")
                or current.item_code != item_code or current.stock_uom != stock_uom):
            return None
        seen.add(current.name)
        if lineage is not None:
            item = {"name":current.name,"status":current.status}
            if current.get("valid_until"):
                item["valid_until"] = str(current.valid_until)
            lineage.append(item)
        if current.source_reference_doctype != "CFG Process Certificate":
            return current
        name = current.source_reference_name
        if not name or not frappe.db.exists("CFG Process Certificate",name):
            return None
        if name not in documents:
            documents[name] = frappe.get_doc("CFG Process Certificate",name)
        parent = documents[name]
        if parent.certificate_type != current.certificate_type:
            return None
        current = parent
    return None


def printed_expiry_dates(evidence):
    return [row["printed_expiry"] for run in evidence for row in [run, *run.get("progress", [])]
            if row.get("printed_expiry")]
