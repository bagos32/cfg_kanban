# Mobile Phase 2 — Task assignment notifications

Development increment: 8 December 2026. Record the deployed Git revision before
running this guide. Offline and synthetic browser results are development checks;
real push, deployed SQL/queue behavior and physical phones require the live record
below. No production deployment or notification send is performed by this guide's
authoring process.

This adds new assignment/reassignment alerts to the existing paired personal app.
It does not add a production panel, overdue escalation, offline writes or any
Task/stock action from a notification. Use the existing Service Task interfaces to
change responsibility or do work. TV pairing and shared tablets remain separate.

## 1. Prerequisites and exact controls

- Owner deploys the reviewed source with normal migrate, build, cache clear and
  restart. Scheduler and **long** workers must be running. No new Frappe app.
- Existing personal pairing/passkeys and My Tasks must work first. Employee users
  do not need ERPNext Desk accounts. Do not grant manager roles to enable alerts.
- Outbound HTTPS from the long worker must reach the approved browser push service:
  `fcm.googleapis.com`, `updates.push.services.mozilla.com`, or Apple's
  `*.push.apple.com`. No Firebase project/API key, Google route credentials or
  Google Maps setup is used by this implementation.
- A maintained Web Push SDK runs in a separate venv. No package is installed into
  Bench, Google, voice or passkey environments.

| Control | Field / setting | Initial value | Who changes it |
| --- | --- | --- | --- |
| Site notification switch | Mobile Settings `allow_task_notifications` | Off | System Manager |
| Employee allowance | Operator Profile `mobile_task_notifications` | Off | System Manager |
| Company/channel access | Existing `mobile_access`, My Tasks View | Existing policy | System Manager |
| Device administrative ceiling | Mobile Device `task_notifications_allowed` | On | Pair Mobile Device manager |
| Device subscription consent | Mobile Device `task_notifications_enabled` | Off | Employee's paired phone |
| Browser permission | OS/browser Notification permission | Ask/blocked | Device owner |
| Notice expiry | `task_notification_expiry_minutes` | 60, range 5–1440 | System Manager |

All conditions must permit sending. A mobile viewer can receive/open an assignment
without being granted Task Operate. Each action retains its existing named
operator/helper/supervisor rules.

## 2. One-time isolated sender setup — server shell

Use the server account that runs Bench. Examples use `~/frappe-bench` and
`site1.local`; adjust only if your deployment differs. Python 3.12 is the tested
runtime. Run these commands in the Linux shell, outside the Bench console:

```bash
cd ~/frappe-bench
python3 -m venv "$HOME/cfg-mobile-push-runtime"
"$HOME/cfg-mobile-push-runtime/bin/python" -m pip install -r apps/cfg_kanban/cfg_kanban/integrations/mobile_push_requirements.txt
"$HOME/cfg-mobile-push-runtime/bin/python" -m pip check
chmod 755 "$HOME/cfg-mobile-push-runtime" "$HOME/cfg-mobile-push-runtime/bin"
chmod 644 "$HOME/cfg-mobile-push-runtime/pyvenv.cfg"
install -d -m 700 "$HOME/cfg-mobile-push-private"
"$HOME/cfg-mobile-push-runtime/bin/python" -I -B apps/cfg_kanban/cfg_kanban/integrations/mobile_push_helper.py --generate-key "$HOME/cfg-mobile-push-private/vapid.pem"
```

The final command prints **only the public key** and success/isolation flags.
Save the public key for the next block. The private PEM stays on the server with
mode 600; keep its directory private and back it up securely. Key generation
refuses to overwrite an existing file. Do not run it again for an already configured
site. Reusing the existing signing key preserves browser subscriptions; rotating
it requires each phone to enable notifications again. Treat dev and production as
separate site configurations.

