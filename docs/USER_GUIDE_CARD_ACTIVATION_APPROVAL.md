# Per-Card initial activation approval

Working basis: `855dcb5` plus the uncommitted production top-up and Card approval
changes. Offline coverage is not live-site acceptance. The owner runs commits and
deployment. Use the combined commit commands supplied with this delivery.

## Configure one Card

1. Open **CFG Kanban Card** as an account with existing Card Write access and one
   of **CFG Kanban System Maintenance**, **System Manager**, **Manufacturing
   Manager**, **Purchase Manager** or **Stock Manager**. Built-in Administrator is
   also accepted. This setting grants no extra ERP or Card permissions.
2. Select an existing **Physical Unit Card** or **Physical Batch Card** linked to
   a **CFG Kanban Master**. Finish or cancel any active Cycle through its normal
   controlled workflow before changing policy.
3. Under **Initial Signal Approval**, set `signal_approval_policy`:

   | Choice | Initial physical Card signal behavior |
   | --- | --- |
   | Inherit Master / Settings | Compatibility default. Use the Master's `automation_policy_source`: Master Override reads `automation_level`; Use Global Default reads Settings `default_automation_level`. |
   | Require Supervisor Approval | Create Waiting Approval even when the Master/global policy is Automatic. |
   | Automatic Activation | Create and release the signal through its normal control-type handler when mandatory start gates pass and existing permissions permit it. |

4. Save. Ordinary Card users can see the setting but cannot change it, including
   through direct saves. Changes to an idle Card appear in the existing change log.
5. Scan the physical Card and use **Activate / Consume Card** (`CFG:CMD:ACTIVATE`)
   or its existing touch action. No label replacement or new scanner command is
   required. Operator scope, Company and Card eligibility checks still apply.
6. In the operator context, **Automation** and **Automation Source** show the
   effective decision. The Signal saves `automation_level` and read-only
   `activation_policy_snapshot`, including the original Card/revision, Card choice,
   Master source/configuration and effective levels. A later global change does not
   rewrite the active Signal. Controlled QR replacement retains that original audit.

## Boundaries

- Applies to the initial physical Card signal for Production, Certificate Process,
  Purchase Replenishment, Transfer and Withdrawal. It does not affect inventory
  thresholds or Sales Demand Proposal approval.
- Automatic is an activation decision, not QC release or stock settlement. It never
  bypasses mandatory Before Cycle Start gates, Work Order/Stock Entry/PO permissions,
  purchase automation ceilings, resource release, verification or ERP posting checks.
- With a closed start gate, Automatic uses the current Waiting Approval state. Resolve
  the gate and use the existing authorized approval flow. Gate completion does not
  auto-start the signal, and changing the Card never approves an existing signal.
- Signal Only inheritance keeps its existing Waiting Approval behavior.
- Process/Station Cards, Task Cards, Location Cards and DocType Action Cards do not
  use this setting. Service Task verification, dispatch approvals and independent QC
  keep their own configuration and supervisor rules.
- Supervisor approval still requires the current approval role and native ERP
  authority. Removing this initial approval does not grant any ERP role to operators.

## Live acceptance checklist

Use a safe test Company and known test Masters; Automatic can create real ERP or
Kanban documents. Record the deployed Git revision, Card, Signal and Cycle IDs.

1. Leave an old Card blank/default. Confirm it follows its current Master override,
   then an inherited global policy, without changing scheduled/threshold behavior.
2. Set a physical Card to **Automatic Activation** with Master Approval. Activate
   by scanner and confirm the usual control-type chain runs with the new Signal
   snapshot. Retry the same scan and verify one active Cycle/Signal and one release.
3. Set another idle Card under that Master to **Require Supervisor Approval**.
   Confirm Waiting Approval and no release before the existing supervisor action.
4. Repeat handler checks for Purchase, Transfer, Withdrawal and Certificate Masters.
   Keep mandatory task/QC, transfer, withdrawal and certificate release rules intact.
5. Close a Before Cycle Start gate. Confirm Automatic remains Waiting Approval and
   creates no ERP release. Resolve the gate, then use the normal approval action.
6. Remove required ERP Create/Submit access from a test account. Confirm Automatic
   fails visibly and no unauthorized ERP document or partial activation survives the
   failed request. Recheck the existing purchase monetary ceiling/attention workflow.
7. As an ordinary Card writer, try changing this field through the form and a direct
   save. Both must refuse policy changes. Managers must also be refused mid-Cycle.
8. Change global settings while a signal is waiting. Confirm its recorded effective
   policy is unchanged. Use normal approval/cancellation, not snapshot editing.
9. Verify full-screen scanner activation, cancel and repeat-scan focus on a device.
   Existing Production command catalog/help and number/identity scanning still work.
10. Recheck scheduled Service Tasks, QC verification, dispatch approval, thresholds
    and Sales Demand approvals. These independent workflows must retain their rules.

Offline tests run the real policy, activation and validation functions with DB/ERP
substitutes and the Card form script with form substitutes. Frappe/MariaDB migration,
real ERP handlers and physical-scanner acceptance remain pending. Before recommending
production mode, complete the existing Package L1 gate in
[TEST_PACKAGE_L1_TRANSFER_KANBAN.md](TEST_PACKAGE_L1_TRANSFER_KANBAN.md); its recorded
partial status is not changed by this feature.
