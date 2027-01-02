"""Offline executable PPHU contract tests; live stock/scanner acceptance is separate."""
import importlib.util
import json
import sys
import types
import unittest
from datetime import datetime, date
from pathlib import Path
from unittest.mock import Mock, patch

from cfg_kanban.services import certificate_data_model as model
from cfg_kanban.tests.test_material_actuals_yield import Row, functions

ROOT = Path(__file__).resolve().parents[1]


class FrappeDictDouble(dict):
    """Frappe mappings support attribute lookup, but do not have Document.as_dict."""
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__


class CertificateDocument:
    def __init__(self, **values):
        self.__dict__.update(values)

    def get(self, key, default=None):
        return self.__dict__.get(key, default)

    def as_dict(self):
        return {key: [row.as_dict() if isinstance(row, CertificateDocument) else row for row in value]
                if isinstance(value, list) else value for key, value in self.__dict__.items()}


def schema():
    return dict(version=1, fields=model.definitions([
        dict(field_key="printed_expiry", label="Printed Expiry", data_type="Date", required=1, scan_identifier="DATE"),
        dict(field_key="first_output_serial", label="First Serial", data_type="Data", required=1, scan_identifier="BOUNDARY"),
        dict(field_key="last_output_serial", label="Last Serial", data_type="Data", scan_identifier="END"),
        dict(field_key="printing_lot", label="Printing Lot", data_type="Data", scan_identifier="LOT"),
        dict(field_key="inspection_count", label="Inspection Count", data_type="Integer", scan_identifier="COUNT", minimum_value="1", maximum_value="100"),
        dict(field_key="measured_width", label="Width", data_type="Float", scan_identifier="WIDTH", decimal_places=2)]))


class CertificateDataProtocol(unittest.TestCase):
    def test_compact_optional_separator_reorder_and_single_segments(self):
        for qr in ("CMD:DATE:2027-06-30CMD:BOUNDARY:001234", "CMD:BOUNDARY:001234&&CMD:DATE:2027-06-30"):
            self.assertEqual(model.parse_scan(schema(), qr), {"printed_expiry":"2027-06-30", "first_output_serial":"001234"})
        self.assertEqual(model.parse_scan(schema(), "CMD:BOUNDARY:00001")["first_output_serial"], "00001")

    def test_invalid_compound_is_atomic(self):
        staged = {"printed_expiry":"2027-06-30", "first_output_serial":"001234"}
        before = dict(staged)
        for bad in ("CMD:DATE:2027-02-30CMD:BOUNDARY:99", "CMD:DATE:2028-01-01CMD:NOPE:X",
                    "CMD:DATE:2028-01-01CMD:DATE:2029-01-01", "CMD:DATE:", "CMD:DATE:2028-01-01&&",
                    "CMD:DATE:2028-01-01&CMD:BOUNDARY:99", "CMD:LOT:"+"x"*141,
                    "cmd:DATE:2027-06-30", "prefixCMD:DATE:2027-06-30", "CMD:WIDTH:NaN", "CMD:WIDTH:1e2",
                    "CMD:WIDTH:0.001", "CMD:COUNT:0", "CMD:COUNT:1.1", "CMD:LOT:x\x00"):
            with self.subTest(qr=bad), self.assertRaises(ValueError):
                model.parse_scan(schema(), bad, staged)
            self.assertEqual(staged, before)

    def test_required_touch_validation_and_literal_defaults(self):
        with self.assertRaisesRegex(ValueError, "First Serial is required"):
            model.validate(schema(), {"printed_expiry":"2027-06-30"})
        result=model.validate(schema(), {"printed_expiry":"2027-06-30", "first_output_serial":"00003", "measured_width":"4.50"})
        self.assertEqual(result["first_output_serial"], "00003")
        self.assertEqual(result["measured_width"], 4.5)
        values=dict(fields=model.definitions([dict(field_key="expiry",label="Expiry",data_type="Date",scan_identifier="EXP",input_format="YYYYMMDD",default_value="20270630"),
                                              dict(field_key="count",label="Count",data_type="Integer",scan_identifier="COUNT",default_value="0")]))
        self.assertEqual(model.validate(values,{},defaults=True),{"expiry":"2027-06-30","count":0})

    def test_configurable_identifier_format_and_label_roundtrip(self):
        value=schema(); value["fields"][0]["scan_identifier"]="EXP";value["fields"][0]["input_format"]="DDMMYYYY"
        data={"printed_expiry":"2027-06-30", "first_output_serial":"001234"}
        qr=model.encode_scan(value,data,True)
        self.assertEqual(qr,"CMD:EXP:30062027&&CMD:BOUNDARY:001234")
        self.assertEqual(model.parse_scan(value,qr),data)

    def test_definition_duplicates_reserved_types_and_limits(self):
        rows=[dict(field_key="serial",label="Serial",data_type="Data",scan_identifier="SERIAL")]
        for extra in (rows[0], dict(rows[0],field_key="other"), dict(rows[0],data_type="Link"),
                      dict(rows[0],field_key="first_output_serial",data_type="Integer"),
                      dict(rows[0],scan_identifier="lower"),dict(rows[0],max_length=999)):
            with self.assertRaises(ValueError):model.definitions(rows+[extra])

    def test_identifier_containing_marker_letters_and_alias_duplicates(self):
        value=schema();value["fields"][0]["scan_identifier"]="ACMD"
        self.assertEqual(model.parse_scan(value,"CMD:ACMD:2027-06-30")["printed_expiry"],"2027-06-30")
        value["fields"].append(dict(value["fields"][0],scan_identifier="EXP"))
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            model.parse_scan(value,"CMD:ACMD:2027-06-30CMD:EXP:2027-06-30")

    def test_boundary_reports_can_differ_while_shared_lot_must_match(self):
        a={"printed_expiry":"2027-06-30","first_output_serial":"0001","printing_lot":"A"}
        model.require_compatible(schema(),a,dict(a,first_output_serial="0006"))
        with self.assertRaisesRegex(ValueError,"separate compatible"):
            model.require_compatible(schema(),a,dict(a,printing_lot="B"))