```bash
cd ~/frappe-bench
bench --site site1.local set-config cfg_mobile_push_python "$HOME/cfg-mobile-push-runtime/bin/python"
bench --site site1.local set-config cfg_mobile_push_private_key "$HOME/cfg-mobile-push-private/vapid.pem"
bench --site site1.local set-config cfg_mobile_push_public_key 'PASTE_PUBLIC_KEY_FROM_PREVIOUS_OUTPUT'
bench --site site1.local set-config cfg_mobile_push_contact 'mailto:sales01@ijvalai.com'
bench restart
```

Replace the quoted public-key placeholder before executing. Use your site's real
administrative contact if different. Do not paste the private file contents into
site settings, browser code, Git, support chats or this acceptance record.

## 3. Inspect before enabling — ERPNext Desk

1. Log in as System Manager. Search **CFG Kanban Mobile Settings**.
2. Click **Check Task Notification Runtime**. Expected: `push_requests: 0`,
   `isolated: true`, `system_site_packages: false`, separate `python_executable`,
   matching public key and `pywebpush_version: 2.5.0`. This reads/decrypts no task,
   makes no push/Google request and does not create a subscription.
3. Confirm **Enabled** and **Allow Tasks** remain enabled. Enable **Allow Task
   Assignment Notifications**. Start with expiry 60 minutes. Notification audit metadata is retained.
4. Save. Do not modify unrelated Company bridges or grant ERPNext manager roles.
5. If inspection fails, check the configured interpreter/path permissions and key
   ownership first. Venv root/bin must not be group/world writable; `pyvenv.cfg`
   must not be group/world writable. Private key must belong to the Bench OS user,
   mode 600, with a non-writable-by-others parent. Do not fix this by changing Bench
   Python or making the private file world-readable.

## 4. Enable one employee and phone

1. Open **CFG Kanban Operator Profile** for the employee.
2. Keep the profile and Employee active. Enable **Personal Mobile** and existing
   Company **My Tasks View**. Keep Operate according to the employee's actual job.
3. Enable **Allow Personal Mobile Task Notifications**, then save.
4. Open **Pair Mobile Device** (route `/app/kanban-mobile-admin`). Use an existing
   valid pairing or issue a private invitation through the normal pairing flow.
   On the chosen device, **Task alerts: Allowed** is only the administrative
   ceiling; **Employee opted in: Off** remains until the phone owner acts.
5. On iPhone/iPad 16.4+, open the site, Share → **Add to Home Screen**, then open
   that installed app and pair there. Plain Safari and installed-app storage may
   differ. On Android use Chrome/installed app over HTTPS. Pairing/passkeys are
   unchanged. These are browser requirements, not new ERP permissions.
6. Unlock `/kanban-mobile` → **Home → Task notifications → Enable task alerts**.
   Accept the OS prompt. Expected: task alerts enabled for this paired device.
7. Rejecting the prompt must leave My Tasks, text/photo/voice work and identity
   usable. To retry a denied permission, change that site's OS/browser notification
   setting, then use **Refresh browser permission / subscription** or Enable again.
   Permission is never requested on login, refresh or receipt of an assignment.
8. If a browser subscription belongs to another still-active pairing, the office
   must review/revoke the old pairing first. Do not transfer notification identity
   by editing the Employee or encrypted subscription fields manually.

