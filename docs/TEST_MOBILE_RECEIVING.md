# Personal Mobile — Receive Stock setup and acceptance

This opt-in increment adds the **Receive Stock** entrance to the existing
`/kanban-mobile` app. Browser pairing, private mobile identity, Task/Driver panels
and the outbound Logistics workflow remain the same. No new Python environment,
Google credential, app or bucket is needed.

## Included scope

- **Warehouse Transfers:** incoming **CFG Kanban Movement Manifest** receipts for
  same-Company **Goods in Transit**, plus existing tagged intercompany handovers.
  Direct Transfer already finishes on dispatch and has no second receipt.
- **Supplier Purchase Orders:** submitted open PO Item rows already linked to a
  **Purchase Replenishment** Kanban Cycle. Each receipt uses that exact Cycle and
  PO Item, its Purchase UOM, outstanding quantity and original conversion factor.
  A PO with several eligible Cycles presents separate choices. Ordinary POs
  without a linked Kanban receiving Cycle stay in ERPNext. This increment does
  not add a second general Purchase Receipt editor or create/link orders.
- Existing policies decide draft versus submission. Batch/serial/Quality
  Inspection requirements may retain a draft for office completion. Supplier
  rejected goods keep the existing rejected-warehouse and disposition workflow.
- Recovery/reconciliation, cancellations, returns, QC disposition, generic ERP
  document editing and Manufacture/Material Receipt shortcuts remain excluded.

## Administrator setup

1. Deploy the reviewed source through the normal owner-run migrate, build,
   clear-cache and restart sequence. All new switches default **Off**; existing
   paired phones retain their previous access until explicitly configured.
2. **CFG Kanban Mobile Settings:** enable **Allow Receive Stock**
   (`allow_receiving`). Keep the existing private `terminal_user` with **Kanban
   Terminal** only. Never grant that identity Stock Manager or Purchase Manager.
3. Open the receiving Company's **CFG Kanban Permission Bridge**. Keep its existing
   enabled private execution user and enable **Allow Mobile Receive Stock**
   (`allow_mobile_receiving`). It is independent of **Allow Mobile Logistics**.
4. On the employee's **CFG Kanban Operator Profile → Personal Mobile Access**,
   add/open one `mobile_access` child row (**CFG Kanban Mobile Access**):

   | Field | Value / meaning |
   | --- | --- |
   | `company` | Exact receiving Company |
   | `panel` | Receive Stock |
   | `view_enabled` | View pending incoming receipts and ERP status |
   | `operate_enabled` | Register incoming tag scans |
   | `receive_transfers` | Enable incoming warehouse Manifest workflow |
   | `receive_supplier` | Enable Kanban-linked supplier PO workflow |
   | `post_receipts` | Additional permission for final receipt creation/submission |

   Open the child row to see the receipt switches. At least one receipt type is
   required with View; Operate requires View; posting requires Operate. These
   switches cannot be applied to another panel. Only System Manager changes the
   matrix. `post_dispatch` remains exclusive to outbound Logistics.
5. Retain existing Company scope. Give the operator the destination route's
   `receipt_responsibility` for transfer work, and **Supplier Receiving** for PO
   work. Existing authorised Supervisor/view-all scope is respected. Enable
   **Can Start** for scans / supplier receiving and **Can Complete** for final
   mobile receipt confirmation. The matrix does not replace these checks.
6. In `erp_bridge_roles`, select existing or purpose-built ERP roles for that
   exact Company and responsibility. These are **mirrored** roles, not roles to
   add to the employee's ERPNext User. Minimum workflow permissions:

   | Document | Required authority |
   | --- | --- |
   | Warehouse | Read the authorised destination/rejected warehouses |
   | Movement Manifest / Manifest Line | Read displayed receipt fields; Write for scan/receipt |
   | Handling Unit | Native and mirrored Write on transferred tagged stock |
   | Kanban Master / Kanban Cycle | Read receiving configuration / exact Cycle; Cycle Write for PO receipts |
   | Purchase Order / PO Item | Read approved operational fields; prices are not returned |
   | Stock Entry | Read/Create; Write for existing drafts; Submit when the transfer policy submits |
   | Purchase Receipt | Read/Create; Write for existing drafts; Submit when the PO/intercompany policy submits |

   The dedicated bridge execution user also needs corresponding native ERP rights
   and existing native access to CFG ERP Command/reference data used by the owning
   receipt service. Native mandatory fields, linked-document checks and Company
   restrictions remain active. Existing intercompany counterpart access must be
   configured through the normal ERP workflow. Do not work around failures by
   granting ERP manager roles to the personal employee or by adding per-Employee
   User Permission records.
7. Reopen/unlock the paired app. **Receive Stock** now appears only for allowed
   Companies. It can also be selected as `mobile_default_panel` or the invitation's
   Default Panel. Re-pairing is not required for an existing approved phone.

## Warehouse operator steps

1. Open **Receive Stock** and select the receiving Company from Home if necessary.
2. Choose a pending receipt, scan/enter its Manifest ID, or scan a configured
   Warehouse Operations / Supplier Receiving Location Card to narrow the list.
   The queue shows at most 40 records per type; scan an exact Cycle or Manifest
   when it is outside the list. PO lookup separately checks up to 100 linked
   Cycles; exceptionally larger POs can be opened by exact Cycle.
