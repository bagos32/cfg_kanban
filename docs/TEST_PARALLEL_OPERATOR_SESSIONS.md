# Shared-tablet Kanban operator sessions — isolation and acceptance

## Authenticated Session object binding — 17 December 2026

Working base `1791829`; correction pending owner deployment. A separate report
showed `WRONG_BROWSER` after a fresh operator scan. The supplied read-only server
snapshot showed two recent active operator records with 64-character bindings
matching recorded ERP sessions, neither matching a username-derived hash. An older
record no longer matched a recorded ERP session. This does not identify the current
request's session, prove expiry status, or establish that a context rewrite was
the production trigger. No production session was ended or rebound during analysis.

The old binding used mutable `frappe.session.sid`. Native Frappe `set_user()` can
replace that working value with the username, even when setting the same user.
The correction takes the SID from the original authenticated
`frappe.local.session_obj.sid`, requiring its authenticated user to match the
current ERP user. It does not read an arbitrary SID from a scan/header/cookie.
The one-way hash format is unchanged, so ordinary existing bindings remain valid.

References checked for the framework behavior:
[Frappe v15.120.1 set_user](https://github.com/frappe/frappe/blob/v15.120.1/frappe/__init__.py#L604-L615),
[Frappe v15.69.2 set_user](https://github.com/frappe/frappe/blob/v15.69.2/frappe/__init__.py#L594-L605),
[authenticated Session lifecycle](https://github.com/frappe/frappe/blob/version-15/frappe/sessions.py).

Minimal legacy contexts without a Session object can use only an opaque working
SID, never Guest or the username. New HTTP operator/proxy sign-ins without a
verified binding are rejected before ending any prior operator or issuing an
unbound token. Existing legacy unbound records and trusted server/private-worker
validation retain their previous compatibility behavior.

Same-account working-context changes no longer produce a false mismatch. A real
ERP session replacement, another authenticated browser or a different user still
requires a fresh operator scan. No token is automatically rebound, and switching
operators still affects only the correctly authenticated browser.

Prepared focused tests pass for context changes before/after scan, two tablets
whose working SID is the same username, wrong-browser rejection/logout, mismatched
authenticated user, missing/Guest SID, legacy/server paths and actual session
rotation. The combined stock/loading/posting/session suite passed **115 Python
tests**. Real ERP/proxy/device acceptance still needs recording below.

After the owner update, reload ERPNext and scan the operator once in the affected
browser. Keep other tablets signed in for the isolation test. Confirm that the
read-only health check reports ACTIVE and that normal Logistics polling remains
stable. If a fresh scan still yields WRONG_BROWSER, compare the actual authenticated
request/session and proxy/cookie behavior; do not remove the browser check or end
every operator sharing that ERP user.

Final working-file verification: **300 Python tests and 44 JavaScript tests
passed** across stock/loading/posting, operator/session health, native approval,
Driver bridge and reservation/E3 regressions, including native/queued dispatch UI. The existing ten-context headless
Chrome simulation passed **all 9 checks**, including parallel work, local switch/
logout and rejection of another browser's token. It used synthetic sessions, not
a live Frappe site or physical tablets. Native controllers, production proxy/cookies
and actual device acceptance remain pending. Changed-line whitespace passed.

## Problem and correction

Several physical tablets may log into ERPNext as the same restricted **Kanban
Terminal** User. Each tablet must still carry its own scanned Employee identity.
Previously `operator_auth._close_active_sessions` selected sessions by
`terminal_user` and optionally `station`. A login with a blank station closed all
active Kanban sessions for that ERP user. Several tablets with the same station
label also replaced one another. The next panel refresh then requested another
operator scan, even though ERPNext remained signed in.

New operator logins record hidden, read-only `terminal_browser_hash` on **CFG
Kanban Operator Session**. This is a one-way digest of the authenticated ERP
browser session ID, obtained on the server; neither a station label nor a
client-supplied device name selects the boundary. No raw ERP session ID is saved
or returned. Existing profile, Company, action, PIN and resource checks remain.

Switching operators, including Administrator development proxy switching, ends
only the same browser's sessions under that ERP user. A short transaction lock
serialises competing logins; the session-selection query uses a locking current
read. Routine task/stock actions do not take this account login lock. There is no
new per-operator ERP account requirement or permission grant.

Separate browser contexts/physical tablets sign in independently. Tabs of one
browser share ERP cookies and Kanban localStorage, so they intentionally share
one operator. Signing out or switching in one such tab affects that browser's
other tabs. Each physical tablet should log into ERPNext normally; copied ERP
session cookies represent the same authenticated browser session.

New bound tokens cannot be read, used for actions, or logged out through another
browser merely because it uses the same ERP account. The read-only health check
returns `WRONG_BROWSER` without revealing the other Employee or binding. Private
mobile/Driver workers retain their existing actor validation. Legacy unbound
sessions and trusted server-only integrations keep their existing validation;
they are never swept up by a new browser-wide switch.

## Deployment and operator steps

1. Owner commits and deploys through the normal pull, **migrate**, build,
   clear-cache and restart sequence. Migration adds the optional indexed binding
   field; no session data is deleted, globally revoked or assigned a guessed
   browser identity.
2. Reload the Kanban panels on each tablet. Scan the operator once on each tablet
   after deployment so it receives a newly bound session. Existing sessions are
   not bound retroactively and may remain in the audit until their normal expiry.
3. Continue using existing **Switch Operator** / `CFG:CMD:SWITCH_OPERATOR` and
   **End Operator Session** / `CFG:CMD:END_SESSION` controls. No new scanner action or
   command label is needed; existing printable scanner labels remain valid.
4. `station` / **Terminal / Station** remains an optional operational label.
   Tablets may leave it blank or use the same workstation label; distinct labels
   are useful for people, but are not required for session isolation.
5. **CFG Kanban Settings → Operator Session Inactivity (Minutes)**
   (`operator_session_timeout_minutes`, default 15) continues to govern legitimate
   idle expiry. This fix does not change it or turn passive health checks into
   keep-alive requests. Deactivation, explicit logout, removed terminal authority
   and action-specific denials still apply.

## Test-site acceptance — about ten actual tablets

Record deployed Git revision, terminal User, tablet labels, Employee IDs and
observed times. Use test task actions only. No stock movement is needed.

- [ ] Log into ERPNext separately on ten tablets using the same allowed terminal
      account. Leave Station blank. Scan different active operator profiles.
- [ ] For at least five minutes, alternate authorised test Task progress/refresh
      actions across all ten tablets. Every tablet retains the intended Employee.
      ERPNext stays signed in. No unrelated `Operator Switched` event appears.
- [ ] Repeat using the same Station label on all tablets. Repeat using the same
      Employee card on two authorised tablets; any task concurrency/ownership
      restrictions continue to be decided by the owning task workflow.
- [ ] Switch operator on tablet A using the existing scanner/touch action. A's old
      session ends as **Operator Switched**; all other tablets stay active. Repeat
      while changing or clearing A's Station label.
- [ ] Explicitly log out A. The other nine tablets remain signed in. Ordinary
      document permission errors still retain a valid operator login, as before.
- [ ] Two tabs in A's browser intentionally share the operator. Switching one tab
      changes the browser's operator; no other physical tablet is affected.
- [ ] Let B remain genuinely idle beyond the configured interval while performing
      authorised work on C. B requires a new scan; C continues. Profile
      deactivation and removal of authority are also still rejected.
- [ ] Verify that normal Company/workstation restrictions and private mobile
      pairing/Driver bridge behaviour are unchanged.
- [ ] During concurrent login tests, check the session audit for exactly one active,
      unexpired operator session per new browser login; repeated switches within
      one browser do not leave two new bound sessions active.

Read-only diagnostic in the affected Bench console (after migration):

```python
print('Inactivity minutes:', frappe.db.get_single_value(
    'CFG Kanban Settings', 'operator_session_timeout_minutes'))
for row in frappe.get_all('CFG Kanban Operator Session',
        fields=['name', 'employee', 'terminal_user', 'station', 'active',
                'expires_on', 'ended_on', 'end_reason', 'terminal_browser_hash'],
        order_by='creation desc', limit_page_length=20):
    print(row.name, row.employee, row.terminal_user, 'Station:', row.station,
          'Active:', row.active, 'Browser bound:', bool(row.terminal_browser_hash),
          'Expires:', row.expires_on, 'Ended:', row.ended_on, 'Reason:', row.end_reason)
frappe.db.rollback()
```

Do not paste cookies, session tokens, badge secrets or stored hashes. **Operator
Switched** points to a switching event; **Inactive Timeout** / expired timestamp
points to the configured idle rule. A stored `active=1` flag alone does not prove
that the timestamp is still valid. If ERPNext itself logs out, investigate its
separate login/session policy as well; this correction concerns Kanban identity.

## Automated verification

- `test_operator_terminal_isolation.py` executes real lifecycle functions with ten
  synthetic browser SIDs, blank/shared Station labels, same Employee, local
  switching/logout, wrong-browser rejection, expiry, permissions, legacy/server
  compatibility, development proxy and simultaneous login transactions. Its row
  locks are a model, not native MariaDB acceptance.
- `test_operator_session_health.py` and the existing shared-session UI suites keep
  health checks read-only and preserve valid logins on document failures, hidden
  panel refreshes and late replies.
- `run_parallel_operator_sessions_browser.mjs` uses ten isolated real Chrome
  contexts and the same real Python auth functions over a synthetic DB. It checks
  independent ERP browser cookies/localStorage, concurrent login, simulated
  two-minute work, local switch/logout, wrong-browser use and same-browser tabs.
  Set `CFG_SESSION_TEST_PYTHON` to the existing Python test interpreter; no new
  Python package or production runtime is required.

Native Frappe transactions, the actual deployed reverse proxy/ERP session
configuration and physical tablets must still pass the checklist above. This
change creates no Movement Manifest, Stock Entry, Delivery Note or stock ledger
movement and does not constitute production package acceptance.

Local verification on 7 December 2026, base `fdc7a0f` plus this working change:
171 Python regression tests passed; 69 session/UI tests passed; all 9 checks in
the ten-context Chrome runner passed. Native Frappe/physical-tablet acceptance is
pending. No deployed server, session, ERP User or stock record was altered.