Reference browser behavior:
[WebKit: Web Push for iOS/iPadOS Home Screen apps](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/),
[MDN: PushManager.subscribe](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe).
The sender uses [pywebpush](https://github.com/web-push-libs/pywebpush) for standard
VAPID signing and payload encryption; it never constructs custom encryption.

## 5. Sample assignment and reassignment tests

Use existing authorised sample people, or map these names to test Employees:
Sara = publishing Supervisor; Ahmad = named Operator; Mei = Helper; Vera = named
follow-up Supervisor; Ali = another permitted Operator; Rahim = unrelated employee.
No Employee needs a Desk User account. Enable employee allowance and explicitly
opt in each chosen paired phone before publishing the test Task.

| Test | Action | Expected result |
| --- | --- | --- |
| Private draft | Sara saves draft A with Ahmad/Mei/Vera | No assignment alert |
| Publish | Sara publishes A with due time and all required briefings | Separate generic alerts to each opted-in phone belonging to Ahmad, Mei and Vera |
| Named supervisor only | Generate a floating scheduled Task with Vera assigned | Vera can receive an alert; no operator is invented |
| Another occurrence | Publish B from the same reusable Card, same team | A and B have independent notification IDs and Task references |
| No broadcast | Rahim is in the team but not named | No alert to Rahim; existing team queue visibility stays unchanged |
| Helper without team role | Name an active in-scope helper under existing helper policy | Helper can open their assigned Task; start/complete remain subject to existing rules |
| No new ERP account | Repeat using an Employee with no Desk User | Paired Employee identity still resolves correctly |
| Reassign | Change A from Ahmad to Ali with an authorised reason | Ali and current named helpers/supervisor receive a reassignment alert; old Ahmad alert cannot open A |
| Helper change | Replace Mei with another named helper | Removed helper's old alert is refused on current access check |
| Ahmad → Ali → Ahmad | Reassign away and back before old alert is opened | Old event stays stale even if the final names match again; only current event opens |
| No-op | Submit the same responsibility values | No additional assignment event |
| Progress | Start/progress/complete via normal task actions | No new assignment alert; business audit/actual actors remain unchanged |
| Self-claim | Operator starts an unassigned scheduled Task | No assignment push generated just for claiming one's own work |

A notification contains a fixed title/body and an opaque pointer only. Verify no
Task title/ID, Company, person's name, instructions, media URL or cost appears on
the lock screen. On tap, the app checks pairing and current assignment before
showing Task details. **Accepted** is push-provider acceptance, not proof of delivery,
opening, reading, starting or completing work.

## 6. Device, session and form safety

1. Opt in two phones for Ahmad. Each gets its own notice. Pause alerts for only one
   phone in **Pair Mobile Device**; the other phone and shared tablets continue.
2. Restore **Allow task alerts** on that phone: it stays Off until Ahmad explicitly
   enables alerts again. Disable from the phone itself: normal tasks still work.
3. Turn off the Employee allowance or My Tasks Company View. New sends and old
   notification opening must be denied without granting new rights.
4. Revoke/replace a phone, deactivate its Employee/profile, remove Company scope or
   change relevant resource scope. Current server checks must prevent sending and
   opening. Test a different phone/Employee attempting an opaque notice directly.
5. Explicit Sign out pauses future sending. Unlock the paired phone again to resume
   eligibility. If just the short operating session expires while pairing remains
   active, a generic alert may arrive, but its Task details require unlock.
6. With app closed/backgrounded, tap the OS alert: open the same site's app, unlock
   if needed, then the exact currently permitted Task. No action is executed for
   the employee. A completed/expired/stale Task notice returns an explanatory denial.
7. Keep an unsaved progress form open and tap an alert: keep its values and show the
   separate **Open task notification** banner. Decline discard: keep the form. While
   recording/uploading, opening must wait; while a write is in flight, finish or
   **Check original request** first. Then explicitly open the alert.
8. A push accepted before revocation/sign-out might still be displayed. It cannot
   be reliably recalled from the OS. It remains generic and cannot bypass current
   access at opening. Delivery may be delayed/suppressed by OS policies, Do Not
   Disturb, battery/network settings or push-service expiry. My Tasks is authoritative.

## 7. Queue, duplicate and failure tests

System Manager may inspect **CFG Kanban Mobile Task Event** and **CFG Kanban Mobile
Task Notice** read-only. Do not edit controlled rows or force-send production
notifications from a console. Event → notice → delivery runs on the long queue.
The minute scheduler recovers missed enqueueing and retires interrupted sends.
Event/Notice audit records are preserved under the existing site audit policy.

- Concurrent workers/submission retries for one event/device must produce one
  notice and no second accepted send. Verify the unique `event_key` and
  `notice_key` constraints in deployed SQL, including two workers handling the
  same queued notice. A Task transaction rollback must leave no deliverable event.
- Existing assignments are not backfilled by enabling the setting. A changed Task
  only creates an event when its effective named assignment/scope changes.
- Push-service 404/410 clears only that device's current subscription and requires
  explicit enable again. No automated resend through an expired subscription.
- Explicit provider-busy 429/503 permits at most three attempts under the same
  notice ID/tag. All network/unknown/crashed sends become **Unknown**, with no
  blind retry. Missing sender configuration is a bounded pre-send failure.
- TTL sent to provider is 300 seconds; app notice expiry defaults 60 minutes.
  An offline phone can miss an alert. No SMS/email or guaranteed-delivery fallback
  is included. No delayed task/stock action is replayed.
- Notification Event/Notice metadata and actual Task, assignment, verification,
  progress and stock history are preserved. Notice opening expires; business and
  notification audit records are not deleted automatically by this increment.
  Backups follow the site's existing retention policy.
- Check worker/scheduler health using the normal Bench process tools. Do not print
  raw subscriptions, private keys or provider error bodies into logs/chat.

## 8. Development checks and live acceptance record

Automated source checks:

```bash
python3 -m unittest cfg_kanban.tests.test_mobile_phase1 cfg_kanban.tests.test_mobile_task_notifications
CFG_MOBILE_PUSH_TEST_PYTHON=/path/to/separate/push-venv/bin/python python3 -m unittest cfg_kanban.tests.test_mobile_push_runtime
node --test cfg_kanban/tests/test_mobile_task_notifications.cjs cfg_kanban/tests/test_personal_mobile_ui.cjs
node cfg_kanban/tests/run_mobile_task_notifications_browser.mjs
```

The runtime tests encrypt/decrypt a real SDK message against a fake HTTP session,
verify key/isolation rules, restricted endpoints and fixed errors; they make no
push request. The Chrome test serves synthetic Task/identity data on localhost,
simulates browser permission/subscription and alert clicks, and exercises the real
mobile form guards. It does not substitute for actual background delivery or
native SQL/concurrent-worker acceptance. Optional native asset checks use existing
`CFG_FRAPPE_NODE_MODULES`; temporary build assets are never committed.

Recorded development checks on base `437ffdf` plus this uncommitted increment:

- 72 mobile/assignment/sender Python checks passed, including real isolated SDK
  encryption/decryption against a fake transport and post-commit queue failure.
- Related Task/Ad Hoc/assignment/receiving/session/voice suites: 149 passed,
  seven optional decoder/runtime checks skipped in this environment.
- 18 JavaScript checks passed, including the normal/RTL native asset pipeline.
- Chrome notification fixture: 18 checks passed; existing full mobile fixture:
  67 passed (virtual passkeys, progress/voice forms, Ad Hoc, route context and
  synthetic receiving). No native ERP, S3 upload or real push service was used.
- Production mobile JavaScript and native stylesheet compiled to temporary files;
  generated assets and test dependencies are excluded from the change.

Record separately:

- Deployed revision and site: **pending**.
- Native Task publication/reassignment transaction + rollback + concurrent workers: **pending**.
- Paired iPhone Home Screen app, background/closed/locked delivery: **pending**.
- Paired Android Chrome/Home Screen app, background/closed/locked delivery: **pending**.
- Employee/device controls, reassignment/revocation and independent tablet sessions: **pending**.
- Live queue recovery, opening expiry and notification audit preservation: **pending**.
- Scheduled/Ad Hoc progress, helper limits and verification regression: **pending**.

This feature does not close existing production gates. Before any go-live
recommendation, complete the partially tested Package L1 same-Company Transfer
Kanban record in `TEST_PACKAGE_L1_TRANSFER_KANBAN.md` under the repository rules.