class BindingFixture(unittest.TestCase):
    def setUp(self):
        self.frappe=types.ModuleType("frappe")
        self.frappe.whitelist=lambda *a,**k:lambda f:f
        self.frappe._dict=FrappeDictDouble
        self.frappe.throw=lambda text,*a:(_ for _ in ()).throw(ValueError(text))
        self.frappe.parse_json=json.loads
        self.frappe.db=Row(get_value=Mock(),sql=Mock(return_value=[]))
        self.frappe.get_all=Mock(return_value=[])
        self.frappe.get_doc=Mock()
        self.frappe.get_meta=Mock()
        self.frappe.get_meta.return_value=Row(fields=[])
        utils=types.ModuleType("frappe.utils")
        utils.cint=lambda v:int(v or 0)
        utils.today=lambda:"2026-12-19"
        utils.now_datetime=lambda:datetime(2026,12,19,12)
        utils.getdate=lambda v:date.fromisoformat(str(v)[:10])
        utils.get_datetime=lambda v:datetime.fromisoformat(str(v))
        self.patches=patch.dict(sys.modules,{"frappe":self.frappe,"frappe.utils":utils})
        self.patches.start();self.addCleanup(self.patches.stop)
        def load(name,path):
            spec=importlib.util.spec_from_file_location(name,ROOT/path)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
        self.capture=load("pphu_capture_subject","services/certificate_data.py")
        import cfg_kanban.services as services
        self.attrs=patch.object(services,"certificate_data",self.capture,create=True)
        self.attrs.start();self.addCleanup(self.attrs.stop)
        self.bind=load("pphu_binding_subject","services/certificate_bindings.py")
        self.bind.capture=self.capture
        self.rule=dict(input_item="BAG",operation=None,certificate_type="PRINT-R001",revision=1,source_field="printed_expiry",
                       data_type="Date",value_scope="Shared Value",target_context="Finished Batch",target_field="expiry_date",
                       binding_mode="Automatic",required=True,multiple_source_policy="Require Matching Values")
        self.policy=dict(version=1,master="MASTER",master_revision=1,company="CFG",output_item="FG",rules=[self.rule])
        self.policy["snapshot_hash"]=model.signature(self.policy)
        self.cycle=Row(name="CYCLE",company="CFG",certificate_bindings_json=model.canonical(self.policy))
        self.unit=Row(name="HUT-A",inventory_company="CFG",item_code="BAG",stock_uom="Nos",process_certificate_set="SET",batch_no="BATCH-A")
        self.order=Row(name="WO",company="CFG",production_item="FG")
        self.sources=[dict(handling_unit="HUT-A",item_code="BAG",stock_uom="Nos",operation="Packing",used_qty=10,reference="DRAW-1",kind="Material Draw")]
        self.source_provider=self.bind.consumed_sources
        self.bind.consumed_sources=Mock(side_effect=lambda *a:self.sources)
        self.proofs=[dict(certificate_process_run="RUN-A",repack_stock_entry="REPACK",output_group="GROUP-A",
            certificate_types=["PRINT-R001"],certificate_provenance=[dict(name="PROOF",status="Active")],
            progress=[dict(name="P1",printed_expiry="2027-06-30",first_output_serial="001234",
                certificate_data_json=model.canonical(dict(schema_hash="S1",values={"printed_expiry":"2027-06-30","first_output_serial":"001234"})))])]
        evidence=types.ModuleType("cfg_kanban.services.certificate_output_evidence")
        evidence.certificate_output_evidence=Mock(side_effect=lambda *a:self.proofs)
        self.evidence=evidence.certificate_output_evidence
        self.proof_patch=patch.dict(sys.modules,{evidence.__name__:evidence});self.proof_patch.start();self.addCleanup(self.proof_patch.stop)
        self.frappe.get_doc.side_effect=lambda dt,name:self.order if dt=="Work Order" else self.unit

    def test_automatic_required_uses_exact_positive_consumption_and_serial_trace(self):
        result=self.bind.resolve(self.cycle,"WO","CFG")
        self.assertEqual(result["batch_values"],{"expiry_date":"2027-06-30"})
        trace=result["resolved"][0]["evidence"][0]
        self.assertEqual((trace["handling_unit"],trace["output_group"],trace["progress"]),("HUT-A","GROUP-A","P1"))
        self.assertEqual(trace["first_output_serial"],"001234")

    def test_unused_unproven_or_different_revision_never_satisfies_required_binding(self):
        for change in ("unused","wrong-type","missing-data"):
            with self.subTest(change=change):
                self.sources=[] if change=="unused" else [dict(handling_unit="HUT-A",item_code="BAG",stock_uom="Nos",operation="Packing",used_qty=10,reference="D",kind="Material Draw")]
                self.proofs[0]["certificate_types"]=["OTHER"] if change=="wrong-type" else ["PRINT-R001"]
                if change=="missing-data":self.proofs[0]["progress"]=[dict(name="P2")]
                with self.assertRaisesRegex(ValueError,"[Rr]equired certificate data"):
                    self.bind.resolve(self.cycle,"WO","CFG")

    def test_mixed_dates_revoke_expiry_and_company_changes_fail_closed(self):
        other=dict(self.proofs[0],progress=[dict(printed_expiry="2027-07-15")])
        self.proofs.append(other)
        with self.assertRaisesRegex(ValueError,"separate Cycle/Batch"):self.bind.resolve(self.cycle,"WO","CFG")
        self.proofs.pop();self.proofs[0]["certificate_provenance"][0]["status"]="Revoked"
        with self.assertRaisesRegex(ValueError,"revoked"):self.bind.resolve(self.cycle,"WO","CFG")
        self.proofs[0]["certificate_provenance"][0]["status"]="Active"
        self.unit.inventory_company="OTHER"
        with self.assertRaisesRegex(ValueError,"identity changed"):self.bind.resolve(self.cycle,"WO","CFG")

    def test_operator_verification_is_separate_from_required(self):
        self.rule["binding_mode"]="Operator Verification"
        self.policy["snapshot_hash"]=model.signature({k:v for k,v in self.policy.items() if k!="snapshot_hash"})
        self.cycle.certificate_bindings_json=model.canonical(self.policy)
        with self.assertRaisesRegex(ValueError,"Operator Verification"):self.bind.resolve(self.cycle,"WO","CFG")
        self.assertIsNotNone(self.bind.resolve(self.cycle,"WO","CFG",verified=True))

    def test_existing_batch_only_matches_no_overwrite_or_blank_fallback(self):
        self.bind.targets=lambda:{"expiry_date":"Date"}
        batch=Row(item="FG",expiry_date="2027-06-30")
        self.bind.validate_batch(batch,"FG",{"expiry_date":"2027-06-30"})
        for values in ({"expiry_date":"2027-07-15"},{"valuation_rate":5}):
            with self.assertRaises(ValueError):self.bind.validate_batch(batch,"FG",values)
        with self.assertRaisesRegex(ValueError,"explicit Finished Batch"):self.bind.resolve_batch("FG","",{"expiry_date":"2027-06-30"})
        self.assertEqual(batch.expiry_date,"2027-06-30")

    def test_policy_and_schema_snapshots_are_frozen_and_tamper_evident(self):
        first=self.bind.policy(self.cycle)
        self.policy["rules"][0]["required"]=False
        self.assertTrue(first["rules"][0]["required"])
        self.cycle.certificate_bindings_json=model.canonical(self.policy)
        with self.assertRaisesRegex(ValueError,"snapshot is invalid"):self.bind.policy(self.cycle)
        self.assertIsNone(self.bind.policy(Row(company="CFG")))

    def test_typed_capture_legacy_projection_and_immutable_evidence_actor(self):
        saved=schema();saved["schema_hash"]=model.signature(saved)
        run=Row(certificate_data_schema_json=model.canonical(saved))
        values=self.capture.values_for(run,{"printed_expiry":"2027-06-30","first_output_serial":"0001"})
        with self.assertRaisesRegex(ValueError,"disagree"):
            self.capture.values_for(run,values,{"first_output_serial":"0002"})
        record=json.loads(self.capture.evidence(run,values,Row(employee="EMP"),Row(name="SESSION",terminal_user="terminal"),"EVENT"))
        self.assertEqual((record["operator"],record["operator_session"],record["values"]["first_output_serial"]),("EMP","SESSION","0001"))

    def test_targets_allow_only_native_expiry_and_explicit_custom_metadata(self):
        self.frappe.get_meta.return_value=Row(fields=[Row(fieldname="custom_cfg_certificate_lot",fieldtype="Data",is_custom_field=1,permlevel=0,hidden=0),
            Row(fieldname="custom_price",fieldtype="Float",is_custom_field=1,permlevel=0,hidden=0),
            Row(fieldname="custom_cfg_certificate_secret",fieldtype="Data",is_custom_field=1,permlevel=1,hidden=0)])
        self.assertEqual(self.bind.targets(),{"expiry_date":"Date","custom_cfg_certificate_lot":"Data"})

    def test_native_submission_rechecks_saved_evidence_and_batch(self):
        result=self.bind.resolve(self.cycle,"WO","CFG")
        self.frappe.get_all.return_value=[Row(request_payload=model.canonical(dict(certificate_binding_result=result)))]
        batch=Row(item="FG",expiry_date="2027-06-30")
        self.frappe.db.sql.side_effect=lambda sql,*a,**k:[batch] if "tabBatch" in sql else [Row(name="PROOF",status="Active",valid_until=None)] if "tabCFG Process Certificate" in sql else []
        self.frappe.get_doc.side_effect=lambda dt,name:{"CFG Kanban Cycle":self.cycle,"Work Order":self.order,"Batch":batch}.get(dt,self.unit)
        doc=types.SimpleNamespace(name="MANUFACTURE",work_order="WO",company="CFG",cfg_kanban_cycle="CYCLE",purpose="Manufacture",
            items=[Row(item_code="FG",t_warehouse="FG-WH",s_warehouse=None,batch_no="FG-BATCH")])
        doc.get=lambda key:getattr(doc,key,None)
        self.bind.validate_submission(doc)
        batch.expiry_date="2027-07-15"
        with self.assertRaisesRegex(ValueError,"different or blank"):self.bind.validate_submission(doc)
        batch.expiry_date="2027-06-30";self.sources[0]["used_qty"]=11
        with self.assertRaisesRegex(ValueError,"evidence changed"):self.bind.validate_submission(doc)
        self.sources[0]["used_qty"]=10;self.proofs[0]["certificate_provenance"][0]["status"]="Revoked"
        with self.assertRaisesRegex(ValueError,"revoked"):self.bind.validate_submission(doc)

    def test_required_binding_rejects_each_unproven_used_source(self):
        self.sources.append(dict(self.sources[0],handling_unit="HUT-B",reference="DRAW-2"))
        self.evidence.side_effect=lambda unit,*args:self.proofs if unit=="HUT-A" else []
        other=Row(self.unit,name="HUT-B")
        self.frappe.get_doc.side_effect=lambda dt,name:self.order if dt=="Work Order" else other if name=="HUT-B" else self.unit
        with self.assertRaisesRegex(ValueError,"consumed source lacks required"):self.bind.resolve(self.cycle,"WO","CFG")

    def test_actual_source_provider_excludes_unused_and_deduplicates_settled_trace(self):
        provider=self.bind.consumed_sources
        del self.bind.consumed_sources
        # Recover the real function from the source module; the normal fixture overrides it.
        spec=importlib.util.spec_from_file_location("pphu_source_subject",ROOT/"services/certificate_bindings.py")
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.frappe.get_meta.return_value=Row(fields=[],has_field=lambda key:key=="process_certificate_set")
        def get_all(dt,**kwargs):
            if dt=="CFG Kanban Operation Material Draw":
                self.assertEqual(kwargs["filters"]["used_qty"],[">",0])
                return [Row(name="DRAW",source_handling_unit="HUT-A",item_code="BAG",stock_uom="Nos",operation="Pack",used_qty=10,
                            material_trace_line="TRACE-LINE",material_run="MRUN",last_used_material_run="MRUN")]
            return [Row(name="MRUN",process_execution="EXEC",output_serial_boundary="FG-00001")]
        self.frappe.get_all.side_effect=get_all
        self.frappe.db.sql.return_value=[Row(name="TRACE-LINE",handling_unit="HUT-A",item_code="BAG",stock_uom="Nos",qty=10,certificate_set="SET")]
        result=module.consumed_sources("WO","CFG")
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["material_run_boundaries"][0]["output_serial_boundary"],"FG-00001")
        self.assertEqual(result[0]["operation"],"Pack")
        self.bind.consumed_sources=provider

    def test_expired_proof_is_not_accepted_even_if_status_has_not_refreshed(self):
        self.proofs[0]["certificate_provenance"][0]["valid_until"]="2026-12-18 23:00:00"
        with self.assertRaisesRegex(ValueError,"expired"):self.bind.resolve(self.cycle,"WO","CFG")

    def test_configuration_validates_component_approval_target_and_type(self):
        definition=Row(field_key="printed_expiry",label="Expiry",data_type="Date",required=1,scan_identifier="DATE")
        certificate=Row(name="PRINT-R001",revision=1,active=1,docstatus=1,capture_fields=[definition])
        bom=types.SimpleNamespace(items=[Row(item_code="BAG")],operations=[Row(operation="Pack")])
        bom.get=lambda key:getattr(bom,key,None)
        row=Row(self.rule,enabled=1,operation="Pack")
        master=Row(name="MASTER",revision=1,company="CFG",item_code="FG",control_type="Production",bom="BOM",
                   operation_profiles=[],material_flow_rules=[],certificate_data_bindings=[row])
        self.frappe.get_doc.side_effect=lambda dt,name:bom if dt=="BOM" else certificate
        self.frappe.db.get_value.return_value=1
        self.assertEqual(self.bind.master_rules(master)[0]["target_field"],"expiry_date")
        for key,value in (("input_item","OTHER"),("operation","Other Operation"),("target_field","valuation_rate"),("source_field","unknown")):
            old=row[key];row[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.bind.master_rules(master)
            row[key]=old
        certificate.docstatus=0
        with self.assertRaisesRegex(ValueError,"approved"):self.bind.master_rules(master)

    def test_finished_tag_bindings_accept_all_configured_types_without_native_batch(self):
        definitions=[Row(field_key=key,label=key,data_type=kind,scan_identifier='F'+str(index),value_scope='Shared Value')
            for index,(key,kind) in enumerate([('printed_expiry','Date'),('code','Data'),('count','Integer'),('reading','Float')])]
        certificate=Row(name='PRINT-R001',revision=1,active=1,docstatus=1,capture_fields=definitions)
        bom=types.SimpleNamespace(items=[Row(item_code='BAG')],operations=[Row(operation='Pack')])
        bom.get=lambda key:getattr(bom,key,None)
        rows=[Row(self.rule,enabled=1,operation='Pack',source_field=d.field_key,target_context='Finished Stock Tag',
            target_field='expiry_date' if d.data_type=='Date' else 'certificate_data') for d in definitions]
        master=Row(name='MASTER',revision=1,company='CFG',item_code='FG',control_type='Production',bom='BOM',
            enable_station_output_declarations=1,operation_profiles=[Row(operation='Pack',material_run_control='Required Before Progress')],
            material_flow_rules=[Row(item_code='BAG',operation='Pack',material_run_tracking_mode='Source Tag Quantity')],certificate_data_bindings=rows)
        self.frappe.get_doc.side_effect=lambda dt,name:bom if dt=='BOM' else certificate
        self.frappe.db.get_value.return_value=0
        result=self.bind.master_rules(master)
        self.assertEqual({r['data_type'] for r in result},{'Date','Data','Integer','Float'})
        self.assertTrue(all(r['capture_field'] for r in result))
        master.enable_station_output_declarations=0
        with self.assertRaisesRegex(ValueError,'station output declarations'):self.bind.master_rules(master)
        master.enable_station_output_declarations=1;rows[1].target_field='expiry_date'
        with self.assertRaisesRegex(ValueError,'shared Date'):self.bind.master_rules(master)

    def test_binding_target_select_does_not_restrict_dynamic_targets_to_expiry(self):
        metadata=json.loads((ROOT/'cfg_kanban/doctype/cfg_certificate_data_binding/cfg_certificate_data_binding.json').read_text())
        target=next(field for field in metadata['fields'] if field['fieldname']=='target_field')
        self.assertEqual(target['fieldtype'],'Select')
        self.assertTrue(target['reqd'])
        self.assertFalse((target.get('options') or '').strip(),
            'A static Select list rejects certificate_data, source_evidence and approved custom Batch targets before saving')

    def test_finished_tag_serial_binding_accepts_general_data_without_expiry(self):
        certificate=Row(name='PRINT-R002-R001',revision=1,active=1,docstatus=1,capture_fields=[
            Row(field_key='output_serial',label='Output Serial',data_type='Data',value_scope='Per Report',scan_identifier='SERIAL')])
        row=Row(self.rule,enabled=1,operation='Pack',source_field='output_serial',
            target_context='Finished Stock Tag',target_field='certificate_data')
        master=Row(name='MASTER',revision=1,company='CFG',item_code='FG',control_type='Production',bom=None,
            enable_station_output_declarations=1,certificate_data_bindings=[row],
            operation_profiles=[Row(operation='Pack',material_run_control='Required Before Progress')],
            material_flow_rules=[Row(item_code='BAG',operation='Pack',material_run_tracking_mode='Source Tag Quantity')])
        self.frappe.get_doc.return_value=certificate;self.frappe.get_doc.side_effect=None
        self.frappe.db.get_value.return_value=0
        result=self.bind.master_rules(master)
        self.assertEqual([(r['source_field'],r['target_field'],r['value_scope']) for r in result],
            [('output_serial','certificate_data','Per Report')])
        for invalid in ('expiry_date','source_evidence','valuation_rate'):
            row.target_field=invalid
            with self.subTest(target=invalid),self.assertRaises(ValueError):self.bind.master_rules(master)

    def test_dynamic_trace_and_custom_batch_targets_still_require_approval(self):
        certificate=Row(name='PRINT-R001',revision=1,active=1,docstatus=1,capture_fields=[
            Row(field_key='printing_lot',label='Printing Lot',data_type='Data',value_scope='Shared Value',scan_identifier='LOT')])
        self.frappe.get_meta.return_value=Row(fields=[
            Row(fieldname='custom_cfg_certificate_lot',fieldtype='Data',is_custom_field=1,permlevel=0,hidden=0)])
        self.frappe.get_doc.return_value=certificate;self.frappe.get_doc.side_effect=None
        self.frappe.db.get_value.return_value=1
        row=Row(self.rule,enabled=1,operation='Pack',source_field='printing_lot')
        master=Row(name='MASTER',revision=1,company='CFG',item_code='FG',control_type='Production',bom=None,
            certificate_data_bindings=[row],operation_profiles=[Row(operation='Pack')],
            material_flow_rules=[Row(item_code='BAG',operation='Pack')])
        for context,target in (('Source Trace','source_evidence'),('Finished Batch','custom_cfg_certificate_lot')):
            row.target_context=context;row.target_field=target
            with self.subTest(context=context):
                self.assertEqual(self.bind.master_rules(master)[0]['target_field'],target)
        for context,target in (('Source Trace','certificate_data'),('Finished Batch','certificate_data'),
                ('Finished Batch','custom_price'),('Finished Batch','owner')):
            row.target_context=context;row.target_field=target
            with self.subTest(context=context,target=target),self.assertRaises(ValueError):self.bind.master_rules(master)

    def test_finished_tag_fields_do_not_use_work_order_wide_batch_resolution(self):
        self.rule['target_context']='Finished Stock Tag';self.rule['target_field']='expiry_date'
        self.policy['rules']=[self.rule];self.policy.pop('snapshot_hash')
        self.policy['snapshot_hash']=model.signature(self.policy)
        self.cycle.certificate_bindings_json=model.canonical(self.policy)
        result=self.bind.resolve(self.cycle,'WO','CFG')
        self.assertEqual(result['batch_values'],{})
        self.assertEqual(result['resolved'],[])

    def test_binding_scope_combines_bom_and_profiles_but_rejects_upstream_certificate_operations(self):
        certificate=Row(name='PRINT-R001',revision=1,active=1,docstatus=1,capture_fields=[
            Row(field_key='printed_expiry',label='Expiry',data_type='Date',required=1,scan_identifier='DATE')])
        bom=types.SimpleNamespace(items=[Row(item_code='BAG')],operations=[Row(operation='Seal')])
        bom.get=lambda key:getattr(bom,key,None)
        row=Row(self.rule,enabled=1,operation='Pack')
        master=Row(name='PRODUCTION',revision=1,company='CFG',item_code='FG',control_type='Production',bom='BOM',
            operation_profiles=[Row(operation='Pack')],material_flow_rules=[],certificate_data_bindings=[row])
        self.frappe.get_doc.side_effect=lambda dt,name:bom if dt=='BOM' else certificate
        self.frappe.db.get_value.return_value=1
        self.assertEqual(self.bind.master_rules(master)[0]['operation'],'Pack')
        row.operation='Seal'
        self.assertEqual(self.bind.master_rules(master)[0]['operation'],'Seal')
        row.operation='Print Date'
        with self.assertRaisesRegex(ValueError,'Allowed consuming operations: Pack, Seal'):
            self.bind.master_rules(master)
        row.operation=None
        result=self.bind.master_rules(master)[0]
        self.assertIsNone(result['operation'])
        self.assertTrue(result['required'])
        self.assertEqual(result['certificate_type'],'PRINT-R001')

    def test_configuration_options_returns_authorized_master_bom_and_profile_choices(self):
        master=Row(name='MASTER',bom='BOM',operation_profiles=[Row(operation='Pack'),Row(operation='Inspect')],material_flow_rules=[],check_permission=Mock())
        bom=types.SimpleNamespace(items=[Row(item_code='BAG')],operations=[Row(operation='Seal'),Row(operation='Pack')])
        bom.get=lambda key:getattr(bom,key,None)
        self.frappe.get_doc.side_effect=lambda dt,name:master if dt=='CFG Kanban Master' else bom
        result=self.bind.configuration_options('MASTER')
        self.assertEqual(result['operations'],['Inspect','Pack','Seal'])
        self.assertEqual(result['bom_operations'],['Pack','Seal'])
        self.assertEqual(result['bom'],'BOM')
        master.check_permission.assert_called_once_with('write')
        master.check_permission.side_effect=ValueError('Write denied')
        with self.assertRaisesRegex(ValueError,'Write denied'):self.bind.configuration_options('MASTER')

    def test_release_pins_schema_and_prefix_independent_of_later_configuration(self):
        definition=Row(field_key="printed_expiry",label="Expiry",data_type="Date",required=1,scan_identifier="DATE")
        certificate=Row(name="PRINT-R001",revision=1,active=1,docstatus=1,validity_days=30,capture_fields=[definition])
        master=Row(name="MASTER",certificate_process_operation="Print",certificate_output_rules=[Row(operation="Print",action="Issue",certificate_type="PRINT-R001")])
        self.frappe.get_doc.return_value=certificate;self.frappe.get_doc.side_effect=None
        released=self.capture.release_schema(master)
        definition.scan_identifier="EXP"
        self.assertEqual(self.capture.schema_for(Row(certificate_data_schema_json=released))["fields"][0]["scan_identifier"],"DATE")
        self.assertEqual(json.loads(self.capture.release_schema(master))["fields"][0]["scan_identifier"],"EXP")

    def test_scoped_preview_calls_validated_session_and_company_gate(self):
        saved=schema();saved["schema_hash"]=model.signature(saved)
        run=Row(name="RUN",kanban_cycle="CYCLE",status="In Progress",certificate_data_schema_json=model.canonical(saved))
        self.frappe.get_doc.side_effect=None;self.frappe.get_doc.return_value=run
        self.frappe.db.get_value.return_value="RUN"
        runtime=types.ModuleType("cfg_kanban.services.certificate_process")
        runtime._require_run_operator=Mock(return_value=(Row(employee="EMP"),Row(name="SESSION")))
        scope=types.ModuleType("cfg_kanban.services.certificate_inputs")
        scope.assert_scope=Mock()
        with patch.dict(sys.modules,{runtime.__name__:runtime,scope.__name__:scope}):
            result=self.capture.preview_capture("CYCLE","CMD:BOUNDARY:001234",operator_session_token="TOKEN")
            self.assertEqual(result["first_output_serial"],"001234")
            runtime._require_run_operator.assert_called_once_with(run,"TOKEN","complete")
            scope.assert_scope.side_effect=ValueError("Company denied")
            with self.assertRaisesRegex(ValueError,"Company denied"):
                self.capture.preview_capture("CYCLE","CMD:BOUNDARY:001234",operator_session_token="TOKEN")

    def test_native_repack_refuses_missing_required_capture_even_if_prepared(self):
        saved=schema();saved["schema_hash"]=model.signature(saved)
        values=dict(printed_expiry="2027-06-30",first_output_serial="001234")
        run=Row(name="RUN",company="CFG",status="Awaiting ERP Submission",unified_inputs=0,output_tag_mode="New Tag",
                certificate_data_schema_json=model.canonical(saved),certificate_data_json=model.canonical(dict(schema_hash=saved["schema_hash"],values=values)))
        self.frappe.get_doc.side_effect=None;self.frappe.get_doc.return_value=run
        self.frappe.db.get_value.return_value="RUN"
        doc=Row(name="REPACK",purpose="Repack",company="CFG")
        self.capture.validate_repack_capture(doc)
        del values["first_output_serial"]
        run.certificate_data_json=model.canonical(dict(schema_hash=saved["schema_hash"],values=values))
        with self.assertRaisesRegex(ValueError,"First Serial is required"):self.capture.validate_repack_capture(doc)

    def test_later_tag_certification_cannot_change_the_drawn_source_certificate_set(self):
        frozen=dict(handling_unit="HUT-A",company="CFG",item_code="BAG",stock_uom="Nos",batch_no="SOURCE-BATCH",certificate_set="SET-AT-DRAW")
        draw=Row(name="DRAW",source_handling_unit="HUT-A",item_code="BAG",stock_uom="Nos",operation="Pack",used_qty=5,
                 material_trace_line=None,material_run=None,last_used_material_run=None,material_rotation_evidence=model.canonical(dict(certificate_source=frozen)))
        self.frappe.get_all.return_value=[draw];self.frappe.get_meta.return_value=Row(has_field=lambda key:False)
        self.unit.process_certificate_set="CERTIFIED-LATER"
        result=self.source_provider("WO","CFG")
        self.assertEqual(result[0]["certificate_set"],"SET-AT-DRAW")
        self.assertEqual(result[0]["batch_no"],"SOURCE-BATCH")

    def test_bound_receipt_is_saved_as_draft_before_native_submission_can_resolve_its_command(self):
        self.frappe.get_all.return_value=[]
        self.frappe.as_json=json.dumps
        self.frappe.get_doc.side_effect=lambda values:Row(values)
        order=Row(name="WO",company="CFG",production_item="FG",docstatus=1,qty=10,produced_qty=0,fg_warehouse="FG-WH")
        master=Row(destination_warehouse="FG-WH",manufacture_posting_mode="Submit on Operator Confirmation")
        self.cycle.signal="SIGNAL";self.cycle.kanban_card="CARD"
        entry=Row(name="SE",docstatus=0)
        insert=Mock(return_value=(Row(name="COMMAND"),True))
        result=dict(batch_values={"expiry_date":"2027-06-30"},resolved=[{"evidence":"proven"}])
        modules={
            'cfg_kanban.services.production_completion':types.SimpleNamespace(receipt_quantities=lambda order,qty:dict(good_qty=qty,gross_qty=qty,loss_qty=0,evidence_hash=None)),
            'cfg_kanban.services.output_declarations':types.SimpleNamespace(receipt_plan=lambda *a:[],adopt=lambda *a:{'adopted':0},installed=lambda:False),
            'cfg_kanban.services.operation_material_runs':types.SimpleNamespace(material_run_settlement_context=lambda *a:{'At Job Card End':[],'At Work Order Manufacture Receipt':[]},adopt_material_run_draws=lambda *a:{'adopted':0}),
            'cfg_kanban.services.wip_bin_loads':types.SimpleNamespace(manufacture_receipt_wip_bin_readiness=lambda *a:{'ready':True}),
            'cfg_kanban.services.certificate_bindings':types.SimpleNamespace(resolve=lambda *a,**k:result),
        }
        ns=functions('services/production_material_flow.py',['prepare_manufacture_receipt'],dict(
            frappe=self.frappe,flt=lambda v:float(v or 0),cint=lambda v:int(v or 0),
            _production_context=lambda name:(self.cycle,master,order),
            require_operator=lambda *a:(Row(employee='EMP'),Row(name='SESSION',terminal_user='terminal')),
            get_hidden_item_policy=lambda:{'items':set(),'can_view':True},
            _validated_confirmation_lines=lambda *a,**k:[],_validated_confirmation=lambda v:v,
            _assert_warehouse_company=Mock(),_validated_finished_batch=lambda *a:'FG-BATCH',_assert_no_open_production_entry=Mock(),
            canonical_key=lambda *a:model.signature(a),insert_once=insert,execute_command=lambda name:entry,
            now_datetime=lambda:datetime(2026,12,19),record=Mock()))
        with patch.dict(sys.modules,modules):
            ns['prepare_manufacture_receipt']('CYCLE',2,confirmation='Reviewed',operator_session_token='TOKEN')
        payload=json.loads(insert.call_args.args[0].request_payload)
        self.assertFalse(payload['submit'])
        self.assertEqual(payload['certificate_binding_result'],result)

    def test_new_bound_batch_uses_native_create_permissions(self):
        self.frappe.db.get_value.side_effect=[None,None,1]
        inserted=[]
        def build(values):
            row=Row(values,name='FG-BATCH')
            row.insert=lambda **kwargs:(inserted.append(kwargs) or row)
            return row
        self.frappe.get_doc.side_effect=build
        self.assertEqual(self.bind.resolve_batch('FG','FG-BATCH',{'expiry_date':'2027-06-30'}),'FG-BATCH')
        self.assertEqual(inserted,[{'ignore_permissions':False}])

    def certificate_context_fixture(self, released=True):
        saved_rule=dict(operation='Print',certificate_type='PRINT-R001',action='Issue',
                        validity_days_override=None,issue_scope='Output')
        frozen=dict(version=1,fields=[],output_rules=[saved_rule])
        frozen['schema_hash']=model.signature(frozen)
        live_rule=dict(saved_rule,certificate_type='PRINT-R002')
        master=CertificateDocument(name='MASTER',certificate_process_operation='Print',
            certificate_process_allow_partial_qty=1,certificate_process_reuse_source_tag=0,
            certificate_process_capture_expiry=0,certificate_process_capture_serial_boundary=0,
            certificate_output_rules=[CertificateDocument(**live_rule),CertificateDocument(**dict(live_rule,operation='Other'))],
            certificate_requirements=[CertificateDocument(operation='Print',certificate_type='INPUT-R001')])
        run=CertificateDocument(name='RUN',kanban_master='MASTER',operation='Print',status='In Progress',
            unified_inputs=0,item_batch_controlled=0,certificate_data_schema_json=model.canonical(frozen) if released else None)
        self.frappe.db.get_value.return_value='RUN'
        self.frappe.db.table_exists=lambda doctype:False
        self.frappe.get_doc.side_effect=lambda dt,name:run if dt=='CFG Process Certificate Run' else master
        ns=functions('services/certificate_process.py',[
            'get_certificate_process_context','_requirement_rows','_output_rows','_capture_master'],dict(
                frappe=self.frappe,cint=lambda value:int(value or 0),require_operator=Mock(),
                _require_run_operator=Mock(),reconcile_certificate_process=Mock()))
        return ns,run,master,saved_rule,live_rule

    def test_released_card_context_serializes_realistic_frappe_dict_rules(self):
        ns,run,master,saved_rule,_live=self.certificate_context_fixture()
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':self.capture}):
            result=ns['get_certificate_process_context']('CYCLE','OPERATOR')
        self.assertEqual(result['output_rules'],[saved_rule])
        self.assertEqual(result['required_certificates'],[dict(operation='Print',certificate_type='INPUT-R001')])
        self.assertEqual(result['capture_schema']['schema_hash'],json.loads(run.certificate_data_schema_json)['schema_hash'])
        json.dumps(result)  # RPC response contains ordinary serializable values.
        ns['require_operator'].assert_called_once_with('OPERATOR')
        ns['_require_run_operator'].assert_called_once_with(run,'OPERATOR')
        self.assertEqual(master.certificate_output_rules[0].certificate_type,'PRINT-R002')

    def test_legacy_card_context_keeps_document_rows_and_operation_filter(self):
        ns,_run,_master,_saved,live_rule=self.certificate_context_fixture(released=False)
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':self.capture}):
            result=ns['get_certificate_process_context']('CYCLE','OPERATOR')
        self.assertEqual(result['output_rules'],[live_rule])
        self.assertEqual(result['capture_schema']['version'],0)
        json.dumps(result)

    def test_snapshot_projection_accepts_mapping_rows_and_can_be_projected_again(self):
        ns,run,master,saved_rule,_live=self.certificate_context_fixture()
        with patch.dict(sys.modules,{'cfg_kanban.services.certificate_data':self.capture}):
            frozen=ns['_capture_master'](run,master)
            self.assertIsNone(frozen.as_dict)
            self.assertIsNone(frozen.certificate_output_rules[0].as_dict)
            self.assertEqual(ns['_output_rows'](frozen),[saved_rule])
            self.assertEqual(ns['_requirement_rows'](frozen),[dict(operation='Print',certificate_type='INPUT-R001')])
            projected=ns['_capture_master'](run,frozen)
        self.assertEqual(dict(projected),dict(frozen))


if __name__ == "__main__":unittest.main()
