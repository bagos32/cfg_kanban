/* Receiving-tag preview inside the existing Certificate dialogs. No stock writes. */
(function (root) {
    "use strict";
    function attach({dialog, context, state, frappe, translate: t, rearm, mode}) {
        const owner = {run:context.run.name, cycle:context.run.kanban_cycle,
            token:state.session_token, employee:state.operator?.employee};
        let result = null, choice = null, selection = null, armed = false, busy = false, stamp = "", error = "";
        const e = value => frappe.utils.escape_html(String(value ?? ""));
        const sources = () => (dialog.cfg_certificate_sources || []).map(row => ({scan_value:row.scan_value,
            qty:row.qty, source_identity:row.source_identity}));
        const sourceKey = () => mode === "start" ? JSON.stringify(sources()) : owner.run;
        const current = () => state.active_certificate_dialog?.dialog === dialog &&
            state.session_token === owner.token && state.operator?.employee === owner.employee &&
            state.context?.certificate_process?.run?.name === owner.run && dialog.$wrapper?.is(":visible");
        const warning = () => Boolean(result?.warning && !choice);
        function message(cause) {
            const body = cause?.responseJSON || cause || {};
            try {
                const list = JSON.parse(body._server_messages || "[]");
                const first = typeof list[0] === "string" ? JSON.parse(list[0]) : list[0];
                if (first?.message) return String(first.message);
            } catch (_) { /* Use the server's safe readable fallback. */ }
            return body.message || body.exception || t("Receiving tag check failed. Review and scan again.");
        }
        function render() {
            if (result && stamp !== sourceKey()) {result = null; choice = null; selection = null;}
            const notice = busy ? t("Checking receiving tag; no claim or reservation is created.") : armed ?
                t("Scan the separate receiving tag. Selected source inputs and quantities are kept.") : !result ?
                t("After selecting sources, scan Certificate Output Tag, then the intended receiving tag before Confirm.") :
                result.warning || t("Receiving tag reviewed. Normal Batch, expiry, certificate and stock checks still apply.");
            const options = warning() ? `<div class="mt-2">
                <button type="button" class="btn btn-primary cfg-cert-destination-choice" data-choice="1">1. ${t("Use Separate Tag")}</button>
                ${result.can_standalone ? `<button type="button" class="btn btn-default cfg-cert-destination-choice" data-choice="2">2. ${t("Continue With Standalone Top-Up")}</button>` : ""}
                <p>${t("Scan the numbered choice, then Confirm. Cancel closes without starting or recording output.")}</p>
                ${selection ? `<strong>${t("Selected choice")}: ${e(selection)}</strong>` : ""}</div>` : "";
            dialog.get_field("receiving_tag_review")?.$wrapper.html(`<div class="alert alert-${warning() || error ? "warning" : "info"}" role="status">
                <strong>${t("Receiving Tag")}: ${e(dialog.get_value("output_tag") || "—")}</strong><br>${e(notice)}
                ${choice === "standalone" ? `<br><strong>${t("Standalone top-up explicitly confirmed. Later incompatible cycles cannot join.")}</strong>` : ""}
                ${error ? `<div class="text-danger" role="alert">${e(error)}</div>` : ""}${options}</div>`);
            dialog.get_field("receiving_tag_review")?.$wrapper.find(".cfg-cert-destination-choice").on("click", async function () {
                await choose(Number(this.dataset.choice));
            });
            dialog.cfg_certificate_coach?.refresh();
        }
        function notice(text) {error = text; render(); rearm(dialog); return false;}
        async function preview() {
            if (busy || !current()) return null;
            const scan = String(dialog.get_value("output_tag") || "").trim();
            if (!scan) {armed = true; notice(t("Scan the intended receiving tag before confirming.")); return null;}
            if (mode === "start" && !sources().length) {notice(t("Select the exact source inputs before scanning the receiving tag.")); return null;}
            const snapshot = sourceKey(), old = result, oldChoice = choice;
            busy = true; error = ""; render();
            try {
                const response = await frappe.call({method:"cfg_kanban.services.certificate_output_preview.preview_certificate_destination",
                    silent:true, args:{cycle_name:owner.cycle, scan_value:scan,
                        sources:mode === "start" ? JSON.stringify(sources()) : undefined,
                        operator_session_token:owner.token}});
                if (!current() || snapshot !== sourceKey() || scan !== String(dialog.get_value("output_tag") || "").trim()) return null;
                const value = response.message;
                if (!value?.fingerprint || !value.tag_code || !["normal", "work_order_mismatch", "unverified"].includes(value.status)) {
                    throw new Error(t("The server did not confirm the receiving tag. Scan again."));
                }
                result = value; stamp = snapshot; selection = null; armed = false;
                choice = value.status === "normal" ? "normal" :
                    ((old?.fingerprint === value.fingerprint && oldChoice === "standalone") || value.acknowledged_choice === "standalone") && value.can_standalone ? "standalone" : null;
                return value;
            } catch (cause) {
                if (current()) {result = null; choice = null; notice(message(cause));}
                return null;
            } finally {busy = false; if (current()) {render(); rearm(dialog);}}
        }
        async function choose(number) {
            if (!current() || busy || dialog.cfg_starting || dialog.certificate_progress_pending) return;
            if (number === 1) {
                result = null; choice = null; selection = null; error = ""; armed = true;
                await dialog.set_value("output_tag", "");
            } else if (number === 2 && result?.can_standalone && result.status === "work_order_mismatch") {
                choice = "standalone"; selection = null; error = "";
            } else return notice(t("Select a displayed receiving-tag choice."));
            render(); rearm(dialog);
        }
        const api = {
            render, current,
            get busy() {return busy;},
            // Read-only display state; acknowledgement/proof and claims remain private.
            get view() {return {busy,armed,needs_choice:warning(),selection,
                can_standalone:Boolean(result?.can_standalone),warning:result?.warning || "",error};},
            async destination(value) {
                if (dialog.cfg_start_request || dialog.certificate_progress_pending) return notice(t("An acknowledgement is pending. Retry unchanged or Cancel."));
                if (busy || !current()) return false;
                result = null; choice = null; selection = null;
                await dialog.set_value("output_tag", value);
                void root.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog, field:"output_tag", scan:value, state, frappe, translate:t});
                return preview();
            },
            async prepare() {
                if (busy || !current()) return false;
                if (!await preview() || warning()) return false;
                return {tag_code:result.tag_code, fingerprint:result.fingerprint, choice};
            },
            async scan(value) {
                const upper = value.toUpperCase();
                if (dialog.cfg_start_request || dialog.certificate_progress_pending) return false;
                if (upper === "CFG:CMD:CERTIFICATE_OUTPUT_TAG") {
                    armed = true; error = ""; render(); rearm(dialog); return true;
                }
                if (warning()) {
                    const match = /^CFG:SELECT:(10|[1-9])$/.exec(upper);
                    if (match) {
                        const number = Number(match[1]);
                        if (number !== 1 && !(number === 2 && result.can_standalone)) notice(t("Select a displayed receiving-tag choice."));
                        else {selection = number; error = ""; render(); rearm(dialog);}
                        return true;
                    }
                    if (upper === "CFG:CMD:CONFIRM") {
                        if (selection === null) notice(t("Choose Use Separate Tag or a permitted standalone top-up before confirming."));
                        else await choose(selection);
                        return true;
                    }
                }
                if (!/^CMD:/i.test(value) && !upper.startsWith("CFG:CMD:") && !upper.startsWith("CFG:SELECT:") && !upper.startsWith("CFG:QTY:") &&
                        (armed || (mode !== "start" && state.active_certificate_dialog?.target === "output_tag"))) {
                    await api.destination(value); return true;
                }
                return false;
            },
            async rejected(cause) {
                result = null; choice = null; selection = null;
                const text = message(cause);
                await preview();
                if (current()) notice(text);
            },
        };
        render();
        return api;
    }
    root.cfg_certificate_output_destination = {attach};
    if (typeof module === "object" && module.exports) module.exports = {attach};
})(globalThis);
