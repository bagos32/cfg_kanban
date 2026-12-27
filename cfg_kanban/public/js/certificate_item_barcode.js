/* Optional scanner-led Item identity gate inside the existing Certificate Start dialog. */
(function (root) {
    "use strict";
    function attach({dialog, context, state, frappe, translate: t, rearm, renderInputs}) {
        const owner = {run: context.run.name, cycle: context.run.kanban_cycle,
            token: state.session_token, employee: state.operator?.employee};
        const shared = Boolean(context.run.unified_inputs), gate = context.item_barcode_gate;
        let pending = null, pendingSource = null, single = null, editing = null, latest = null, busy = false, lastError = "";
        const e = value => frappe.utils.escape_html(String(value ?? ""));
        const current = () => state.active_certificate_dialog?.dialog === dialog &&
            state.active_certificate_dialog.mode === "start" && state.session_token === owner.token &&
            state.operator?.employee === owner.employee && state.context?.certificate_process?.run?.name === owner.run &&
            state.context?.certificate_process?.run?.kanban_cycle === owner.cycle && dialog.$wrapper?.is(":visible");
        const rows = () => shared ? dialog.cfg_certificate_sources : (single ? [single] : []);
        const invalidate = (row, error) => {
            if (error.responseJSON?.exc_type === "CertificateItemBarcodeError" || error.exc_type === "CertificateItemBarcodeError") row.barcode_verification = null;
        };
        function replaceBarcode() {
            if (!shared) single = null;
            else if (editing !== null && rows()[editing]) rows()[editing].barcode_verification = null;
        }
        function check() {
            if (!current()) throw new Error(t("Work context changed; open Start Certificate Process and scan again."));
        }
        function errorText(error) {
            const body = error?.responseJSON || error || {};
            try {
                const messages = JSON.parse(body._server_messages || "[]");
                const first = typeof messages[0] === "string" ? JSON.parse(messages[0]) : messages[0];
                if (first?.message) return String(first.message);
            } catch (_) { /* Preserve a readable fallback when an error is not structured. */ }
            return body.message || body.exception || t("Scan rejected. Review the source and scan again.");
        }
        function notice(value) {
            lastError = String(value);
            render();
            frappe.show_alert?.({message:e(lastError), indicator:"orange"});
            rearm(dialog);
            return false;
        }
        function render() {
            const selected = rows();
            const ready = selected.length && selected.every(row => row.barcode_verification);
            const next = pending ? t("Next: scan the exact source Stock Tag or bin") : editing !== null ?
                t("Next: edit this lot's quantity or Confirm. Add Scanned Material Input arms another lot; Scan Item Barcode replaces this lot.") :
                ready ? (shared ? t("Next: Confirm to start, or scan the printed Item Barcode for another lot") :
                    t("Next: Confirm to start, or use Scan Item Barcode to replace this source")) : t("Next: scan the printed Item Barcode");
            dialog.get_field("item_barcode_status")?.$wrapper.html(`<div class="alert alert-info">
                <strong>${t("Expected Item")}: ${e(gate.expected_item)}</strong> · ${e(gate.item_name || "")}
                ${gate.brand ? `<br>${t("Brand")}: ${e(gate.brand)}` : ""}
                ${gate.variant ? `<br>${t("Printed Brand / Variant")}: ${e(gate.variant)}` : ""}
                <br><strong>${next}</strong>
                ${pending ? `<br>${t("Printed Item Barcode matched")}: ${e(pending.barcode)}` : ""}
                ${!shared && single ? `<br><span class="text-${single.barcode_verification ? "success" : "danger"}">
                    ${single.barcode_verification ? t("Item Barcode Verified") : t("Waiting for Item Barcode")}</span>
                    · ${e(single.item_barcode)} · ${e(single.source_code)} · ${e(single.qty)} ${e(context.run.stock_uom)}` : ""}
                ${shared && selected.length ? `<br>${t("Verified lots")}: ${selected.filter(row => row.barcode_verification).length} / ${selected.length}` : ""}
                ${editing !== null ? `<br>${t("Selected lot: quantity edits keep this check. Use the Scan Item Barcode command before replacing its source.")}` : ""}
                ${lastError ? `<div class="text-danger mt-2" role="alert">${e(lastError)}</div>` : ""}
            </div>`);
            if (shared) renderInputs(dialog);
        }
        async function work(action) {
            if (busy || dialog.cfg_starting) return notice(t("Wait for the current barcode/source check."));
            if (dialog.cfg_start_request) return notice(t("A Start acknowledgement is pending. Confirm retries the original selection; Cancel and reload the Card before changing material."));
            busy = true; dialog.cfg_input_busy = true;
            try {check(); const result = await action(); lastError = ""; return result;}
            catch (error) {
                if (current()) notice(errorText(error));
                return false;
            } finally {busy = false; dialog.cfg_input_busy = false; if (current()) {render(); rearm(dialog);}}
        }
        async function request(method, args) {
            check();
            const response = await frappe.call({method, silent:true, args: {...args, cycle_name: owner.cycle,
                operator_session_token: owner.token}});
            check();
            return response.message;
        }
        async function preview(scan, qty, proof = null) {
            const method = shared ? "cfg_kanban.services.certificate_inputs.preview_certificate_input" :
                "cfg_kanban.services.certificate_item_barcode.preview_certificate_source";
            const row = await request(method, {scan_value: scan, qty,
                barcode_scan_event: proof ? undefined : pending?.scan_event,
                barcode_verification: proof || undefined});
            if (!row || !row.barcode_verification || !row.source_identity || !row.item_barcode || Number(row.qty) !== qty) {
                throw new Error(t("The server did not confirm this source barcode. Keep the lot unverified and scan again."));
            }
            return row;
        }
        function validateTotal(row, replacing) {
            const selected = rows();
            if (shared && selected.some((value, index) => index !== replacing && value.source_identity === row.source_identity)) {
                throw new Error(t("This physical lot is already selected. Choose its numbered row to edit quantity."));
            }
            const total = selected.reduce((sum, value, index) => sum + (index === replacing ? 0 : Number(value.qty)), Number(row.qty));
            if (total > Number(context.run.planned_qty) + 0.000001) throw new Error(t("Combined inputs exceed this Card quantity."));
        }
        async function acceptSource(value) {
            if (!pending) throw new Error(t("Scan the printed Item Barcode before each new source lot."));
            if (!value) throw new Error(t("Scan the exact source Stock Tag or bin."));
            await dialog.set_value("source_tag", value);
            check();
            void root.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog, field:"source_tag", scan:value,
                state, frappe, translate:t});
            const qty = Number(dialog.get_value("selected_qty"));
            if (!(qty > 0) || !Number.isFinite(qty)) throw new Error(t("Scan a positive Material Quantity."));
            const row = await preview(value, qty);
            validateTotal(row, shared ? editing : 0);
            if (shared) {
                if (editing === null) dialog.cfg_certificate_sources.push(row);
                else dialog.cfg_certificate_sources[editing] = row;
                const index = editing === null ? dialog.cfg_certificate_sources.length - 1 : editing;
                dialog.cfg_certificate_selected = index;
                dialog.cfg_certificate_source_page = Math.floor(index / 10);
                latest = index;
            } else single = row;
            pending = null; pendingSource = null; editing = null;
            return true;
        }
        const api = {
            current, owner,
            get single() {return single;},
            showError(error) {if (current()) return notice(errorText(error));},
            startError(error) {
                if (!current()) return;
                if (error?.responseJSON?.exc_type || error?.exc_type) return notice(errorText(error));
                return notice(t("Start acknowledgement is unavailable. Keep this selection and use Confirm to retry unchanged.") + " " + errorText(error));
            },
            async arm() {
                if (busy || dialog.cfg_starting) return notice(t("Wait for the current barcode/source check."));
                if (dialog.cfg_start_request) return notice(t("A Start acknowledgement is pending. Confirm retries the original selection; Cancel and reload the Card before changing material."));
                check(); pending = null; pendingSource = null; latest = null; replaceBarcode();
                lastError = "";
                await dialog.set_value("source_tag", "");
                render(); rearm(dialog);
            },
            async select(index) {
                check();
                if (busy || dialog.cfg_starting || !rows()[index]) return;
                if (dialog.cfg_start_request) return notice(t("A Start acknowledgement is pending. Confirm retries the original selection; Cancel and reload the Card before changing material."));
                editing = index; pending = null; pendingSource = null;
                await dialog.set_value("selected_qty", rows()[index].qty);
                await dialog.set_value("source_tag", rows()[index].scan_value);
                render(); rearm(dialog);
            },
            removed() {editing = null; latest = null; pending = null; pendingSource = null; render();},
            source(value) {return work(() => {pendingSource = value; return acceptSource(value);});},
            addCurrent() {
                return work(async () => {
                    if (shared && !pending) {
                        editing = null; latest = null; pendingSource = null;
                        await dialog.set_value("source_tag", "");
                        return true;
                    }
                    return acceptSource(dialog.get_value("source_tag"));
                });
            },
            async scan(value) {
                if (dialog.cfg_start_request) {
                    notice(t("A Start acknowledgement is pending. Confirm retries the original selection; Cancel and reload the Card before changing material."));
                    return true;
                }
                const upper = value.toUpperCase();
                if (upper === "CFG:CMD:CERTIFICATE_ITEM_BARCODE") {await api.arm(); return true;}
                const quantity = /^CFG:QTY:(MATERIAL|GOOD|REJECT):([+-]?\d+(?:\.\d+)?)$/i.exec(value);
                if (quantity) {
                    await work(async () => {
                        const index = pending ? null : (shared ? (editing !== null ? editing : latest) : (single ? 0 : null));
                        const row = index === null ? null : rows()[index];
                        const before = Number(row ? row.qty : dialog.get_value("selected_qty") || 0), instruction = quantity[2];
                        const qty = Math.max(0, /^[+-]/.test(instruction) ? before + Number(instruction) : Number(instruction));
                        if (!Number.isFinite(qty) || !(qty > 0)) throw new Error(t("Scan a positive Material Quantity."));
                        await dialog.set_value("selected_qty", qty);
                        if (row) {
                            try {
                                const checked = await preview(row.scan_value, qty, row.barcode_verification);
                                validateTotal(checked, index);
                                if (shared) dialog.cfg_certificate_sources[index] = checked; else single = checked;
                            } catch (error) {invalidate(row, error); throw error;}
                        } else if (pending && pendingSource) {
                            await acceptSource(pendingSource);
                        }
                    });
                    return true;
                }
                if (/^CFG:(CMD|QTY|SELECT):/.test(upper)) return false; // Commands stay separate from physical identities.
                await work(async () => {
                    if (pending) {pendingSource = value; return acceptSource(value);}
                    latest = null; pendingSource = null;
                    replaceBarcode();
                    const token = frappe.utils.get_random(24);
                    const result = await request("cfg_kanban.services.certificate_item_barcode.scan_item_barcode",
                        {barcode:value, event_token:token});
                    if (!result?.scan_event || !result.barcode || result.matched_item !== gate.expected_item) {
                        throw new Error(t("The server did not confirm the expected Item Barcode; scan again."));
                    }
                    pending = result;
                    await dialog.set_value("source_tag", "");
                });
                return true;
            },
            prepare() {
                return work(async () => {
                    if (pending) throw new Error(t("Scan the exact source for the new printed Item Barcode before Confirm."));
                    if (!rows().length) throw new Error(t("Scan the printed Item Barcode, source Stock Tag/bin and Material Quantity before Confirm."));
                    for (const row of rows()) {
                        if (!row.barcode_verification) throw new Error(t("A selected lot is waiting for its printed Item Barcode. Choose its number and scan again."));
                        try {
                            const checked = await preview(row.scan_value, Number(shared ? row.qty : dialog.get_value("selected_qty")), row.barcode_verification);
                            validateTotal(checked, shared ? dialog.cfg_certificate_sources.indexOf(row) : 0);
                            Object.assign(row, checked);
                        } catch (error) {invalidate(row, error); throw error;}
                    }
                    check(); return true;
                });
            },
        };
        render();
        return api;
    }
    root.cfg_certificate_item_barcode = {attach};
    if (typeof module !== "undefined" && module.exports) module.exports = {attach};
})(typeof globalThis !== "undefined" ? globalThis : window);