3. **Incoming transfer:** open the exact Manifest. Scan each allocated tag,
   compatible container or supported Loose Tag through the existing receipt
   scanner. Keyboard-wedge scanners send Enter; camera/manual entry also work.
   A registered tag turns green. Enter the physically counted Stock UOM quantity
   for every untagged row. Counts survive additional tag scans. If anything
   differs, stop and use the existing controlled reconciliation workflow.
4. **Supplier PO:** open the exact PO Item/Cycle. Enter Delivered, Accepted and
   Rejected quantities in the displayed **Purchase UOM**, plus the supplier slip
   reference. Delivered must equal Accepted plus Rejected. Existing partial/full
   receipt, over-receipt, rejected-warehouse and outstanding-quantity rules apply.
5. Tap **Review and confirm receipt**, check the document/warehouse/quantities,
   then confirm. Scanning by itself never posts stock. Verify the resulting
   Stock Entry / Purchase Receipt number and its **submitted** status. A draft
   clearly says stock is not received and must be completed in ERPNext.
6. An interrupted reply retains **Check original request**. Use it rather than a
   second submission. The original device-bound request is reused. A failed
   request shows its reason near the form and leaves the input available.
7. **Refresh saved receipt outcome** reads ERP feedback after office submission.
   Changing panels warns about unsubmitted counts/quantities. Phones do not cache
   private receiving data offline or replay stock writes in the background.

## Test fixtures — test Company and test stock only

Record deployed Git revision, Company, employee/device IDs, source and destination
warehouses, Manifest/Cycle/PO Item IDs and actual ERP document/ledger evidence.
Do not run this acceptance on live stock or previously reported business records.

- [ ] Before opt-in no Receive Stock entrance; existing Tasks, voice, Driver Route
      and outbound loading still work.
- [ ] View-only, tag-preparation and final-posting grants behave separately. Test
      transfer-only and supplier-only profiles. Direct API requests obey the same
      matrix, Company, responsibility, mirrored role and native executor bounds.
- [ ] Tagged SKU A: 2 Nos in an incoming Goods-in-Transit Manifest. Untagged SKU B:
      3 Nos on the same Manifest. Wrong tag rejected; valid tag turns green; count
      2 rejects SKU B; count 3 allows receipt. Verify exact tags, batches, Stock UOM,
      transit/source/destination and one submitted inward Stock Entry/ledger move.
- [ ] Scan a container / Loose Tag accepted by the existing owning Manifest flow.
      No tag from another Manifest can be accepted.
- [ ] Draft transfer policy shows pending Stock Entry and no claimed stock receipt.
      Office submits that exact document; refresh shows native submitted feedback.
- [ ] Intercompany tagged Manifest receives only into its destination Company;
      native counterpart, batch and stock rules still apply.
- [ ] Supplier PO: 10 Box outstanding, 12 Nos/Box. Deliver 2 Box; accept 1.5 and
      reject 0.5. Verify 18 accepted Nos, 6 rejected Nos in configured warehouses,
      exact `purchase_order_item`, remaining PO quantity and disposition records.
- [ ] Full-only/partial, over-receipt tolerance, missing rejected warehouse, closed
      PO, wrong Company, changed PO line, batch/serial/QI draft controls all retain
      their existing authoritative outcome. No pricing fields are returned.
- [ ] Two linked receiving Cycles under one PO remain separate choices. Unlinked
      POs give explicit ERPNext guidance and do not create an order or receipt.
- [ ] Double tap / identical request ID yields one mobile operation and one native
      posting. Two phones confirm the same saved basis simultaneously: one records;
      the other refreshes its changed basis. Inspect MariaDB/ERP records, not just UI.
- [ ] Drop the confirmation reply; Check original request finds the existing result.
      Restart an interrupted worker: the operation requires office review and is
      never automatically replayed. In **Review Uncertain Mobile Work**, inspect
      exact receipt commands/documents, resolve pending posting first and prevent
      an existing native receipt from being labelled Not Recorded.
- [ ] Revoke post flag / responsibility / bridge / executor rights while queued or
      open. Next request denies the operation; other panels and direct ERPNext
      permissions are not expanded. Already returned work lists drop revoked rows.
- [ ] iPhone Safari/Home Screen, Android Chrome/Home Screen, camera permissions,
      real wedge scanner, safe form switching, reconnect, viewport and background
      behaviour verified on the deployed revision.

## Local automated evidence and limits

`test_mobile_receiving.py` exercises fixed operation scope, native-shaped child
rows, independent grants, Company/field permissions, native adapters, tag/count
checks, partial PO quantities/UOM, stale inputs, two simulated transaction-held
row locks, duplicate queue requests, queued revocation and office command recovery.
The existing mobile browser runner adds the receipt screens, visual registration,
count preservation/focus, arithmetic warnings, one-request lost-reply recovery,
draft feedback and 390px layout. Test doubles create no real ERP stock movement.

Native Frappe/MariaDB/ERPNext, actual ledger posting, intercompany configuration,
batch/serial/QI and physical-device acceptance still need the checks above. The
standalone logistics-foundation suite cannot import here without a Frappe runtime;
run it in the dedicated test Bench, along with the native receipt acceptance.

Package L1 same-Company Transfer Kanban remains **partially tested**. Before any
production go-live recommendation, complete and record
[TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md), including
Direct Transfer, Goods in Transit, tags, draft ERP feedback, cancellation/recovery,
authorisation and warehouse/quantity rejection. This mobile extension does not
close that gate. Opt-in assignment push notifications remain the next separate
Mobile Phase 2 increment.
