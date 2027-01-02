frappe.pages["kanban-logistics"].on_page_load = function (wrapper) {
	const TERMINAL_STATES = new Set(["Received", "Billing Pending", "Partially Billed", "Billed", "Closed", "Cancelled"]);
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Kanban Logistics"), single_column: true });
	const field_assets = frappe.require(["cfg_kanban.bundle.css", "cfg_kanban_field_ui.bundle.js"]);
	const session_key = "cfg_kanban_operator_session";
	const last_manifest_key = "cfg_kanban_last_manifest";
	const last_reconciliation_key = "cfg_kanban_last_reconciliation";
	const live_poll_ms = 15000;
	const state = { token: localStorage.getItem(session_key), operator: null, routes: [],
		manifests: [], recent_manifests: [], internal_transfers: [], manifest: null,
		delivery_sessions: [], return_cases: [], vehicle_warehouses: [], open_reconciliations: [],
		recent_reconciliations: [], can_reconcile: false, reconciliation: null,
		lookup: null, scan_mode: "lookup", live_timer: null, live_revision: null,
		dispatch_plan_line: null, dispatch_busy: false, live_request: false, interaction_epoch: 0, lookup_epoch: 0, home_point_page: 0 };
	field_assets.then(() => window.cfg_field_ui?.mountSwitch(page, "logistics", () => ({employee: state.operator?.employee})));
	const $sticky = $("<div class='cfg-logistics-sticky'></div>").appendTo(page.main);
	const $scanner = $(`<div class="frappe-card cfg-logistics-scanner">
		<div class="cfg-logistics-scanner-head"><div><strong>${__("Logistics Scanner")}</strong>
			<small>${__("Scan operator, Manifest ID, or preprinted Stock Tag")}</small></div>
			<span class="indicator-pill orange scanner-state">${__("Operator required")}</span></div>
		<div class="cfg-logistics-scan-row">
			<input class="form-control logistics-scan-input" autocomplete="off" spellcheck="false"
				placeholder="${__("Scan Kanban Card, Stock Tag, DPL, or KMF number")}">
			<button class="btn btn-primary camera-scan">${__("Scan with Camera")}</button>
		</div><div class="cfg-logistics-scanner-footer">
			<div class="scanner-message text-muted"><small>${__("Ready")}</small></div>
			<div class="cfg-logistics-compact-identity" aria-hidden="true"></div>
		</div>
	</div>`).appendTo($sticky);
	const $compact_identity = $scanner.find(".cfg-logistics-compact-identity");
	const $identity = $("<div class='cfg-logistics-identity-host'></div>").appendTo(page.main);
	const $lookup = $("<div class='cfg-logistics-lookup mt-3'></div>").appendTo(page.main);
	const $active = $("<div class='cfg-logistics-active mt-3'></div>").appendTo(page.main);
	const $reconciliation = $("<div class='cfg-logistics-reconciliation mt-3'></div>").appendTo(page.main);
	const $actions = $(`<div class="cfg-logistics-toolbar mt-3 mb-3">
		<button class="btn btn-default driver-route">${__("Driver Route")}</button>
		<button class="btn btn-default view-lorry-route">${__("Lorry Route Sheet")}</button>
		<button class="btn btn-default customer-return-qc">${__("Customer Return QC")}</button>
		<button class="btn btn-default direct-customer-return">${__("Direct Customer Return")}</button>
		<button class="btn btn-primary new-manifest">${__("New Dispatch Manifest")}</button>
		<button class="btn btn-default stock-isolation">${__("FEFO / FIFO Isolation")}</button>
		<button class="btn btn-default move-container-stock">${__("Move / Repack")}</button>
		<button class="btn btn-default release-container-stock">${__("Release Stock Tag")}</button>
        <button class="btn btn-default reservation-inspection">${__("Reservations / Consume Pending")}</button>
		<button class="btn btn-default repack-help">${__("Scanner Help")}</button>
		<button class="btn btn-warning route-reconciliation">${__("Route Stock Count")}</button>
		<button class="btn btn-default refresh-logistics">${__("Refresh")}</button>
		<button class="btn btn-default clear-current">${__("Clear Screen")}</button>
		<button class="btn btn-primary switch-operator cfg-change-operator">${__("Scan / Change Operator")}</button>
		<button class="btn btn-default production-panel">${__("Production Panel")}</button>
		<button class="btn btn-default service-panel">${__("Service Panel")}</button>
	</div>`).appendTo(page.main);
	const $list = $("<div class='cfg-logistics-list'></div>").appendTo(page.main);

	$scanner.find(".logistics-scan-input").on("keydown", (event) => {
		if (!["Enter", "Tab"].includes(event.key) || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
		if (event.key === "Tab" && !String($scanner.find(".logistics-scan-input").val() || "").trim()) return;
		event.preventDefault(); event.stopPropagation();
		return process_scan();
	});
	$scanner.find(".camera-scan").on("click", camera_scan);
	$actions.find(".stock-isolation").on("click", () => open_stock_isolation());
    $actions.append('<button class="btn btn-default pack-loose-tag">'+__('Pack / View Loose Tag')+'</button>');
    $actions.find('.pack-loose-tag').on('click',()=>open_loose_tag());
	$actions.find(".move-container-stock").on("click", () => open_container_repack());
	$actions.find(".release-container-stock").on("click", () => open_container_repack(null,true));
    $actions.find(".reservation-inspection").on("click", () => open_reservations());
	$actions.find(".repack-help").on("click", repack_scanner_help);
	$actions.find(".view-lorry-route").on("click", () => open_lorry_route("driver"));
	$actions.find(".driver-route").on("click", () => window.cfg_field_ui ? window.cfg_field_ui.navigate("driver", {employee: state.operator?.employee}) : frappe.set_route("kanban-driver-route"));
	$actions.find(".customer-return-qc").on("click", () => frappe.set_route("kanban-return-qc"));
	$actions.find(".direct-customer-return").on("click", () => open_direct_customer_return());
	$actions.find(".new-manifest").on("click", new_manifest_dialog);
	$actions.find(".route-reconciliation").on("click", reconciliation_dialog);
	$actions.find(".refresh-logistics").on("click", load);
	$actions.find(".clear-current").on("click", clear_manifest_view);
	$actions.find(".switch-operator").on("click", identify_operator);
	$actions.find(".production-panel").on("click", () => frappe.set_route("kanban-operator"));
	$actions.find(".service-panel").on("click", () => frappe.set_route("kanban-tasks"));
	install_compact_identity_scroll();
	page.set_primary_action(__("Refresh"), load, "refresh");
	page.add_inner_button(__("Identify Operator"), identify_operator);

	function is_current_panel() {
		return frappe.get_route?.()?.[0] === "kanban-logistics";
	}

	function load_is_current(token, epoch) {
		return is_current_panel() && state.load_epoch === epoch &&
			state.token === token && localStorage.getItem(session_key) === token;
	}

	async function load() {
		const home_point_card = state.lookup?.home_point_contents?.location_card;
		const load_epoch = state.load_epoch = (state.load_epoch || 0) + 1;
		state.interaction_epoch += 1;
		sync_session_from_storage();
		if (!state.token) return show_login(globalThis.cfg_operator_session?.endMessage(localStorage));
		const requested_token = state.token;
		try {
			let live_revision = null;
			try {
				const live = await frappe.call({ method: "cfg_kanban.api.logistics.get_logistics_live_revision",
					args: { operator_session_token: state.token,
						selected_warehouse: state.lookup?.warehouse_operations?.warehouse, selected_manifest: state.manifest?.name || localStorage.getItem(last_manifest_key) },
					error: () => {} });
				live_revision = live.message?.revision || null;
			} catch (_live_error) { /* The console remains usable while the next live check retries. */ }
			if (!load_is_current(requested_token, load_epoch)) return;
			const response = await frappe.call({ method: "cfg_kanban.api.logistics.get_logistics_console",
				args: { operator_session_token: state.token } });
			if (!load_is_current(requested_token, load_epoch)) return;
			state.operator = response.message.operator;
			state.routes = response.message.routes || [];
			state.manifests = response.message.manifests || [];
			state.recent_manifests = response.message.recent_manifests || [];
			state.internal_transfers = response.message.internal_transfers || [];
			state.delivery_sessions = response.message.delivery_sessions || [];
			state.return_cases = response.message.return_cases || [];
			state.vehicle_warehouses = response.message.vehicle_warehouses || [];
			state.open_reconciliations = response.message.open_reconciliations || [];
			state.recent_reconciliations = response.message.recent_reconciliations || [];
			state.can_reconcile = Boolean(response.message.can_reconcile);
			state.live_revision = live_revision;
			state.scan_mode = "lookup";
			render_identity();
			const last_manifest = state.manifest?.name || state.manifest || localStorage.getItem(last_manifest_key);
			if (last_manifest) await open_manifest(last_manifest, { quiet: true, restore: true });
			else render_active();
			const last_reconciliation = localStorage.getItem(last_reconciliation_key);
			if (last_reconciliation) await open_reconciliation(last_reconciliation, { quiet: true });
			else render_reconciliation();
			if (home_point_card || state.lookup?.warehouse_operations?.location_card) {
				const card=home_point_card || state.lookup.warehouse_operations.location_card;
				const fresh=await frappe.call({method:"cfg_kanban.api.logistics.lookup_logistics_tag",args:{scan_value:card,operator_session_token:requested_token}});
				if (!load_is_current(requested_token, load_epoch)) return;
				state.lookup=fresh.message;
			}
			if (!load_is_current(requested_token, load_epoch)) return;
			render_lookup();
			render_list();
			focus_scanner();
		} catch (error) {
			if (!load_is_current(requested_token, load_epoch)) return;
			const verdict = await confirm_session_failure(error, requested_token,
				() => load_is_current(requested_token, load_epoch));
			if (!load_is_current(requested_token, load_epoch)) return;
			if (verdict) {
				globalThis.cfg_operator_session.recordEnd(localStorage, verdict, "Logistics");
				clear_session(requested_token);
				show_login(__(verdict.message));
				return;
			}
			show_load_error(error);
		}
	}

	function clear_work_view() {
		state.lookup_epoch += 1; state.home_point_page = 0;
		state.loose_tag_action?.close();
		state.routes = []; state.manifests = []; state.recent_manifests = []; state.internal_transfers = [];
		state.delivery_sessions = []; state.return_cases = []; state.vehicle_warehouses = [];
		state.open_reconciliations = []; state.recent_reconciliations = []; state.can_reconcile = false;
		state.manifest = null; state.reconciliation = null; state.lookup = null;
		state.scan_mode = "lookup"; state.dispatch_plan_line = null; state.live_revision = null;
		$lookup.empty(); $active.empty(); $reconciliation.empty(); $list.empty();
	}

	function show_load_error(error) {
		clear_work_view();
		if (state.operator) render_identity();
		else $identity.text(__("Operator credential retained. Access to this panel could not be verified."));
		scanner_error(server_error_message(error, __("Could not refresh Logistics.")) + " " +
			__("Your operator login is retained. Retry this panel or open Driver Route."));
	}

	function sync_session_from_storage() {
		const stored_token = localStorage.getItem(session_key);
		if (stored_token === state.token) return false;
		state.lookup_epoch += 1; state.home_point_page = 0;
		state.token = stored_token;
		state.loose_tag_action?.close(); state.operator = null;
		state.routes = [];
		state.manifests = [];
		state.recent_manifests = [];
		state.internal_transfers = [];
		state.delivery_sessions = [];
		state.return_cases = [];
		state.vehicle_warehouses = [];
		state.open_reconciliations = [];
		state.recent_reconciliations = [];
		state.can_reconcile = false;
		state.reconciliation = null;
		state.manifest = null;
		state.lookup = null;
		state.scan_mode = "lookup";
		state.dispatch_plan_line = null;
		state.live_revision = null;
		return true;
	}

	function install_live_updates() {
		if (state.live_timer) window.clearInterval(state.live_timer);
		state.live_timer = window.setInterval(check_live_updates, live_poll_ms);
		$(page.main).off(".cfg_logistics_live_guard")
			.on("pointerdown.cfg_logistics_live_guard keydown.cfg_logistics_live_guard paste.cfg_logistics_live_guard",
				() => { state.interaction_epoch += 1; });
		$(document).off("visibilitychange.cfg_logistics_live").on("visibilitychange.cfg_logistics_live", () => {
			if (!document.hidden) window.setTimeout(check_live_updates, 400);
		});
	}

	async function check_live_updates() {
		// Do not synchronize a different panel's new login from a hidden Desk page.
		if (!is_current_panel() || document.hidden || !$(wrapper).is(":visible") || state.live_request) return;
		if (sync_session_from_storage()) return load();
		if (!state.token || !state.operator) return;
		const requested_token = state.token;
		const requested_epoch = state.interaction_epoch;
		if (!live_refresh_safe(requested_token, requested_epoch)) return;
		state.live_request = true;
		try {
			if (state.scan_mode === "lookup" && state.lookup?.home_point_contents &&
				!(await refresh_home_point_contents(requested_token, () => live_refresh_safe(requested_token, requested_epoch)))) return;
			const response = await frappe.call({
				method: "cfg_kanban.api.logistics.get_logistics_live_revision",
				args: { operator_session_token: requested_token,
					selected_warehouse: state.lookup?.warehouse_operations?.warehouse, selected_manifest: state.manifest?.name || null },
				error: () => {},
			});
			if (!live_refresh_safe(requested_token, requested_epoch)) return;
			const revision = response.message?.revision;
			if (!revision || revision === state.live_revision) return;
			const scroll_host = $(page.main).closest(".layout-main-section-wrapper").get(0);
			const previous_scroll = scroll_host ? scroll_host.scrollTop : 0;
			const apply_guard = () => live_refresh_safe(requested_token, requested_epoch);
			if (!(await refresh_list(false, apply_guard))) return;
			if (!(await refresh_live_work_context(apply_guard))) return;
			if (!apply_guard()) return;
			if (scroll_host) scroll_host.scrollTop = previous_scroll;
			state.live_revision = revision;
			$scanner.find(".scanner-message").html(
				`<small class="text-primary">${__("Live update received — logistics status refreshed.")}</small>`
			);
			frappe.show_alert({ message: __("Logistics work updated by a supervisor or another operator"),
				indicator: "blue" }, 7);
		} catch (error) {
			if (!live_refresh_safe(requested_token, requested_epoch)) return;
			const verdict = await confirm_session_failure(error, requested_token,
				() => live_refresh_safe(requested_token, requested_epoch));
			if (!live_refresh_safe(requested_token, requested_epoch)) return;
			if (verdict) {
				globalThis.cfg_operator_session.recordEnd(localStorage, verdict, "Logistics");
				clear_session(requested_token);
				show_login(__(verdict.message));
				return;
			}
			$scanner.find(".scanner-message").html(
				`<small class="text-warning">${__("Live check interrupted — retrying automatically.")}</small>`
			);
		} finally {
			state.live_request = false;
		}
	}

	function live_refresh_safe(requested_token, requested_epoch) {
		const stored_token = localStorage.getItem(session_key);
		const frozen = Number(frappe.dom?.freeze_count || 0) > 0 ||
			$("#freeze:visible, .freeze-message:visible").length > 0;
		return !state.dispatch_busy && is_current_panel() && !document.hidden && $(wrapper).is(":visible") && !$(".modal:visible").length &&
			!frozen && state.token === requested_token && stored_token === requested_token &&
			state.interaction_epoch === requested_epoch;
	}

	async function refresh_live_work_context(apply_guard = () => true) {
		if (state.manifest?.name) {
			try {
				const manifest = await frappe.call({ method: "cfg_kanban.api.logistics.get_manifest",
					args: { manifest_name: state.manifest.name,
						operator_session_token: state.token }, error: () => {} });
				if (!apply_guard()) return false;
				state.manifest = manifest.message;
				if (TERMINAL_STATES.has(state.manifest.state)) localStorage.removeItem(last_manifest_key);
				else localStorage.setItem(last_manifest_key, state.manifest.name);
				if ((state.scan_mode === "dispatch" &&
					!(state.manifest.can_dispatch && state.manifest.state === "Draft")) ||
					(state.scan_mode === "receipt" && !state.manifest.can_receive)) {
					state.scan_mode = "lookup";
				}
				render_active();
			} catch (_manifest_error) { /* Keep the selected work visible until a manual action resolves access. */ }
		}
		if (state.reconciliation?.name) {
			try {
				const reconciliation = await frappe.call({
					method: "cfg_kanban.services.route_reconciliation.get_route_reconciliation",
					args: { reconciliation_name: state.reconciliation.name,
						operator_session_token: state.token }, error: () => {},
				});
				if (!apply_guard()) return false;
				state.reconciliation = reconciliation.message;
				render_reconciliation();
			} catch (_reconciliation_error) { /* Keep the last safe view. */ }
		}
		if (state.lookup?.delivery_session?.name) {
			try {
				const delivery = await frappe.call({
					method: "cfg_kanban.services.customer_delivery.get_delivery_session",
					args: { delivery_session: state.lookup.delivery_session.name,
						operator_session_token: state.token }, error: () => {},
				});
				if (!apply_guard()) return false;
				state.lookup = { delivery_session: delivery.message };
				render_lookup();
			} catch (_delivery_error) { /* Keep the last safe view. */ }
		} else if (state.lookup?.dispatch_plan?.name) {
			try {
				const plan = await frappe.call({
					method: "cfg_kanban.services.dispatch_planning.get_dispatch_plan",
					args: { dispatch_plan: state.lookup.dispatch_plan.name,
						operator_session_token: state.token }, error: () => {},
				});
				if (!apply_guard()) return false;
				state.lookup = { dispatch_plan: plan.message };
				const armed_line = (plan.message.lines || []).find((row) =>
					row.name === state.dispatch_plan_line);
				if (!plan.message.can_reserve || (state.scan_mode === "dispatch-plan-tag" &&
					(!armed_line || Number(armed_line.reserved_qty || 0) >= Number(armed_line.requested_qty || 0)))) {
					if (state.scan_mode === "dispatch-plan-tag") {
						state.scan_mode = "lookup";
						state.dispatch_plan_line = null;
					}
				}
				if (state.scan_mode === "dispatch-plan-vehicle" && !plan.message.can_claim_vehicle) {
					state.scan_mode = "lookup";
				}
				render_lookup();
			} catch (_plan_error) { /* Keep the last safe view. */ }
		} else if (state.lookup?.warehouse_operations?.location_card) {
			try {
				const response=await frappe.call({method:"cfg_kanban.api.logistics.lookup_logistics_tag",
					args:{scan_value:state.lookup.warehouse_operations.location_card,operator_session_token:state.token},error:()=>{}});
				if (!apply_guard()) return false;
				state.lookup=response.message;render_lookup();
			} catch (_warehouse_error) { /* Retain the last acknowledged lorry/warehouse view. */ }
		} else if (state.lookup?.return_case?.name) {
			try {
				const return_case = await frappe.call({
					method: "cfg_kanban.services.customer_returns.get_return_case",
					args: { return_case: state.lookup.return_case.name,
						operator_session_token: state.token }, error: () => {},
				});
				if (!apply_guard()) return false;
				state.lookup = { return_case: return_case.message };
				render_lookup();
			} catch (_return_error) { /* Keep the last safe view. */ }
		}
		return apply_guard();
	}

	async function confirm_session_failure(error, token, current) {
		return globalThis.cfg_operator_session?.confirmInvalid({ error, token, current,
			call: async (method, args) => (await frappe.call({ method, args, error: () => {} })).message });
	}

	function operator_session_expired(error) {
		const response = error?.responseJSON || error || {};
		const detail = [error?.message, response.exception, response.exc, response._server_messages]
			.filter(Boolean).join(" ");
		return /operator session (?:expired|is not active|belongs to a different terminal login)|(?:this kanban )?operator profile is inactive|an authenticated kanban terminal user is required|ERP user is not authorized as a Kanban terminal/i.test(detail);
	}

	function show_login(message) {
		state.loose_tag_action?.close(); state.operator = null; state.manifest = null;
		$compact_identity.removeClass("is-visible").empty().attr("aria-hidden", "true");
		$identity.html(`<div class="alert alert-warning cfg-logistics-identity"><div><small>${__("Active operator")}</small>
			<strong>${__("Not identified")}</strong></div><button class="btn btn-primary login-operator">${__("Scan / Enter Operator")}</button></div>`);
		$identity.find(".login-operator").on("click", identify_operator);
		$active.html(`<div class="frappe-card text-center p-5"><h3>${__("Operator identification required")}</h3>
			<p class="text-muted">${message || __("Identify the operator before preparing or receiving a Manifest.")}</p></div>`);
		$lookup.empty(); $reconciliation.empty(); $list.empty(); update_scanner_state(); focus_scanner();
	}

	function render_identity() {
		const e = frappe.utils.escape_html;
		$identity.html(`<div class="alert alert-info cfg-logistics-identity"><div><small>${__("Active operator")}</small>
			<strong>${e(state.operator.employee_name || state.operator.employee)}</strong>
			<span>${e(state.operator.kanban_role || "")}</span>${globalThis.cfg_field_ui?.mirrorBadge?.(state.operator) || ""}</div>
			<div class="cfg-logistics-session-actions"><button class="btn btn-primary switch cfg-change-operator">${__("Change Operator")}</button>
			<button class="btn btn-default end">${__("End Session")}</button></div></div>`);
		$compact_identity.html(`<span class="indicator-pill green">${__("Operator")}</span>
			<strong>${e(state.operator.employee_name || state.operator.employee)}</strong>
			<small>${e(state.operator.kanban_role || "")}</small>${globalThis.cfg_field_ui?.mirrorBadge?.(state.operator) || ""}`);
		$identity.find(".switch").on("click", identify_operator);
		$identity.find(".end").on("click", () => frappe.confirm(__("End operator session?"), end_session));
		window.requestAnimationFrame(update_compact_identity_visibility);
		update_scanner_state();
	}

	function install_compact_identity_scroll() {
		const scroll_container = $(page.main).closest(".layout-main-section-wrapper").get(0) || window;
		$(scroll_container).off("scroll.cfg_logistics_identity")
			.on("scroll.cfg_logistics_identity", update_compact_identity_visibility);
		if (scroll_container !== window) {
			$(window).off("scroll.cfg_logistics_identity")
				.on("scroll.cfg_logistics_identity", update_compact_identity_visibility);
		}
		$(window).off("resize.cfg_logistics_identity")
			.on("resize.cfg_logistics_identity", update_compact_identity_visibility);
	}

	function update_compact_identity_visibility() {
		const full_identity = $identity.find(".cfg-logistics-identity").get(0);
		const sticky = $sticky.get(0);
		if (!state.operator || !full_identity || !sticky) {
			$compact_identity.removeClass("is-visible").attr("aria-hidden", "true");
			return;
		}
		const full_rect = full_identity.getBoundingClientRect();
		const sticky_rect = sticky.getBoundingClientRect();
		const show_compact = full_rect.bottom <= sticky_rect.bottom + 4;
		$compact_identity.toggleClass("is-visible", show_compact)
			.attr("aria-hidden", show_compact ? "false" : "true");
	}

	function certificate_printing_details_html(row) {
		let snapshot;
		try { snapshot = JSON.parse(row.stock_identity_snapshot || "{}"); }
		catch (_error) { return ""; }
		const evidence = (Array.isArray(snapshot?.certificate_output_evidence) ? snapshot.certificate_output_evidence : []).filter(run => run && typeof run === "object");
		const ranges = [];
		for (const run of evidence) {
			const episodes = Array.isArray(run.progress) && run.progress.length ? run.progress : [run];
			for (const episode of episodes) {
				if (!episode.first_output_serial && !episode.last_output_serial) continue;
				ranges.push([episode.first_output_serial || "?", episode.last_output_serial || "?"].join(" – "));
			}
		}
		const dates = [...new Set(evidence.flatMap(run =>
			[run, ...(Array.isArray(run.progress) ? run.progress : [])].map(episode => episode?.printed_expiry).filter(Boolean)))];
		const expiry = dates.length ? `<small>${__("Printed expiry")}: ${dates.map(value => frappe.utils.escape_html(value)).join("; ")}</small>` : "";
		const serials = ranges.length ? `<small>${__("Printed serial boundaries (source evidence)")}: ${[...new Set(ranges)].map(value => frappe.utils.escape_html(value)).join("; ")}</small>` : "";
		return expiry + serials;
	}

	function render_active() {
		if (!state.manifest) {
			$active.html(`<div class="frappe-card cfg-logistics-empty"><h3>${__("No Manifest selected")}</h3>
				<p>${__("Scan a Stock Tag for status lookup, create a Manifest, or select one below.")}</p></div>`);
			update_scanner_state();
			return;
		}
		const m = state.manifest; const e = frappe.utils.escape_html;
		const plan_loading = Boolean(m.dispatch_plan_loading || m.dispatch_recovery);
		const receipt_mode = ["Dispatched", "Awaiting Receipt", "Receipt Document Pending"].includes(m.state) || m.receipt_retry_available;
		const physical_lines = (m.lines || []).filter((row) => row.line_kind !== "ERP Stock without Physical Tag");
		const receipt_scanned = physical_lines.filter((row) => row.receipt_scanned).length;
		const tag_policy = m.transfer_tag_policy && m.transfer_tag_policy !== "Manifest Scan" ?
			`<div class="alert alert-secondary"><strong>${__("Warehouse Transfer Tags")}:</strong> ${e(m.transfer_tag_policy)}</div>` : "";
		const inventory_notice = m.inventory_control_pending ?
			`<div class="alert alert-warning"><strong>${__("Inventory mode awaiting first tag")}</strong> · ${__("The first accepted tag permanently locks this Manifest to ERP stock or Kanban operational inventory. Do not mix both types in one Manifest.")}</div>` : "";
		const non_stock_notice = m.non_stock_operational_tracking ?
			`<div class="alert alert-info"><strong>${__("Kanban operational inventory")}</strong> · ${__("This ERPNext Item does not maintain stock. Physical tags and the Handling Unit ledger control quantity and location; no Stock Entry will be created.")}</div>` : "";
		const confirmation_notice = m.manifest_type === "Internal Warehouse Transfer" ?
			(m.internal_transfer_mode === "Goods in Transit" ?
				`<div class="alert alert-secondary"><strong>${__("Dispatch and receipt required")}</strong> · ${__("Dispatch moves the tags to the Transit Warehouse. The destination operator must scan and confirm receipt.")}</div>` :
				`<div class="alert alert-secondary"><strong>${__("Direct transfer")}</strong> · ${__("Dispatch confirmation moves the tags directly to the destination and completes the Manifest.")}</div>`) : "";
		let mode_notice = `<div class="alert alert-info"><strong>${__("View-only lookup")}</strong> · ${__("Scanning a Stock Tag will show its status and will not change this Manifest.")}</div>`;
		if (state.scan_mode === "dispatch") mode_notice = plan_loading ?
			`<div class="alert alert-warning"><strong>${__("TAG LOADING SCAN ARMED")}</strong> · ${e(m.name)} · ${__("Scan each already-reserved physical Stock Tag as it is loaded into the claimed lorry.")}</div>` :
			`<div class="alert alert-warning"><strong>${__("DISPATCH SCANNING ARMED")}</strong> · ${e(m.name)} · ${__("Scanned tags will be added to this Manifest.")}</div>`;
		if (state.scan_mode === "receipt") mode_notice = `<div class="alert alert-success"><strong>${__("RECEIPT SCANNING ARMED")}</strong> · ${e(m.name)} · ${__("Only tags listed on this Manifest will be accepted.")}</div>`;
		const dispatch_request = m.dispatch_posting_request;
		const dispatch_notice = dispatch_request && ["Pending", "Running"].includes(dispatch_request.state) ?
			`<div class="alert alert-info" role="status">${__("ERP dispatch request")}: <strong>${e(dispatch_request.command_name)}</strong> · ${e(dispatch_request.state)}. ${__("The recorded transfer is waiting for the worker. Refresh this Manifest to review its outcome; do not create another transfer.")}</div>` : "";
		const rendered_container_actions = new Set();
		const lines = (m.lines || []).map((row) => {
			const scan_status = window.cfg_field_ui?.manifestStatus(row, m);
			const show_container_remove = row.container_handling_unit &&
				!rendered_container_actions.has(row.container_handling_unit);
			if (show_container_remove) rendered_container_actions.add(row.container_handling_unit);
			return `<div class="cfg-logistics-line${scan_status ? (scan_status.color === "green" ? " cfg-scan-confirmed" : " cfg-scan-pending") : ""}" data-manifest-line="${e(row.name)}">
			<div><strong>${e(row.visible_code || row.line_kind || __("ERP Stock"))}</strong><small>${e(row.item_code)} · ${e(row.batch_no || __("No Batch"))}</small><small>${__("Certificate Set")}: ${e(row.process_certificate_set || "-")} · ${__("Expiry")}: ${e(row.expiry_date || "-")}</small>${certificate_printing_details_html(row)}
				${row.container_visible_code ? `<small>${__("Inside container")}: <strong>${e(row.container_visible_code)}</strong></small>` : ""}</div>
			<div><strong>${format_number(row.dispatch_qty)} ${e(row.stock_uom)}</strong>
				<small>${scan_status ? window.cfg_field_ui.badge(scan_status) : row.receipt_scanned ? __("Receipt scan confirmed") :
					plan_loading ? (row.loading_confirmed ? __("Physical loading confirmed") : __("Awaiting loading confirmation")) : e(row.state)}</small></div>
				${!m.dispatch_recovery && plan_loading && m.state === "Draft" && row.line_kind === "ERP Stock without Physical Tag" && !row.loading_confirmed ? `<button class="btn btn-xs btn-primary confirm-plan-untagged" data-line="${e(row.name)}">${__("Confirm Physical Pick")}</button>` : ""}
				${!plan_loading && m.state === "Draft" && state.scan_mode === "dispatch" && row.handling_unit && (!row.container_handling_unit || show_container_remove) ? `<button class="btn btn-xs btn-danger remove-line" data-unit="${e(row.handling_unit)}" data-line="${e(row.name)}">${row.container_visible_code ? __("Remove Container") : __("Remove")}</button>` : ""}
				${!plan_loading && m.state === "Draft" && !row.handling_unit ? `<button class="btn btn-xs btn-danger remove-line" data-line="${e(row.name)}">${__("Remove")}</button>` : ""}
			</div>`;
		}).join("");
		$active.html(`<div class="frappe-card cfg-logistics-manifest">
			<div class="cfg-logistics-manifest-head"><div><small>${__("Viewed Manifest")}</small><h2>${e(m.name)}</h2>
				<strong>${e(m.manifest_type || __("Movement Manifest"))} · ${e(m.logistics_route)}</strong></div><span class="indicator-pill ${state_colour(m.state)}">${e(m.state)}</span></div>
			<div class="cfg-logistics-route"><div><small>${__("FROM")}</small><strong>${e(m.source_company)}</strong><span>${e(m.source_warehouse)}</span></div>
				<div class="cfg-logistics-arrow">→</div><div><small>${__("TO")}</small><strong>${e(m.destination_company)}</strong><span>${e(m.destination_warehouse)}</span></div></div>
			${mode_notice}${confirmation_notice}${inventory_notice}${tag_policy}${non_stock_notice}${dispatch_notice}
			${receipt_mode ? `<div class="cfg-logistics-receipt-progress"><strong>${__("Receipt scans: {0} of {1}", [receipt_scanned, physical_lines.length])}</strong><span>${m.can_receive ? (physical_lines.length ? __("Arm Receipt Scanning and scan every physical tag.") : __("This movement uses ERP stock without physical tags; confirm the physical receipt.")) : __("Switch to an operator assigned to the route's Receipt Responsibility.")}</span></div>` : ""}
			<div class="cfg-logistics-lines">${lines || `<div class="text-muted p-3">${__("No tags scanned")}</div>`}</div>
			<div class="cfg-logistics-docs"><span>${e(m.dispatch_document_type || __("Dispatch document"))}: <strong>${e(m.dispatch_stock_entry || m.dispatch_delivery_note || __("Not created"))}</strong></span>
				${m.receipt_document_type ? `<span>${e(m.receipt_document_type)}: <strong>${e(m.receipt_stock_entry || m.receipt_purchase_receipt || __("Not created"))}</strong></span>` : ""}</div>
			<div class="cfg-logistics-actions">${manifest_actions(m)}</div>
		</div>`);
		$active.find(".remove-line").on("click", function () {
			remove_line($(this).data("line"), $(this).data("unit"));
		});
		$active.find(".confirm-plan-untagged").on("click", function () {
			confirm_dispatch_plan_untagged($(this).data("line"));
		});
		$active.find(".open-dispatch-recovery").on("click",()=>open_dispatch_review("recovery",m.name));
		$active.find(".prepare-manifest").on("click", prepare_manifest);
		$active.find(".use-untagged-stock").on("click", use_untagged_stock);
		$active.find(".confirm-dispatch").on("click", confirm_dispatch);
		$active.find(".confirm-receipt").on("click", confirm_receipt);
		$active.find(".cancel-manifest").on("click", cancel_manifest);
		$active.find(".open-dn").on("click", () => frappe.set_route("Form", "Delivery Note", m.dispatch_delivery_note));
		$active.find(".open-pr").on("click", () => frappe.set_route("Form", "Purchase Receipt", m.receipt_purchase_receipt));
		$active.find(".open-dispatch-se").on("click", () => frappe.set_route("Form", "Stock Entry", m.dispatch_stock_entry));
		$active.find(".open-receipt-se").on("click", () => frappe.set_route("Form", "Stock Entry", m.receipt_stock_entry));
		$active.find(".arm-dispatch").on("click", () => set_scan_mode("dispatch"));
		$active.find(".arm-receipt").on("click", () => set_scan_mode("receipt"));
		$active.find(".stop-scanning").on("click", () => set_scan_mode("lookup"));
		$active.find(".clear-manifest").on("click", clear_manifest_view);
		update_scanner_state();
	}

	function manifest_actions(m) {
		if (m.dispatch_recovery) return `<button class="btn btn-primary open-dispatch-recovery">${__("Open Return / Transfer Checklist")}</button>`;
		const buttons = [];
		const receipt_state = ["Dispatched", "Awaiting Receipt", "Receipt Document Pending"].includes(m.state) || m.receipt_retry_available;
		const has_unconfirmed_plan_tags = (m.lines || []).some((row) =>
			row.line_kind === "Tagged Stock" && !row.loading_confirmed);
		const all_received = Boolean(m.lines.length && m.lines.every((row) =>
			row.line_kind === "ERP Stock without Physical Tag" || row.receipt_scanned));
		if (m.can_dispatch && m.state === "Draft" && m.can_scan_dispatch_tags !== false &&
			(!m.dispatch_plan_loading || has_unconfirmed_plan_tags || state.scan_mode === "dispatch")) {
			buttons.push(state.scan_mode === "dispatch" ?
				`<button class="btn btn-warning stop-scanning">${m.dispatch_plan_loading ? __("Stop Tag Loading Scan") : __("Stop Dispatch Scanning")}</button>` :
				`<button class="btn btn-primary arm-dispatch">${m.dispatch_plan_loading ? __("Start Tag Loading Scan") : __("Start Dispatch Scanning")}</button>`);
		}
		if (m.can_dispatch && m.can_use_untagged_stock && !m.dispatch_plan_loading) {
			buttons.push(`<button class="btn btn-default use-untagged-stock">${__("Use ERP Stock Without Tags")}</button>`);
		}
		if (receipt_state && m.can_receive) {
			buttons.push(state.scan_mode === "receipt" ?
				`<button class="btn btn-warning stop-scanning">${__("Stop Receipt Scanning")}</button>` :
				`<button class="btn btn-primary arm-receipt">${__("Start Receipt Scanning")}</button>`);
		}
		if (m.can_dispatch && m.state === "Draft" && m.lines.length) {
			buttons.push(state.scan_mode === "lookup" ?
				`<button class="btn btn-primary prepare-manifest">${m.dispatch_plan_loading ? __("Confirm Loading / Prepare Dispatch") : __("Prepare and Reserve")}</button>` :
				`<button class="btn btn-default" disabled>${__("Stop scanning before preparation")}</button>`);
		}
		if (m.can_dispatch && (m.state === "Prepared" || m.dispatch_retry_available)) {
			buttons.push(`<button class="btn btn-success confirm-dispatch">${m.dispatch_retry_available ? __("Retry Dispatch") : __("Confirm Dispatch")}</button>`);
		}
		if (receipt_state && m.can_receive && all_received) {
			buttons.push(state.scan_mode === "lookup" ?
				`<button class="btn btn-success confirm-receipt">${m.receipt_retry_available ? __("Retry Receipt") : __("Confirm Receipt")}</button>` :
				`<button class="btn btn-default" disabled>${__("Stop scanning before receipt confirmation")}</button>`);
		}
		else if (receipt_state && m.can_receive) buttons.push(`<button class="btn btn-default" disabled>${__("Scan all tags to confirm receipt")}</button>`);
		else if (receipt_state) buttons.push(`<button class="btn btn-default" disabled>${__("Receipt responsibility required")}</button>`);
		if ((["Draft", "Prepared"].includes(m.state) && state.operator.can_override)
			|| m.can_cancel_failed_dispatch) {
			const cancel_label = m.can_cancel_failed_dispatch ? __("Cancel Failed Dispatch") : __("Cancel Manifest");
			buttons.push(state.scan_mode === "lookup" ?
				`<button class="btn btn-danger cancel-manifest">${cancel_label}</button>` :
				`<button class="btn btn-default" disabled>${__("Stop scanning before cancellation")}</button>`);
		}
		if (m.dispatch_delivery_note) buttons.push(`<button class="btn btn-default open-dn">${__("Open Delivery Note")}</button>`);
		if (m.receipt_purchase_receipt) buttons.push(`<button class="btn btn-default open-pr">${__("Open Purchase Receipt")}</button>`);
		if (m.dispatch_stock_entry) buttons.push(`<button class="btn btn-default open-dispatch-se">${__("Open Dispatch Stock Entry")}</button>`);
		if (m.receipt_stock_entry) buttons.push(`<button class="btn btn-default open-receipt-se">${__("Open Receipt Stock Entry")}</button>`);
		buttons.push(`<button class="btn btn-default clear-manifest">${TERMINAL_STATES.has(m.state) ? __("Done — Clear Screen") : __("Clear Viewed Manifest")}</button>`);
		return buttons.join("");
	}

	async function confirm_dispatch_plan_untagged(manifest_line) {
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.confirm_dispatch_untagged_loaded",
				args: { manifest_name: state.manifest.name, manifest_line,
					event_token: unique_token(), operator_session_token: state.token },
				freeze: true, freeze_message: __("Confirming physical pick..."),
			});
			state.manifest = response.message;
			render_active(); await refresh_list(); focus_scanner();
		} catch (error) {
			scanner_error(server_error_message(error, __("Physical pick could not be confirmed.")));
		}
	}

	function render_reconciliation() {
		if (!state.reconciliation) {
			$reconciliation.empty();
			return;
		}
		const r = state.reconciliation; const e = frappe.utils.escape_html;
		const variance = Number(r.variance_line_count || 0);
		const lines = (r.lines || []).map((row) => `<tr class="${Math.abs(Number(row.variance_qty || 0)) > 0.000001 ? "text-danger" : ""}">
			<td><strong>${e(row.item_code)}</strong><small>${e(row.batch_no || __("No Batch"))}</small></td>
			<td>${format_number(row.opening_qty)}</td><td>${format_number(row.movement_qty)}</td>
			<td>${format_number(row.expected_closing_qty)}</td><td>${format_number(row.tagged_count_qty)}</td>
			<td>${format_number(row.loose_count_qty)}</td><td><strong>${format_number(row.counted_qty)}</strong></td>
			<td><strong>${format_number(row.variance_qty)}</strong></td></tr>`).join("");
		const scans = (r.scans || []).map((row) => `<div class="cfg-logistics-line">
			<div><strong>${e(row.visible_code)}</strong><small>${e(row.item_code)} · ${e(row.batch_no || __("No Batch"))}
			${row.container_visible_code ? ` · ${__("Container")}: ${e(row.container_visible_code)}` : ""}${row.route_source_kind ? ` · ${e(row.route_source_kind)}` : ""}</small></div>
			<div><strong>${format_number(row.qty)} ${e(row.stock_uom)}</strong></div>
			${r.can_count ? `<button class="btn btn-xs btn-danger remove-reconciliation-scan" data-unit="${e(row.handling_unit)}">${__("Remove")}</button>` : ""}
		</div>`).join("");
		const counting = state.scan_mode === "reconciliation";
		const actions = [];
		if (r.can_count) actions.push(counting ?
			`<button class="btn btn-warning stop-reconciliation-scan">${__("Stop Count Scanning")}</button>` :
			`<button class="btn btn-primary arm-reconciliation-scan">${__("Start Tag Count Scanning")}</button>`);
		if (r.can_count && !counting) {
			actions.push(`<button class="btn btn-default loose-counts">${__("Enter Loose / Untagged Count")}</button>`);
			actions.push(`<button class="btn btn-primary evaluate-reconciliation">${__("Evaluate against ERPNext")}</button>`);
		}
		if (r.can_close && !counting) actions.push(`<button class="btn btn-success close-reconciliation">${__("Close Balanced Route")}</button>`);
		if (r.can_override && r.can_count && !counting) actions.push(`<button class="btn btn-danger cancel-reconciliation">${__("Cancel Count")}</button>`);
		actions.push(`<button class="btn btn-default clear-reconciliation">${__("Clear Viewed Count")}</button>`);
		$reconciliation.html(`<div class="frappe-card cfg-reconciliation-card">
			<div class="cfg-logistics-manifest-head"><div><small>${__("End-of-route stock reconciliation")}</small>
			<h2>${e(r.name)}</h2><strong>${e(r.vehicle_reference)} · ${e(r.vehicle_warehouse)}</strong></div>
			<span class="indicator-pill ${reconciliation_colour(r.state)}">${e(r.state)}</span></div>
			<div class="cfg-reconciliation-totals"><div><small>${__("ERP Item / Batch lines")}</small><strong>${format_number(r.expected_line_count)}</strong></div>
			<div><small>${__("Physically counted lines")}</small><strong>${format_number(r.counted_line_count)}</strong></div>
			<div><small>${__("Variance lines")}</small><strong class="${variance ? "text-danger" : "text-success"}">${format_number(variance)}</strong></div></div>
			${counting ? `<div class="alert alert-warning"><strong>${__("ROUTE COUNT SCANNING ARMED")}</strong> · ${__("Every Stock Tag scan is added to this physical count.")}</div>` : ""}
			<div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Item / Batch")}</th><th>${__("Opening")}</th><th>${__("ERP movement")}</th><th>${__("Expected")}</th><th>${__("Tags")}</th><th>${__("Loose")}</th><th>${__("Counted")}</th><th>${__("Variance")}</th></tr></thead>
			<tbody>${lines || `<tr><td colspan="8" class="text-muted">${__("No ERP balance or physical count lines yet")}</td></tr>`}</tbody></table></div>
			<h5>${__("Exact scanned tags")}</h5><div class="cfg-logistics-lines">${scans || `<div class="text-muted p-3">${__("No Stock Tags counted yet")}</div>`}</div>
			${r.variance_exception ? `<div class="alert alert-danger"><strong>${__("Variance Exception")}: ${e(r.variance_exception)}</strong><br>${__("Do not alter Kanban history. Recount or post an authorized ERP stock correction, then evaluate again.")}</div>` : ""}
			<div class="cfg-logistics-actions">${actions.join("")}</div>
		</div>`);
		$reconciliation.find(".arm-reconciliation-scan").on("click", () => {
			state.scan_mode = "reconciliation"; render_reconciliation(); update_scanner_state(); focus_scanner();
		});
		$reconciliation.find(".stop-reconciliation-scan").on("click", () => {
			state.scan_mode = "lookup"; render_reconciliation(); update_scanner_state(); focus_scanner();
		});
		$reconciliation.find(".remove-reconciliation-scan").on("click", function () {
			remove_reconciliation_scan($(this).data("unit"));
		});
		$reconciliation.find(".loose-counts").on("click", loose_count_dialog);
		$reconciliation.find(".evaluate-reconciliation").on("click", evaluate_reconciliation);
		$reconciliation.find(".close-reconciliation").on("click", close_reconciliation_dialog);
		$reconciliation.find(".cancel-reconciliation").on("click", cancel_reconciliation);
		$reconciliation.find(".clear-reconciliation").on("click", clear_reconciliation_view);
	}

	async function count_input_dialog(title, fields, label, submit) {
        const token=state.token, owner=()=>`${state.operator?.employee||''}:${localStorage.getItem(session_key)||''}:${frappe.get_route()?.[0]||''}`, opened=owner();
        await frappe.require('/assets/cfg_kanban/js/delivery_action_scanner.js');
        if(owner()!==opened||frappe.get_route()?.[0]!=='kanban-logistics')return;
        const dialog=new frappe.ui.Dialog({title,size:'extra-large',fields:[...window.cfg_delivery_action_scanner.fields(),...fields]});
        let result;
        active_route_count_action=window.cfg_delivery_action_scanner.bind({frappe,dialog,
            fields:fields.map(row=>({...row,name:row.fieldname})),owner,nonce:unique_token,label,
            errorMessage:(error,fallback)=>error?.message||fallback,
            submit:async(values,event)=>{result=await submit(values,event,token);},
            success:async()=>{if(owner()!==opened||frappe.get_route()?.[0]!=='kanban-logistics')return;
                state.reconciliation=result;state.scan_mode='lookup';localStorage.setItem(last_reconciliation_key,result.name);
                render_reconciliation();await refresh_list();focus_scanner();},
            onClose:()=>{active_route_count_action=null;focus_scanner();}});
    }

    async function reconciliation_dialog() {
        if (!state.can_reconcile) return frappe.msgprint(__('This operator is not assigned to Logistics Reconciliation.'));
        if (!state.vehicle_warehouses.length) return frappe.msgprint(__('No active Vehicle Warehouse is configured.'));
        const warehouse=frappe.route_options?.cfg_count_default_warehouse;
        if(frappe.route_options)delete frappe.route_options.cfg_count_default_warehouse;
        return count_input_dialog(__('Start or Continue Route Stock Count'),[
            {fieldname:'warehouse',label:__('Company-specific Vehicle Warehouse'),fieldtype:'Select',reqd:1,
             options:'\n'+state.vehicle_warehouses.map(row=>row.name).join('\n'),
             default:state.vehicle_warehouses.some(row=>row.name===warehouse)?warehouse:'',
             description:__('Confirm the exact Company lorry Warehouse.')}],__('Start / Continue Count'),
            async(values,event,token)=>{const row=state.vehicle_warehouses.find(row=>row.name===values.warehouse);
                if(!row)throw new Error(__('Choose a displayed Vehicle Warehouse.'));
                return (await frappe.call({method:'cfg_kanban.services.trip_handover.start_handover_count',
                    args:{company:row.company,vehicle_warehouse:row.name,event_token:event,operator_session_token:token},freeze:true})).message;});
    }

	async function open_reconciliation(name, options) {
		try {
			const response = await frappe.call({ method: "cfg_kanban.services.route_reconciliation.get_route_reconciliation", args: {
				reconciliation_name: name, operator_session_token: state.token,
			} });
			state.reconciliation = response.message;
			localStorage.setItem(last_reconciliation_key, name);
			render_reconciliation(); focus_scanner(); return true;
		} catch (error) {
			localStorage.removeItem(last_reconciliation_key); state.reconciliation = null; render_reconciliation();
			if (!options?.quiet) scanner_error(__("Route Reconciliation could not be opened for this operator."));
			return false;
		}
	}

	async function reconciliation_scan(raw) {
		if (!state.reconciliation) return scanner_error(__("Open a Route Stock Count first."));
		try {
			const response = await frappe.call({ method: "cfg_kanban.services.route_reconciliation.scan_reconciliation_tag", args: {
				reconciliation_name: state.reconciliation.name, scan_value: raw,
				event_token: unique_token(), operator_session_token: state.token,
			}, freeze: true, freeze_message: __("Counting Stock Tag...") });
			state.reconciliation = response.message; render_reconciliation();
			$scanner.find(".scanner-message").html(`<small class="text-success">${__("Counted: {0}", [frappe.utils.escape_html(raw)])}</small>`);
		} catch (error) { scanner_error(__("Tag was not accepted into the route count.")); }
		focus_scanner();
	}

	async function remove_reconciliation_scan(handling_unit) {
		const response = await frappe.call({ method: "cfg_kanban.services.route_reconciliation.remove_reconciliation_scan", args: {
			reconciliation_name: state.reconciliation.name, handling_unit,
			operator_session_token: state.token,
		} });
		state.reconciliation = response.message; render_reconciliation(); focus_scanner();
	}

	async function loose_count_dialog() {
        if(!state.reconciliation)return scanner_error(__('Open a Route Stock Count first.'));
        const name=state.reconciliation.name;
        const rows=(state.reconciliation.lines||[]).filter(row=>Number(row.loose_count_qty||0)!==0)
            .map(row=>({item_code:row.item_code,batch_no:row.batch_no,qty:row.loose_count_qty}));
        return count_input_dialog(__('Loose / Untagged Physical Count'),[
            // Frappe v15 leaves ten grid columns for fields; keep Physical Qty visible.
            {fieldname:'counts',label:__('Loose Stock'),fieldtype:'Table',data:rows,in_place_edit:true,
             description:__('Select Add Row, choose Item and Batch if applicable, then enter Physical Qty in the Item stock UOM. Count only quantities not represented by scanned Stock Tags.'),fields:[
                {fieldname:'item_code',label:__('Item'),fieldtype:'Link',options:'Item',reqd:1,in_list_view:1,columns:4},
                {fieldname:'batch_no',label:__('Batch'),fieldtype:'Link',options:'Batch',in_list_view:1,columns:3},
                {fieldname:'qty',label:__('Physical Qty'),fieldtype:'Float',reqd:1,in_list_view:1,columns:3}]}],__('Save Loose Count'),
            async(values,event,token)=>(await frappe.call({method:'cfg_kanban.services.route_reconciliation.save_loose_counts',
                args:{reconciliation_name:name,counts:JSON.stringify(values.counts||[]),operator_session_token:token},freeze:true})).message);
    }

	async function evaluate_reconciliation() {
		const response = await frappe.call({ method: "cfg_kanban.services.route_reconciliation.evaluate_route_reconciliation", args: {
			reconciliation_name: state.reconciliation.name, operator_session_token: state.token,
		}, freeze: true, freeze_message: __("Comparing physical count with ERPNext...") });
		state.reconciliation = response.message; state.scan_mode = "lookup";
		render_reconciliation(); await refresh_list(); focus_scanner();
	}

	async function close_reconciliation_dialog() {
        if(!state.reconciliation)return scanner_error(__('Open a Route Stock Count first.'));
        const name=state.reconciliation.name,had_variance=Boolean(state.reconciliation.variance_exception);
        return count_input_dialog(__('Close Balanced Route Reconciliation'),[
            {fieldname:'resolution_notes',label:had_variance?__('Recount / Resolution Notes'):__('Closing Notes'),fieldtype:'Small Text',reqd:had_variance?1:0},
            {fieldname:'correction_reference_doctype',label:__('ERP Correction Document Type'),fieldtype:'Select',options:'\nStock Reconciliation\nStock Entry\nDelivery Note\nPurchase Receipt'},
            {fieldname:'correction_reference',label:__('ERP Correction Document'),fieldtype:'Dynamic Link',options:'correction_reference_doctype'}],__('Close Reconciliation'),
            async(values,event,token)=>(await frappe.call({method:'cfg_kanban.services.route_reconciliation.close_route_reconciliation',
                args:{reconciliation_name:name,resolution_notes:values.resolution_notes,correction_reference_doctype:values.correction_reference_doctype,
                    correction_reference:values.correction_reference,operator_session_token:token},freeze:true})).message);
    }

	function cancel_reconciliation() {
		frappe.prompt([{ fieldname: "reason", label: __("Cancellation Reason"), fieldtype: "Small Text", reqd: 1 }], async (values) => {
			const response = await frappe.call({ method: "cfg_kanban.services.route_reconciliation.cancel_route_reconciliation", args: {
				reconciliation_name: state.reconciliation.name, reason: values.reason,
				operator_session_token: state.token,
			}, freeze: true });
			state.reconciliation = response.message; state.scan_mode = "lookup";
			render_reconciliation(); await refresh_list(); focus_scanner();
		}, __("Cancel Route Stock Count"), __("Cancel Count"));
	}

	function clear_reconciliation_view() {
		state.scan_mode = "lookup"; state.reconciliation = null;
		localStorage.removeItem(last_reconciliation_key); render_reconciliation(); update_scanner_state(); focus_scanner();
	}

	function render_list() {
		const e = frappe.utils.escape_html;
		const open_rows = state.manifests.map((m) =>
			`<button class="frappe-card cfg-logistics-list-row" data-name="${e(m.name)}"><div><strong>${e(m.name)}</strong><small>${e(m.manifest_type || __("Movement Manifest"))} · ${e(m.logistics_route)}</small></div>
			<div><span class="indicator-pill ${state_colour(m.state)}">${e(m.state)}</span><small>${format_number(m.total_quantity)} ${__("total quantity")}</small></div></button>`).join("") ||
			`<div class="text-muted p-4">${__("No open Manifests available for this operator")}</div>`;
		const recent_rows = state.recent_manifests.map((m) =>
			`<button class="frappe-card cfg-logistics-list-row recent-manifest-row" data-name="${e(m.name)}"><div><strong>${e(m.name)}</strong><small>${e(m.manifest_type || __("Movement Manifest"))} · ${e(m.logistics_route)} · ${e(display_datetime(m.modified))}</small></div>
			<div><span class="indicator-pill ${state_colour(m.state)}">${e(m.state)}</span><small>${format_number(m.total_quantity)} ${__("total quantity")}</small></div></button>`).join("") ||
			`<div class="text-muted p-3">${__("No recently completed Manifests")}</div>`;
		const transfer_rows = internal_transfer_rows(state.internal_transfers.filter((row) => row.docstatus === 0)) ||
			`<div class="text-muted p-4">${__("No Draft manual Material Transfers are available, or this operator lacks Internal Warehouse Transfer responsibility.")}</div>`;
		const recent_transfer_rows = internal_transfer_rows(state.internal_transfers.filter((row) => row.docstatus === 1)) ||
			`<div class="text-muted p-3">${__("No recently submitted manual Material Transfers")}</div>`;
		const delivery_rows = state.delivery_sessions.map((row) =>
			`<button class="frappe-card cfg-logistics-list-row delivery-session-row" data-name="${e(row.name)}"><div><strong>${e(row.name)}</strong><small>${e(row.site_name)} · ${e(row.customer)}</small></div>
			<div><span class="indicator-pill orange">${e(row.state)}</span><small>${e(row.vehicle_reference)} · ${e(row.source_warehouse)}</small></div></button>`
		).join("") || `<div class="text-muted p-3">${__("No active Customer Delivery Sessions for this operator")}</div>`;
		const return_rows = state.return_cases.map((row) =>
			`<button class="frappe-card cfg-logistics-list-row return-case-row" data-name="${e(row.name)}"><div><strong>${e(row.name)}</strong><small>${e(row.site_name || row.customer)} · ${e(row.return_flow)}</small></div>
			<div><span class="indicator-pill orange">${e(row.state)}</span><small>${__("Claim quantity recorded")}</small></div></button>`
		).join("") || `<div class="text-muted p-3">${__("No open Customer Return Cases for this operator")}</div>`;
		const reconciliation_rows = state.open_reconciliations.map((row) =>
			`<button class="frappe-card cfg-logistics-list-row reconciliation-row" data-name="${e(row.name)}"><div><strong>${e(row.name)}</strong><small>${e(row.vehicle_reference)} · ${e(row.vehicle_warehouse)}</small></div>
			<div><span class="indicator-pill ${reconciliation_colour(row.state)}">${e(row.state)}</span><small>${__("Variance lines")}: ${format_number(row.variance_line_count)}</small></div></button>`
		).join("") || `<div class="text-muted p-3">${state.can_reconcile ? __("No open Route Stock Counts") : __("Logistics Reconciliation responsibility is not assigned")}</div>`;
		const recent_reconciliation_rows = state.recent_reconciliations.map((row) =>
			`<button class="frappe-card cfg-logistics-list-row reconciliation-row" data-name="${e(row.name)}"><div><strong>${e(row.name)}</strong><small>${e(row.vehicle_reference)} · ${e(display_datetime(row.modified))}</small></div>
			<div><span class="indicator-pill ${reconciliation_colour(row.state)}">${e(row.state)}</span><small>${__("Variance lines")}: ${format_number(row.variance_line_count)}</small></div></button>`
		).join("") || `<div class="text-muted p-3">${__("No recently closed Route Stock Counts")}</div>`;
		$list.html(`<section class="cfg-reconciliation-list mb-4"><h3>${__("End-of-route Reconciliation")}</h3>
			<p class="text-muted">${__("Physically count one Company-specific lorry Warehouse, compare it with ERPNext, and resolve every variance before route closure.")}</p>
			${reconciliation_rows}<details class="cfg-logistics-recent mt-3"><summary><strong>${__("Recently Closed Counts")}</strong></summary><div class="mt-3">${recent_reconciliation_rows}</div></details></section>
			<section class="cfg-customer-delivery-list mb-4"><h3>${__("Customer Delivery Sessions")}</h3>
			<p class="text-muted">${__("Scan a Customer Site code in normal lookup mode to start a controlled delivery context.")}</p>${delivery_rows}</section>
			<section class="cfg-customer-return-list mb-4"><h3>${__("Customer Return Intake")}</h3>
			<p class="text-muted">${__("Use Direct Customer Return to select a Customer without a Site QR. Returned goods under inspection are physical custody only and are not ERPNext available stock.")}</p>${return_rows}</section>
			<section class="cfg-internal-transfer-list mb-4"><h3>${__("Manual Material Transfer Fallback")}</h3>
			<p class="text-muted">${__("For same-Company movements prepared manually in ERPNext: scan physical tags against a Draft Material Transfer here. Kanban-controlled transfers appear under Open Movement Manifests or Recently Completed below. ERP posting and manual tag tracing are separate statuses.")}</p>${transfer_rows}
			<details class="cfg-logistics-recent mt-3"><summary><strong>${__("Recently Submitted Manual Transfers")}</strong> <span class="text-muted">${__("Latest 10")}</span></summary><div class="mt-3">${recent_transfer_rows}</div></details></section>
			<section class="cfg-logistics-open-list"><h3>${__("Open Movement Manifests")}</h3>${open_rows}</section>
			<details class="cfg-logistics-recent mt-4"><summary><strong>${__("Recently Completed")}</strong> <span class="text-muted">${__("Latest 10")}</span></summary><div class="mt-3">${recent_rows}</div></details>`);
		$list.find(".cfg-logistics-list-row").on("click", function () {
			open_manifest($(this).data("name"), { scroll_to_active: true });
		});
		$list.find(".internal-transfer-row").off("click").on("click", function () {
			internal_transfer_dialog($(this).data("name"));
		});
		$list.find(".delivery-session-row").off("click").on("click", function () {
			open_delivery_session($(this).data("name"));
		});
		$list.find(".return-case-row").off("click").on("click", function () {
			open_return_case($(this).data("name"));
		});
		$list.find(".reconciliation-row").off("click").on("click", function () {
			open_reconciliation($(this).data("name"));
		});
	}

	function internal_transfer_rows(rows) {
		const e = frappe.utils.escape_html;
		return rows.map((row) => {
			const from = (row.source_warehouses || []).join(", ") || "-";
			const to = (row.destination_warehouses || []).join(", ") || "-";
			const trace_colour = row.trace_status === "Confirmed" ? "green" :
				row.trace_status === "Draft" ? "orange" : "grey";
			const trace_label = row.trace ? __("Tag Trace: {0}", [row.trace_status]) : __("No manual tag trace");
			return `<button class="frappe-card cfg-logistics-list-row internal-transfer-row" data-name="${e(row.name)}">
				<div><strong>${e(row.name)}</strong><small>${e(row.company)} · ${e(from)} → ${e(to)}</small></div>
				<div><span class="indicator-pill ${row.docstatus === 1 ? "green" : "orange"}">${e(row.erp_status)}</span>
				<span class="indicator-pill ${trace_colour}">${e(trace_label)}</span>
				<small>${e(row.item_count)} ${__("rows")} · ${format_number(row.total_quantity)} ${__("total quantity")}</small></div>
			</button>`;
		}).join("");
	}

	async function internal_transfer_dialog(stock_entry) {
		let plan = await load_internal_transfer_plan(stock_entry);
		let dialog;
		const reload = async () => {
			plan = await load_internal_transfer_plan(stock_entry);
			await refresh_internal_transfer_dialog(dialog, plan, reload);
		};
		dialog = new frappe.ui.Dialog({
			title: __("Tagged Warehouse Transfer: {0}", [stock_entry]), size: "extra-large",
			fields: [
				{ fieldname: "summary", fieldtype: "HTML" },
				{ fieldname: "input_section", label: __("Scan Physical Stock Tags"), fieldtype: "Section Break" },
				{ fieldname: "input_row", label: __("ERP Transfer Row"), fieldtype: "Select" },
				{ fieldname: "input_scan", label: __("Handling Unit Tag"), fieldtype: "Data",
					description: __("Scan the active tag in the ERP source Warehouse. The entire physical Handling Unit moves together.") },
				{ fieldname: "camera_scan", label: __("Scan Tag with Camera"), fieldtype: "Button",
					click: () => camera_value((value) => {
						dialog.set_value("input_scan", value);
						dialog.get_field("allocate_input").$input.trigger("click");
					}) },
				{ fieldname: "input_qty", label: __("Stock Quantity (0 = complete tag)"), fieldtype: "Float", default: 0,
					description: __("A general Warehouse transfer cannot split one physical tag across two locations.") },
				{ fieldname: "allocate_input", label: __("Add Tag to Transfer"), fieldtype: "Button",
					click: async () => {
						await frappe.call({ method: "cfg_kanban.services.production_trace.allocate_input_tag", args: {
							stock_entry, item_row: transfer_row_name(dialog.get_value("input_row")),
							scan_value: dialog.get_value("input_scan"), qty: dialog.get_value("input_qty") || 0,
							operator_session_token: state.token,
						}, freeze: true, freeze_message: __("Reserving tag for Warehouse transfer...") });
						frappe.show_alert({ message: __("Tag reserved for this Material Transfer"), indicator: "green" });
						await dialog.set_value("input_scan", "");
						await reload();
					} },
				{ fieldname: "line_section", label: __("Transfer Trace Lines"), fieldtype: "Section Break" },
				{ fieldname: "lines", fieldtype: "HTML" },
			],
		});
		dialog.onhide = async () => { await refresh_list(); focus_scanner(); };
		dialog.show();
		await refresh_internal_transfer_dialog(dialog, plan, reload);
	}

	async function load_internal_transfer_plan(stock_entry) {
		const response = await frappe.call({
			method: "cfg_kanban.services.production_trace.get_stock_entry_trace_plan",
			args: { stock_entry, operator_session_token: state.token },
		});
		return response.message;
	}

	async function refresh_internal_transfer_dialog(dialog, plan, reload) {
		const rows = (plan.rows || []).filter((row) => row.direction === "Input" &&
			row.tagging_available && row.remaining_qty > 0.000001);
		const options = rows.map(transfer_row_option);
		dialog.set_df_property("input_row", "options", options.join("\n"));
		dialog.fields_dict.summary.$wrapper.html(internal_transfer_summary(plan));
		dialog.fields_dict.lines.$wrapper.html(internal_transfer_lines(plan));
		const editable = plan.can_edit && options.length;
		["input_section", "input_row", "input_scan", "camera_scan", "input_qty", "allocate_input"]
			.forEach((name) => dialog.get_field(name).wrapper.toggle(Boolean(editable)));
		if (editable) {
			const selected = options.includes(dialog.get_value("input_row")) ?
				dialog.get_value("input_row") : options[0];
			await dialog.set_value("input_row", selected);
			const field = dialog.get_field("input_scan");
			field.$input.off("keydown.cfg_internal_transfer").on("keydown.cfg_internal_transfer", (event) => {
				if (event.key !== "Enter" && event.key !== "Tab") return;
				event.preventDefault();
				dialog.get_field("allocate_input").$input.trigger("click");
			});
			window.setTimeout(() => field.set_focus(), 80);
		}
		dialog.fields_dict.lines.$wrapper.find("[data-cancel-transfer-line]").off("click").on("click", async (event) => {
			await frappe.call({ method: "cfg_kanban.services.production_trace.cancel_trace_line", args: {
				stock_entry: plan.stock_entry, trace_line: event.currentTarget.dataset.cancelTransferLine,
				operator_session_token: state.token,
			}, freeze: true, freeze_message: __("Releasing transfer reservation...") });
			await reload();
		});
	}

	function transfer_row_option(row) {
		return `${row.row_name} :: ${row.item_code} :: ${row.remaining_qty} ${row.stock_uom} :: ${row.warehouse}`;
	}

	function transfer_row_name(value) {
		return String(value || "").split(" :: ")[0];
	}

	function internal_transfer_summary(plan) {
		const e = frappe.utils.escape_html;
		const trace_label = plan.trace ? plan.trace_status : __("No manual tag trace");
		const erp_status = {0: __("Draft"), 1: __("Submitted"), 2: __("Cancelled")}[plan.docstatus] || __("Unknown");
		const rows = (plan.rows || []).map((row) => `<tr><td>${e(row.item_code)}</td>
			<td>${e(row.batch_no || "-")}</td><td>${e(row.warehouse || "-")}</td><td>${e(row.tag_policy)}</td>
			<td>${e(row.traced_qty)} / ${e(row.stock_qty)} ${e(row.stock_uom)}</td></tr>`).join("");
		return `<div class="alert alert-info"><strong>${e(plan.stock_entry)}</strong> · ${e(plan.company)} · ${e(plan.purpose)}
			<a class="btn btn-default btn-xs ml-2" href="/app/stock-entry/${encodeURIComponent(plan.stock_entry)}">${__("Open ERP Stock Entry")}</a><br>
			${__("ERP Status")}: ${e(erp_status)}<br>
			${__("Material Trace")}: ${e(plan.trace || __("Not created"))} · ${e(trace_label)}</div>
			<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>
			<th>${__("Item")}</th><th>${__("Batch")}</th><th>${__("Source Warehouse")}</th><th>${__("Tag Policy")}</th>
			<th>${__("Traced / ERP Qty")}</th></tr></thead><tbody>${rows}</tbody></table></div>
			<p class="text-muted">${plan.docstatus === 1 ?
				__("ERP stock movement is already submitted; this view is read-only. Tag tracing is shown separately.") : plan.docstatus !== 0 ?
				__("This Stock Entry is not Draft; this view is read-only.") :
				__("No Physical Tag rows need no scan. Submit the ERPNext Stock Entry to confirm the same-company Warehouse movement.")}</p>`;
	}

	function internal_transfer_lines(plan) {
		if (!(plan.lines || []).length) return `<p class="text-muted">${__("No tagged Handling Units reserved yet.")}</p>`;
		const e = frappe.utils.escape_html;
		const rows = plan.lines.map((line) => `<tr><td>${e(line.item_code)}</td><td>${e(line.handling_unit || "-")}</td>
			<td>${e(line.qty)} ${e(line.stock_uom)}</td><td>${e(line.status)}</td><td>${line.can_cancel ?
				`<button class="btn btn-xs btn-danger" data-cancel-transfer-line="${e(line.name)}">${__("Remove")}</button>` : ""}</td></tr>`).join("");
		return `<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>
			<th>${__("Item")}</th><th>${__("Tag")}</th><th>${__("Quantity")}</th><th>${__("Status")}</th><th></th>
			</tr></thead><tbody>${rows}</tbody></table></div>`;
	}

	function camera_value(callback) {
		if (!(frappe.ui && frappe.ui.Scanner)) return frappe.msgprint(__("Camera scanning is unavailable. Use the scanner field."));
		new frappe.ui.Scanner({ dialog: true, multiple: false, on_scan(data) {
			callback(String(data.decodedText || "").trim());
		} });
	}

	function render_lookup() {
		const point = state.lookup?.home_point_contents;
		if (point && !state.lookup.warehouse_operations && !state.lookup.dispatch_operations && !state.lookup.supplier_receiving) $lookup.empty();
		else render_logistics_lookup();
		if (!point) return;
		const pages = Math.max(1, Math.ceil(point.rows.length / 20));
		state.home_point_page = Math.min(state.home_point_page, pages - 1);
		const $point = $(home_point_contents_html(point, state.home_point_page)).prependTo($lookup);
		$point.find("[data-home-command]").on("click", event => home_point_command(event.currentTarget.dataset.homeCommand));
	}

	function home_point_contents_html(point, page_number) {
		const e = value => frappe.utils.escape_html(String(value ?? ""));
		const date = value => value ? (frappe.datetime?.str_to_user?.(String(value)) || String(value)) : "—";
		const colors = {"Available":"green", "On Loan":"orange", "Awaiting Return Confirmation":"orange", "Unavailable":"red"};
		const pages = Math.max(1, Math.ceil(point.rows.length / 20));
		const rows = point.rows.slice(page_number * 20, page_number * 20 + 20).map(row => `<tr>
			<td><strong>${e(row.item_reference)}</strong><br>${e(row.display_name)}<small class="text-muted d-block">${e(row.card_type)}</small></td>
			<td><span class="indicator-pill ${colors[row.availability] || "blue"}">${e(row.availability)}</span>${row.overdue ? `<br><strong class="text-danger">${__("Overdue")}</strong>` : ""}</td>
			<td>${e(row.holder_name || (row.availability === "Available" ? "—" : __("Not shown")))}</td>
			<td>${e(date(row.due_on))}</td><td>${e(row.home_point)}</td></tr>`).join("");
		return `<section class="frappe-card cfg-custody-home-point p-3">
			<h3>${__("Home Point Contents")} · ${e(point.location_reference || point.card_number)}</h3>
			<p>${e(point.company)} · ${e(point.card_number)} · ${point.rows.length} ${__("authorized items")}</p>
			<p class="text-muted">${__("Recorded home allocation and custody status. Check physical presence separately. Scanning this point does not receive or return items.")}</p>
			<p>${Object.entries(point.totals).map(([status, count]) => `${e(status)}: <strong>${e(count)}</strong>`).join(" · ")}</p>
			<div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Item")}</th><th>${__("Recorded Status")}</th><th>${__("Holder")}</th><th>${__("Due By")}</th><th>${__("Home Return Point")}</th></tr></thead>
			<tbody>${rows || `<tr><td colspan="5">${__("No authorized items are linked to this home point.")}</td></tr>`}</tbody></table></div>
			<p class="text-muted">${__("Checked")}: ${e(date(point.checked_on))} · ${e(point.timezone)} · ${__("Page")} ${page_number + 1}/${pages}</p>
			<button class="btn btn-default" data-home-command="PREVIOUS" ${page_number ? "" : "disabled"}>${__("Previous")}</button>
			<button class="btn btn-default" data-home-command="NEXT" ${page_number + 1 < pages ? "" : "disabled"}>${__("Next")}</button>
			<button class="btn btn-primary" data-home-command="REFRESH">${__("Refresh Contents")}</button>
			<button class="btn btn-default" data-home-command="CLEAR">${__("Clear View")}</button></section>`;
	}

	function home_point_scan_command(raw) {
		const value = String(raw || "").trim().replace(/^\][A-Za-z][0-9]/, "").toUpperCase();
		return /^CFG:CMD:CUSTODY_HOME_(REFRESH|NEXT|PREVIOUS|CLEAR)$/.exec(value)?.[1] || null;
	}

	async function home_point_command(command) {
		if (!state.lookup?.home_point_contents || state.scan_mode !== "lookup") return scanner_error(__("Scan a home point in lookup mode first."));
		if (command === "CLEAR") { clear_manifest_view(); return; }
		if (command === "NEXT") state.home_point_page = Math.min(state.home_point_page + 1, Math.max(0, Math.ceil(state.lookup.home_point_contents.rows.length / 20) - 1));
		if (command === "PREVIOUS") state.home_point_page = Math.max(0, state.home_point_page - 1);
		if (command === "REFRESH") await refresh_home_point_contents(state.token);
		else render_lookup();
		focus_scanner();
	}

	async function refresh_home_point_contents(token, apply_guard = () => true) {
		const card = state.lookup?.home_point_contents?.location_card, epoch = state.lookup_epoch;
		if (!card) return true;
		const current = () => apply_guard() && is_current_panel() && state.token === token &&
			localStorage.getItem(session_key) === token && state.lookup_epoch === epoch && state.lookup?.home_point_contents?.location_card === card;
		const scroll_host = $(page.main).closest(".layout-main-section-wrapper").get(0), scroll = scroll_host?.scrollTop;
		try {
			const response = await frappe.call({method:"cfg_kanban.api.custody.home_point_contents", type:"POST",
				args:{location_card:card, operator_session_token:token}, error:()=>{}});
			if (!current()) return false;
			state.lookup = {...state.lookup, home_point_contents:response.message}; render_lookup();
			if (scroll_host) scroll_host.scrollTop = scroll;
			return true;
		} catch (error) {
			if (!current()) return false;
			state.lookup = null; render_lookup();
			scanner_error(server_error_message(error, __("Home Point Contents could not refresh. Rescan the point to verify current access and status.")));
			return false;
		}
	}

	function render_logistics_lookup() {
		if (!state.lookup) return $lookup.empty();
		const pending_output=state.lookup.pending_output_declaration;
		const pe=frappe.utils.escape_html;
		const pending_output_notice=pending_output ? `<div class="alert alert-warning mt-3"><strong>${__("Pending Finished Output")}: ${pe(pending_output.item_code)} · ${pe(pending_output.qty)} ${pe(pending_output.stock_uom)}</strong><br>${__("Work Order")}: ${pe(pending_output.work_order)} · ${pe(pending_output.workstation)} · ${pe(pending_output.status)}<br>${pe(pending_output.name)}<br><small>${__("Operator-declared physical output awaiting supervisor ERP receipt. This quantity is pending and does not increase the posted stock balance.")}</small></div>` : "";
		if (state.lookup.withdrawal_card) {
			render_withdrawal_card(state.lookup);
			return;
		}
		if (state.lookup.transfer_card) {
			render_transfer_card(state.lookup);
			return;
		}
		if (state.lookup.supplier_receiving) {
			render_supplier_receiving(state.lookup.supplier_receiving);
			return;
		}
		if (state.lookup.dispatch_operations) {
			render_dispatch_operations(state.lookup.dispatch_operations);
			return;
		}
		if (state.lookup.dispatch_plan) {
			render_dispatch_plan(state.lookup.dispatch_plan);
			return;
		}
		if (state.lookup.warehouse_operations) {
			render_warehouse_operations(state.lookup.warehouse_operations);
			return;
		}
		if (state.lookup.return_case) {
			render_return_case(state.lookup.return_case);
			return;
		}
		if (state.lookup.delivery_session) {
			render_delivery_session(state.lookup.delivery_session);
			return;
		}
		if (state.lookup.customer_site) {
			render_customer_site(state.lookup.customer_site);
			return;
		}
		if (!state.lookup.handling_unit) {
			const identity = state.lookup.identity || {}; const e = frappe.utils.escape_html;
			const is_range = identity.identity_type === "Tag Range Candidate";
			const range_detail = is_range ?
				`<p class="mb-2"><strong>${__("Range Registry")}:</strong> ${e(identity.range_registry || "-")}</p>` : "";
			const status_message = is_range ?
				__("This preprinted code is valid in an active serial range but has never been activated. Its exact Tag Family will be created only when a Handling Unit is saved for it; it cannot be dispatched or received before then.") :
				__("This code is registered but is not an active stock Handling Unit. It cannot be dispatched or received until it is activated and assigned stock details.");
			$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
				<div class="cfg-logistics-tag-head"><div><small>${__("Scanned Identity Status")}</small>
					<h3>${e(identity.visible_code || identity.name || "-")}</h3>
					<strong>${e(identity.identity_type || __("Registered identity"))}</strong></div>
                    <button class="btn btn-default lookup-reservations">${__("Reservations / Consume Pending")}</button><button class="btn btn-default close-lookup">${__("Close")}</button></div>
				${pending_output_notice}${globalThis.cfg_finished_certificate_data?.stockActivityHTML?.(state.lookup.stock_activity,e,__) || ""}${globalThis.cfg_finished_certificate_data?.certificatesHTML?.(state.lookup.certificate_details, e, __) || ""}${range_detail}<div class="alert alert-warning mt-3 mb-0">${status_message}</div>
			</div>`);
			$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
            $lookup.find(".lookup-reservations").on("click", () => open_reservations());
			return;
		}
		const e = frappe.utils.escape_html; const unit = state.lookup.handling_unit;
		const movement = state.lookup.last_movement;
		const container_status = state.lookup.container_status || {};
		const scanned_expiry = unit.tag_kind === "Reusable Container" ? state.lookup.finished_output_data?.expiry_date :
			(state.lookup.finished_output_data?.expiry_date || unit.expiry_date);
		const membership = container_status.active_membership;
		const wip = state.lookup.operation_wip;
        const container_summary = wip ? {tag_count:0,item_codes:[`${wip.item_code || __("Unresolved Item")} · ${wip.source_operation} WIP`],batch_numbers:[],by_uom:[{current_qty:wip.operation_wip_qty,available_qty:wip.operation_wip_available_qty,reserved_qty:wip.operation_wip_reserved_qty,stock_uom:wip.stock_uom}]} : (container_status.content_summary || { tag_count: 0, by_uom: [] });
		const container_quantity = (container_summary.by_uom || []).map((row) =>
			`${format_number(row.current_qty)} ${e(row.stock_uom || "")}`
		).join(" + ") || __("Empty");
		const container_availability = (container_summary.by_uom || []).map((row) =>
			`${format_number(row.available_qty)} / ${format_number(row.reserved_qty)} ${e(row.stock_uom || "")}`
		).join(" + ") || "-";
		const container_items = (container_summary.item_codes || []).map((value) => e(value)).join(", ") || __("Empty Container");
		const container_batches = (container_summary.batch_numbers || []).map((value) => e(value)).join(", ") || __("No Batch");
		const serials = state.lookup.active_serial_numbers || [];
		const manifests = (state.lookup.manifests || []).map((manifest) =>
			`<button class="btn btn-default lookup-manifest" data-name="${e(manifest.name)}"><strong>${e(manifest.name)}</strong> · ${e(manifest.state)}</button>`
		).join("");
		const customer_deliveries = (state.lookup.customer_deliveries || []).map((row) =>
			`<span><button class="btn btn-default lookup-delivery" data-name="${e(row.delivery_session)}"><strong>${e(row.delivery_session)}</strong> · ${e(row.delivery_note)}</button>
			<button class="btn btn-warning lookup-return" data-name="${e(row.delivery_session)}">${__("Record Return")} · ${format_number(row.delivered_qty)}</button></span>`
		).join("");
		const container_action = container_status.mode === "container" && state.lookup.can_manage_container ?
			`<button class="btn btn-primary manage-container">${__("Manage Contents")}</button>` : "";
		const membership_notice = membership ? `<div class="alert alert-warning mt-3">
			<strong>${__("Physically inside reusable container")}: ${e(membership.container_visible_code)}</strong><br>
			<small>${__("Unload this Stock Tag from the container before moving, consuming, replacing, or voiding it independently.")}</small></div>` : "";
		const content_notice = wip ? `<div class="alert alert-info mt-3"><strong>${__("Operation WIP")}: ${e(wip.item_code || __("Unresolved Item"))} · ${e(wip.item_name || "")}</strong><br>${__("Work Order")}: ${e(wip.work_order)} (${e(wip.work_order_status || "-")}) · ${e(wip.source_operation)} → ${e(wip.destination_operation)}<br>${wip.original_work_order && wip.original_work_order !== wip.work_order ? `${__("Original Work Order")}: ${e(wip.original_work_order)} · ${__("Carry In")}: ${e(wip.carry_in || "-")}<br>` : ""}${__("Originally loaded")}: ${format_number(wip.loaded_qty)} · ${__("Used")}: ${format_number(wip.used_qty)} · ${__("Cleared")}: ${format_number(wip.cleared_qty)} ${e(wip.stock_uom)}<br><small>${__("Intermediate WIP, separate from ERP-posted stock. Supervisor Hopper Recovery remains available after Work Order closure.")}</small></div>` : container_status.mode === "container" ? `<div class="alert alert-info mt-3">
			<strong>${__("Current contents")}: ${container_summary.tag_count || 0} ${__("complete Stock Tags")} · ${container_quantity}</strong><br>
			<small>${__("Container membership is physical grouping only. ERP stock remains recorded against each Stock Tag.")}</small>
			${state.lookup.can_manage_container ? "" : `<br><small>${__("Container Loading responsibility is required to change contents.")}</small>`}</div>` : "";
		const serial_notice = serials.length ? `<div class="alert alert-success mt-3"><strong>${serials.length} ${__("exact ERPNext Serial Numbers")}</strong><br>
			<small>${serials.map((value) => e(value)).join(", ")}</small></div>` : "";
		const retag_actions = state.lookup.can_retag && unit.tag_kind !== "Reusable Container" ? `<div class="alert alert-primary mt-3 cfg-logistics-retagging">
			<strong>${__("Stock Retagging")}</strong><br><small>${__("Same-warehouse physical quantity control. ERPNext stock does not move.")}</small>
			<div class="mt-2"><button class="btn btn-primary split-unused-tag">${__("Split to New Main Tag")}</button>
			${unit.tag_kind === "Main Stock Tag" ? `<button class="btn btn-primary split-child-tag">${__("Split to Detachable Child")}</button>` : ""}
			<button class="btn btn-warning transfer-active-tag">${__("Move to Active Tag")}</button></div></div>` : "";
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Scanned Tag Status")}</small><h3>${e(unit.visible_code)}</h3><strong>${unit.tag_kind === "Reusable Container" ? (pending_output ? `${e(pending_output.item_code)} · ${__("Pending ERP")}` : container_items) : e(unit.item_code || __("No item assigned"))}</strong></div>
				<div>${container_action}${!wip ? `<button class="btn btn-default lookup-repack">${__("Move / Repack")}</button>${(unit.tag_kind === "Reusable Container" || membership) ? `<button class="btn btn-default lookup-release-stock">${__("Release Stock Tag")}</button>` : ""}<button class="btn btn-default lookup-isolation">${__("FEFO / FIFO Isolation")}</button>` : ""}<button class="btn btn-default lookup-reservations">${__("Reservations / Consume Pending")}</button>${state.lookup.can_view_genealogy ? `<button class="btn btn-default explore-genealogy" data-code="${e(unit.visible_code)}">${__("Full Genealogy")}</button>` : ""}
				<button class="btn btn-default close-lookup">${__("Close")}</button></div></div>
			<div class="cfg-logistics-tag-grid">
				<div><small>${unit.tag_kind === "Reusable Container" ? __("Loaded Batch") : __("Batch")}</small><strong>${unit.tag_kind === "Reusable Container" ? container_batches : e(unit.batch_no || __("No Batch"))}</strong></div>
				<div><small>${__("Company")}</small><strong>${e(unit.inventory_company || "-")}</strong></div>
				<div><small>${__("Location")}</small><strong>${e(unit.current_warehouse || unit.physical_custodian || __("In Transit / Unassigned"))}</strong></div>
				<div><small>${unit.tag_kind === "Reusable Container" ? __("Loaded Content Quantity") : __("Quantity")}</small><strong>${unit.tag_kind === "Reusable Container" ? container_quantity : `${format_number(unit.current_qty)} ${e(unit.stock_uom || "")}`}</strong></div>
				<div><small>${__("Available / Reserved")}</small><strong>${unit.tag_kind === "Reusable Container" ? container_availability : `${format_number(unit.available_qty)} / ${format_number(unit.reserved_qty)}`}</strong></div>
				<div><small>${__("Lifecycle")}</small><strong>${e(unit.identity_state)} · ${e(unit.movement_state)} · ${e(unit.quality_state)}</strong></div>
				<div class="cfg-tag-expiry"><small>${__("Expiry")}</small><strong>${e(scanned_expiry || "-")}</strong></div>
			</div>
			${globalThis.cfg_finished_certificate_data?.html(state.lookup.finished_output_data,e) || ""}
			${globalThis.cfg_finished_certificate_data?.stockActivityHTML?.(state.lookup.stock_activity,e,__) || ""}
			${globalThis.cfg_finished_certificate_data?.certificatesHTML?.(state.lookup.certificate_details,e,__) || ""}
			${pending_output_notice}${membership_notice}${content_notice}${serial_notice}${retag_actions}
			<div class="cfg-logistics-last-movement"><small>${__("Last movement")}</small><strong>${movement ? `${e(movement.event_type)} · ${e(display_datetime(movement.posting_datetime))}` : __("No quantity movement recorded")}</strong></div>
			<div class="cfg-logistics-related"><small>${__("Related Manifests")}</small><div>${manifests || `<span class="text-muted">${__("No Manifest history for this tag")}</span>`}</div></div>
			<div class="cfg-logistics-related"><small>${__("Customer Delivery History")}</small><div>${customer_deliveries || `<span class="text-muted">${__("No delivered customer allocation for this tag")}</span>`}</div></div>
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".lookup-manifest").on("click", function () { open_manifest($(this).data("name")); });
		$lookup.find(".lookup-delivery").on("click", function () { open_delivery_session($(this).data("name")); });
		$lookup.find(".lookup-return").on("click", function () { open_customer_return({ name: $(this).data("name") }); });
		$lookup.find(".explore-genealogy").on("click", function () {
			frappe.set_route("material-genealogy", $(this).data("code"));
		});
		$lookup.find(".lookup-reservations").on("click", () => open_reservations());
		$lookup.find(".lookup-isolation").on("click", () => open_stock_isolation(unit.visible_code));
		$lookup.find(".lookup-repack").on("click", () => open_container_repack(unit.visible_code));
		$lookup.find(".lookup-release-stock").on("click", () => open_container_repack(unit.visible_code,true));
		$lookup.find(".manage-container").on("click", manage_container_dialog);
		$lookup.find(".split-unused-tag").on("click", () => open_stock_retagging_dialog("split"));
		$lookup.find(".split-child-tag").on("click", () => open_stock_retagging_dialog("child"));
		$lookup.find(".transfer-active-tag").on("click", () => open_stock_retagging_dialog("transfer"));
	}

	function render_withdrawal_card(lookup) {
		const e = frappe.utils.escape_html;
		const card = lookup.withdrawal_card;
		const withdrawal = lookup.withdrawal;
		const allocations = (withdrawal?.withdrawal_allocations || []).map((row) =>
			`<div class="cfg-logistics-list-row"><div><strong>${e(row.visible_code || row.line_kind)}</strong>
			<small>${e(row.line_kind)} · ${e(row.state)}</small></div>
			<div><strong>${format_number(row.qty)} ${e(row.stock_uom || "")}</strong>
			${withdrawal.can_edit_selection && row.handling_unit ? `<button class="btn btn-xs btn-danger remove-withdrawal-tag" data-unit="${e(row.handling_unit)}">${__("Remove")}</button>` : ""}</div></div>`
		).join("");
		let actions = "";
		if (!card.active_cycle) {
			actions = card.can_trigger ? `<button class="btn btn-primary trigger-withdrawal-card">${__("Trigger Withdrawal Card")}</button>` : "";
		} else if (!withdrawal) {
			actions = `<div class="alert alert-warning">${__("The Withdrawal Signal is waiting for supervisor approval.")}</div>`;
		} else {
			const non_stock_notice = withdrawal.non_stock_operational_tracking ?
				`<div class="alert alert-info mt-3"><strong>${__("Kanban operational inventory")}</strong> · ${__("This non-stock Item requires physical tags. Confirmation consumes the Handling Unit balance without creating an ERPNext Material Issue.")}</div>` : "";
			actions = `<div class="cfg-logistics-toolbar mt-3">
			${withdrawal.can_edit_selection && withdrawal.withdrawal_tag_policy !== "No Physical Tag" ? `<button class="btn btn-primary add-withdrawal-tag">${__("Add Stock Tag")}</button>` : ""}
			${withdrawal.can_use_untagged_stock ? `<button class="btn btn-default use-untagged-withdrawal">${__("Use ERP Stock without Tags")}</button>` : ""}
			${withdrawal.can_prepare ? `<button class="btn btn-warning prepare-withdrawal">${__("Prepare Withdrawal")}</button>` : ""}
			${withdrawal.can_confirm ? `<button class="btn btn-success confirm-withdrawal">${withdrawal.non_stock_operational_tracking ? __("Confirm Tagged Withdrawal") : __("Create Material Issue")}</button>` : ""}
			${withdrawal.withdrawal_stock_entry ? `<button class="btn btn-default open-withdrawal-entry">${__("Open Stock Entry")}</button>` : ""}
			${withdrawal.can_discard_draft ? `<button class="btn btn-danger discard-withdrawal-draft">${__("Discard Draft and Retry")}</button>` : ""}
			</div>${non_stock_notice}`;
		}
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Stock Withdrawal Kanban")}</small>
			<h3>${e(card.card_number || card.card)}</h3><strong>${e(card.item_code)}</strong></div>
			<button class="btn btn-default close-lookup">${__("Close")}</button></div>
			<div class="cfg-logistics-tag-grid">
			<div><small>${__("Source Warehouse")}</small><strong>${e(card.source_warehouse)}</strong></div>
			<div><small>${__("Card Quantity")}</small><strong>${format_number(card.quantity)} ${e(card.stock_uom || "")}</strong></div>
			<div><small>${__("Cycle")}</small><strong>${e(card.active_cycle || __("Not triggered"))}</strong></div>
			<div><small>${__("Withdrawal Status")}</small><strong>${e(withdrawal?.withdrawal_status || __("Waiting"))}</strong></div>
			<div><small>${__("Tag Policy")}</small><strong>${e(withdrawal?.withdrawal_tag_policy || "-")}</strong></div>
			<div><small>${__("Selected")}</small><strong>${format_number(withdrawal?.selected_qty || 0)} / ${format_number(card.quantity)}</strong></div></div>
			${allocations ? `<div class="mt-3"><strong>${__("Selected Stock")}</strong>${allocations}</div>` : ""}
			${actions}</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".trigger-withdrawal-card").on("click", () => trigger_withdrawal_card(card));
		$lookup.find(".add-withdrawal-tag").on("click", () => add_withdrawal_tag_dialog(card, withdrawal));
		$lookup.find(".use-untagged-withdrawal").on("click", () => withdrawal_action("select_untagged_stock", card, withdrawal));
		$lookup.find(".prepare-withdrawal").on("click", () => withdrawal_action("prepare_withdrawal", card, withdrawal));
		$lookup.find(".confirm-withdrawal").on("click", () => confirm_withdrawal(card, withdrawal));
		$lookup.find(".open-withdrawal-entry").on("click", () => frappe.set_route("Form", "Stock Entry", withdrawal.withdrawal_stock_entry));
		$lookup.find(".discard-withdrawal-draft").on("click", () => {
			frappe.prompt([{ fieldname: "reason", label: __("Discard Reason"), fieldtype: "Small Text", reqd: 1 }],
				async (values) => {
					await frappe.call({ method: "cfg_kanban.services.withdrawal.discard_withdrawal_draft",
						args: { cycle_name: withdrawal.name, reason: values.reason,
							operator_session_token: state.token }, freeze: true,
						freeze_message: __("Discarding unused Material Issue draft...") });
					await lookup_tag(card.card_number || card.card);
				}, __("Discard Draft Material Issue"), __("Discard and Retry"));
		});
		$lookup.find(".remove-withdrawal-tag").on("click", function () {
			withdrawal_action("remove_withdrawal_tag", card, withdrawal, { handling_unit: $(this).data("unit") });
		});
	}

	async function trigger_withdrawal_card(card) {
		const response = await frappe.call({
			method: "cfg_kanban.api.logistics.trigger_withdrawal_card",
			args: { card_name: card.card, event_token: unique_token(), operator_session_token: state.token },
			freeze: true, freeze_message: __("Triggering Withdrawal Card..."),
		});
		if (response.message.waiting_approval) frappe.msgprint(__("Withdrawal Signal {0} is waiting for supervisor approval.", [response.message.signal]));
		await lookup_tag(card.card_number || card.card);
	}

	function add_withdrawal_tag_dialog(card, withdrawal) {
		const dialog = new frappe.ui.Dialog({
			title: __("Add Stock Tag to Withdrawal"),
			fields: [
				{ fieldname: "scan_value", label: __("Stock Tag Barcode / QR"), fieldtype: "Data", reqd: 1 },
				{ fieldname: "camera", label: __("Scan with Camera"), fieldtype: "Button", click() {
					camera_value((value) => dialog.set_value("scan_value", value));
				} },
				{ fieldname: "qty", label: __("Quantity from this Tag"), fieldtype: "Float", reqd: 1,
					default: withdrawal.remaining_qty },
			],
			primary_action_label: __("Add Tag"),
			primary_action: async (values) => {
				dialog.hide();
				await withdrawal_action("add_withdrawal_tag", card, withdrawal, {
					scan_value: values.scan_value, qty: values.qty,
				});
			},
		});
		dialog.show();
		dialog.get_field("scan_value").$input.focus();
	}

	async function withdrawal_action(method, card, withdrawal, extra) {
		await frappe.call({
			method: `cfg_kanban.services.withdrawal.${method}`,
			args: { cycle_name: withdrawal.name, event_token: unique_token(),
				operator_session_token: state.token, ...(extra || {}) },
			freeze: true, freeze_message: __("Updating stock withdrawal..."),
		});
		await lookup_tag(card.card_number || card.card);
	}

	async function confirm_withdrawal(card, withdrawal) {
		const response = await frappe.call({
			method: "cfg_kanban.services.withdrawal.get_withdrawal_requirements",
			args: { cycle_name: withdrawal.name, operator_session_token: state.token },
			freeze: true, freeze_message: withdrawal.non_stock_operational_tracking ?
				__("Checking tagged operational withdrawal...") : __("Checking Material Issue requirements..."),
		});
		const requirements = response.message.fields || [];
		if (!requirements.length) return submit_withdrawal(card, withdrawal);
		const dialog = new frappe.ui.Dialog({
			title: __("Required Material Issue Details"),
			fields: required_erp_dialog_fields(requirements),
			primary_action_label: __("Create Material Issue"),
			primary_action: async (values) => {
				dialog.hide();
				await submit_withdrawal(card, withdrawal,
					JSON.stringify(required_erp_values(requirements, values)));
			},
		});
		dialog.show();
	}

	async function submit_withdrawal(card, withdrawal, required_erp_inputs) {
		await frappe.call({
			method: "cfg_kanban.services.withdrawal.confirm_withdrawal",
			args: { cycle_name: withdrawal.name, event_token: unique_token(),
				operator_session_token: state.token, required_erp_inputs },
			freeze: true, freeze_message: withdrawal.non_stock_operational_tracking ?
				__("Consuming tagged operational stock...") : __("Creating ERPNext Material Issue..."),
		});
		await lookup_tag(card.card_number || card.card);
		await refresh_list();
	}

	function render_transfer_card(lookup) {
		const e = frappe.utils.escape_html;
		const card = lookup.transfer_card;
		const manifest = lookup.transfer_manifest;
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Transfer Kanban Card")}</small>
			<h3>${e(card.card_number || card.card)}</h3><strong>${e(card.item_code)}</strong></div>
			<button class="btn btn-default close-lookup">${__("Close")}</button></div>
			<div class="cfg-logistics-route"><div><small>${__("FROM")}</small><strong>${e(card.source_warehouse)}</strong></div>
			<div class="cfg-logistics-arrow">→</div><div><small>${__("TO")}</small><strong>${e(card.destination_warehouse)}</strong></div></div>
			${manifest ? `<div class="alert alert-success mt-3"><strong>${e(manifest.name)} · ${e(manifest.state)}</strong><br>
			<small>${__("This card is already linked to its controlled Movement Manifest.")}</small></div>
			<button class="btn btn-primary open-transfer-manifest" data-name="${e(manifest.name)}">${__("Open Movement Manifest")}</button>` :
			`<div class="alert alert-warning mt-3">${card.active_cycle ? __("The Transfer Cycle is waiting for supervisor approval.") : __("Trigger this card to start its controlled warehouse replenishment.")}</div>
			${card.can_trigger ? `<button class="btn btn-primary trigger-transfer-card" data-name="${e(card.card)}">${__("Trigger Transfer Card")}</button>` : ""}`}
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".open-transfer-manifest").on("click", function () { open_manifest($(this).data("name")); });
		$lookup.find(".trigger-transfer-card").on("click", function () {
			const card_name = $(this).data("name");
			frappe.confirm(__("Trigger this Transfer Card and create its replenishment Signal?"), async () => {
				const response = await frappe.call({
					method: "cfg_kanban.api.logistics.trigger_transfer_card",
					args: { card_name, event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Triggering Transfer Card..."),
				});
				if (response.message.manifest) {
					state.lookup = null; render_lookup(); await open_manifest(response.message.manifest);
					frappe.show_alert({ message: __("Transfer released to Logistics"), indicator: "green" });
				} else {
					frappe.msgprint(__("Transfer Signal {0} is waiting for supervisor approval.", [response.message.signal]));
					await lookup_tag(card.card_number || card.card);
				}
				await refresh_list();
			});
		});
	}

	function render_supplier_receiving(context) {
		const e = frappe.utils.escape_html;
		const direct = context.mode === "purchase_card";
		const can_override = Boolean(state.operator?.can_override);
		const rows = (context.pending_orders || []).map((row) => `<div class="frappe-card cfg-logistics-list-row supplier-receipt-row">
			<div><strong>${e(row.item_code)}</strong><small>${e(row.supplier)} · ${e(row.purchase_order)}</small>
			<small>${__("Purchase Card")}: ${e(row.card_number || "-")} · ${e(row.priority || "Normal")}</small></div>
			<div><strong>${format_number(row.outstanding_qty)} ${e(row.purchase_uom)} ${__("outstanding")}</strong>
			<small>${format_number(row.outstanding_stock_qty)} ${e(row.stock_uom)} · ${e(row.purchase_status)}</small>
			${direct || can_override ? `<button class="btn btn-primary receive-supplier" data-cycle="${e(row.cycle)}">${direct ? __("Receive This Order") : __("Supervisor Select")}</button>` : ""}</div>
		</div>`).join("") || `<div class="alert alert-success">${__("No submitted Purchase Orders are awaiting receipt at this warehouse.")}</div>`;
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${direct ? __("Purchase Kanban Receiving") : __("Warehouse Receiving Point")}</small>
			<h3>${e(context.warehouse)}</h3><strong>${e(context.company || "-")}</strong></div>
			<button class="btn btn-default close-lookup">${__("Close")}</button></div>
			<div class="alert ${direct ? "alert-success" : "alert-info"} mt-3">${direct ?
				__("The original Purchase Kanban card selected its exact submitted order.") :
				__("Pending orders are filtered to this warehouse. Scan the original Purchase Kanban card to select the exact order.")}</div>
			<div class="cfg-supplier-receipts">${rows}</div>
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".receive-supplier").on("click", function () {
			const row = (context.pending_orders || []).find((value) => value.cycle === $(this).data("cycle"));
			if (row) supplier_receipt_dialog(row, !direct);
		});
	}

	function render_dispatch_operations(context) {
		const e = frappe.utils.escape_html;
		const can_create = Boolean(state.operator?.can_start);
		const colour = {
			Blue: "#1d4ed8", Green: "#15803d", Orange: "#c2410c",
			Red: "#b91c1c", Purple: "#7e22ce", Grey: "#4b5563",
		};
		const profiles = (context.profiles || []).map((profile) => {
			const scope = profile.customer_site || profile.territory || profile.logistics_route || __("General");
			const destination = profile.destination_warehouse || profile.transit_warehouse ||
				profile.destination_assignment_policy;
			return `<div class="frappe-card cfg-logistics-list-row dispatch-profile-row"
				style="border-left:6px solid ${colour[profile.display_colour] || colour.Blue}">
				<div><strong>${e(profile.business_label)}</strong>
				<small>${e(profile.plan_type)} · ${e(profile.fulfilment_mode)}</small>
				<small>${__("Scope")}: ${e(scope)} · ${__("Destination")}: ${e(destination || "-")}</small>
				<small>${e(profile.instructions)}</small></div>
				<div><span class="indicator-pill blue">${__("Priority")} ${e(profile.priority)}</span>
				<small>${e(profile.tag_policy)} · ${e(profile.stock_rotation_policy)} · ${__("Rev")} ${e(profile.revision)}</small>
				<div><button class="btn btn-default review-dispatch-profile" data-name="${e(profile.name)}">${__("Review")}</button>
				${can_create ? `<button class="btn btn-primary create-dispatch-plan" data-name="${e(profile.name)}">${__("Create Dispatch Plan")}</button>` : ""}</div></div>
			</div>`;
		}).join("") || `<div class="alert alert-warning">${__("No active Dispatch Profile is assigned to this operator at this Dispatch Point. Ask a manager to check the Profile responsibility and Operator Profile responsibilities.")}</div>`;
		const plans = (context.plans || []).map((plan) => `<div class="frappe-card cfg-logistics-list-row">
			<div><strong>${e(plan.name)} · ${e(plan.business_label)}</strong>
			<small>${e(plan.plan_type)} · ${e(plan.customer || plan.territory || plan.logistics_route || "-")}</small>
			<small>${__("Reserved / Requested")}: ${e(plan.quantity_summary || "-")}</small></div>
			<div><span class="indicator-pill ${state_colour(plan.state)}">${e(plan.state)}</span>
			<span class="indicator-pill ${plan.priority === "Urgent" ? "red" : "blue"}">${e(plan.priority)}</span>
			<button class="btn btn-primary open-dispatch-plan" data-name="${e(plan.name)}">${__("Open")}</button></div>
		</div>`).join("") || `<div class="alert alert-light">${__("No open Dispatch Plans at this point.")}</div>`;
		const recommendation = context.auto_selected_profile ?
			`<div class="alert alert-success"><strong>${__("Recommended workflow")}</strong>: ${e((context.profiles || [])[0]?.business_label || context.auto_selected_profile)}. ${__("It is the only authorized Profile at this point; review it before continuing.")}</div>` : "";
		const hidden = context.unauthorized_profile_count ?
			`<p class="text-muted">${__("{0} active workflow(s) are hidden because they are outside this operator's responsibilities.", [context.unauthorized_profile_count])}</p>` : "";
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Dispatch Operations Point")}</small>
			<h3>${e(context.location_reference || context.warehouse)}</h3>
			<strong>${e(context.warehouse)} · ${e(context.company || "-")}</strong></div>
			<button class="btn btn-default close-lookup">${__("Close")}</button></div>
			<div class="alert alert-info mt-3"><strong>${__("Prepare and fulfil customer stock")}</strong><br>
			${__("Create and reserve a picking Plan. Vehicle Delivery continues through lorry selection and physical loading. Direct Warehouse Delivery and Customer Pickup become Ready for Fulfilment and deliver from the prepared source Warehouse.")}</div>
			${recommendation}<h4>${__("Open Dispatch Plans")}</h4>${plans}
			<h4 class="mt-4">${__("Authorized Dispatch Workflows")}</h4>${profiles}${hidden}
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".review-dispatch-profile").on("click", function () {
			const profile = (context.profiles || []).find((row) => row.name === $(this).data("name"));
			if (profile) review_dispatch_profile(profile);
		});
		$lookup.find(".create-dispatch-plan").on("click", function () {
			const profile = (context.profiles || []).find((row) => row.name === $(this).data("name"));
			if (profile) create_dispatch_plan_dialog(profile);
		});
		$lookup.find(".open-dispatch-plan").on("click", function () {
			open_dispatch_plan($(this).data("name"));
		});
	}

	function review_dispatch_profile(profile) {
		const e = frappe.utils.escape_html;
		const yes_no = (value) => value ? __("Yes") : __("No");
		const dialog = new frappe.ui.Dialog({
			title: profile.business_label,
			size: "large",
			fields: [{ fieldname: "policy", fieldtype: "HTML", options: `<div class="alert alert-info">
				<strong>${__("Profile policy used by every new Dispatch Plan")}</strong><br>
				${e(profile.instructions)}</div>
				<div class="table-responsive"><table class="table table-bordered">
				<tr><th>${__("Plan Type")}</th><td>${e(profile.plan_type)}</td><th>${__("Fulfilment")}</th><td>${e(profile.fulfilment_mode)}</td></tr>
				<tr><th>${__("Source")}</th><td>${e(profile.source_warehouse)}</td><th>${__("Destination Policy")}</th><td>${e(profile.destination_assignment_policy)}</td></tr>
				<tr><th>${__("Tag Policy")}</th><td>${e(profile.tag_policy)}</td><th>${__("Stock Rotation")}</th><td>${e(profile.stock_rotation_policy)}</td></tr>
				<tr><th>${__("Approval Required")}</th><td>${yes_no(profile.approval_required)}</td><th>${__("Proof Policy")}</th><td>${e(profile.proof_policy)}</td></tr>
				${profile.fulfilment_mode === "Customer Pickup" ? `<tr><th>${__("Pickup Acknowledgement")}</th><td colspan="3">${e(profile.pickup_acknowledgement || "Recipient Name")}</td></tr>` : ""}
				<tr><th>${__("Route Scope")}</th><td>${e(profile.route_sequence_scope || "Per Dispatch Plan")}</td><th>${__("Customer Verification")}</th><td>${e(profile.customer_verification || "Require Customer Site QR")}</td></tr>${profile.fulfilment_mode==="Vehicle Delivery"?`<tr><th>${__("Default Route Template")}</th><td>${e(profile.route_template || "-")}</td><th>${__("Route Approval")}</th><td>${yes_no(profile.route_approval_required || profile.route_sequence_scope==="Combined Lorry Trip")}</td></tr>`:""}
				<tr><th>${__("Responsibility")}</th><td>${e(profile.dispatch_responsibility)}</td><th>${__("Profile Revision")}</th><td>${e(profile.revision)}</td></tr>
				</table></div>
				<p class="text-muted">${__("Creating a Plan snapshots this revision. Later Profile edits do not rewrite an existing Plan.")}</p>` }],
		});
		dialog.onhide = focus_scanner;
		dialog.show();
	}

	function create_dispatch_plan_dialog(profile) {
		const customer_order = profile.plan_type === "Customer Order";
		const open_route = profile.plan_type === "Open Route Stock";
		let dialog, order_request = 0, loading_order = false, order_ready = false;
		function replace_items(rows) {
			dialog.fields_dict.items.df.data = rows;
			dialog.fields_dict.items.grid.refresh();
		}
		async function load_order_items() {
			if (!dialog) return;
			const request = ++order_request;
			const sales_order = dialog.get_value("sales_order");
			order_ready = false;
			loading_order = false;
			replace_items([]);
			dialog.enable_primary_action();
			if (!sales_order) return;
			loading_order = true;
			dialog.disable_primary_action();
			try {
				const response = await frappe.call({
					method: "cfg_kanban.services.dispatch_planning.get_dispatch_sales_order_lines",
					args: {dispatch_profile: profile.name, sales_order,
						customer_site: dialog.get_value("customer_site"), operator_session_token: state.token},
				});
				if (request !== order_request) return;
				replace_items(response.message.lines || []);
				order_ready = true;
			} catch (error) {
				if (request === order_request) scanner_error(server_error_message(error, __("Sales Order quantities could not be loaded.")));
			} finally {
				if (request === order_request) {
					loading_order = false;
					if (order_ready) dialog.enable_primary_action();
				}
			}
		}
		const fields = [
			{ fieldname: "workflow", fieldtype: "HTML", options: `<div class="alert alert-info">
				<strong>${frappe.utils.escape_html(profile.business_label)}</strong><br>
				${__("Source")}: ${frappe.utils.escape_html(profile.source_warehouse)} · ${__("Policy")}: ${frappe.utils.escape_html(profile.tag_policy)}
			</div>` },
			{ fieldname: "customer_site", label: __("Customer Site"), fieldtype: "Link",
				options: "CFG Kanban Customer Scan Point", reqd: customer_order ? 1 : 0,
				hidden: customer_order ? 0 : 1, default: profile.customer_site || "",
				onchange: () => { if (dialog?.get_value("sales_order")) return load_order_items(); } },
			{ fieldname: "sales_order", label: __("Optional Submitted Sales Order"),
				fieldtype: "Link", options: "Sales Order", hidden: customer_order ? 0 : 1,
				get_query: () => ({filters: {docstatus: 1, company: profile.company,
					status: ["not in", ["Closed", "On Hold", "Cancelled"]]}}),
				onchange: load_order_items },
			{ fieldname: "required_date", label: __("Required Date"), fieldtype: "Date",
				hidden: customer_order ? 0 : 1, default: frappe.datetime.get_today() },
			{ fieldname: "logistics_route", label: __("Logistics Route"), fieldtype: "Link",
				options: "CFG Kanban Logistics Route", hidden: open_route ? 0 : 1,
				default: profile.logistics_route || "" },
			{ fieldname: "territory", label: __("Territory"), fieldtype: "Link",
				options: "Territory", hidden: open_route ? 0 : 1, default: profile.territory || "" },
			{ fieldname: "trip_date", label: __("Trip Date"), fieldtype: "Date",
				description: __("Planned departure date. Keep the same Plan for a multi-day trip and reconcile at its actual end."),
				reqd: open_route ? 1 : 0, hidden: open_route ? 0 : 1,
				default: frappe.datetime.get_today() },
			{ fieldname:"route_template",label:__("Customer Route Template"),fieldtype:"Link",options:"CFG Kanban Route Template",
                default:profile.route_template || "",hidden:profile.fulfilment_mode!=="Vehicle Delivery",get_query:()=>({filters:{active:1,company:profile.company}}),
                description:__("Customer sequence is copied for this dispatch. A Supervisor can reorder the trip route before approving it.") },
			{ fieldname: "priority", label: __("Priority"), fieldtype: "Select",
				options: "Low\nNormal\nHigh\nUrgent", default: "Normal", reqd: 1 },
			{ fieldname: "quantity_help", fieldtype: "HTML", options: `<p class="text-muted">${__("Selecting a Sales Order loads its remaining undelivered stock quantities. Reduce quantities for a partial dispatch. Without a Sales Order, enter the Item and quantity manually. All quantities use the Item stock UOM.")}</p>` },
			{ fieldname: "items", label: __("Required Stock"), fieldtype: "Table",
				in_place_edit: true, reqd: 1, fields: [
					{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item",
						reqd: 1, in_list_view: 1, columns: 3 },
					{ fieldname: "batch_no", label: __("Optional Batch"), fieldtype: "Link", options: "Batch",
						in_list_view: 1, columns: 2 },
					{ fieldname: "stock_uom", label: __("Stock UOM"), fieldtype: "Data", read_only: 1,
						in_list_view: 1, columns: 2 },
					{ fieldname: "requested_qty", label: __("Requested Qty"), fieldtype: "Float",
						reqd: 1, in_list_view: 1, columns: 3 },
				] },
		];
		dialog = new frappe.ui.Dialog({
			title: __("Create Dispatch Plan"), size: "extra-large", fields,
			primary_action_label: __("Create Draft Plan"), primary_action: async (values) => {
				if (loading_order || (values.sales_order && !order_ready)) {
					return scanner_error(__("Wait for the selected Sales Order quantities to load successfully."));
				}
				const items = values.items || [];
				if (!items.length || items.some((row) => !row.item_code || !(Number(row.requested_qty) > 0))) {
					return scanner_error(__("Enter an Item and a positive Requested Qty for every Required Stock row."));
				}
				const response = await frappe.call({
					method: "cfg_kanban.services.dispatch_planning.create_dispatch_plan",
					args: {
						dispatch_profile: profile.name, route_template: values.route_template || null, lines: JSON.stringify(values.items || []),
						customer_site: values.customer_site, sales_order: values.sales_order,
						logistics_route: values.logistics_route, territory: values.territory,
						required_date: values.required_date, trip_date: values.trip_date,
						priority: values.priority, event_token: unique_token(),
						operator_session_token: state.token,
					}, freeze: true, freeze_message: __("Creating Dispatch Plan..."),
				});
				dialog.hide();
				state.lookup = { dispatch_plan: response.message };
				state.scan_mode = "lookup";
				render_lookup();
				focus_scanner();
			},
		});
		dialog.onhide = () => { ++order_request; focus_scanner(); };
		dialog.show();
	}

	async function open_dispatch_plan(name) {
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.get_dispatch_plan",
				args: { dispatch_plan: name, operator_session_token: state.token },
				freeze: true, freeze_message: __("Opening Dispatch Plan..."),
			});
			state.lookup = { dispatch_plan: response.message };
			state.scan_mode = "lookup";
			state.dispatch_plan_line = null;
			render_lookup();
			focus_scanner();
		} catch (error) {
			scanner_error(server_error_message(error, __("Dispatch Plan could not be opened.")));
		}
	}

	function render_dispatch_plan(plan) {
		const e = frappe.utils.escape_html;
		const can_tag = ["Tagged", "Mixed"].includes(plan.tag_policy);
		const can_untagged = ["Untagged", "Mixed"].includes(plan.tag_policy);
		const lines = (plan.lines || []).filter(line => !line.cancelled_before_loading).map((line) => {
			const remaining = Math.max(Number(line.requested_qty || 0) - Number(line.reserved_qty || 0), 0);
			const suggestions = (plan.suggested_tags_by_line?.[line.name] || []).map((tag) =>
				`${e(tag.handling_unit_id)} (${format_number(tag.available_qty)} ${e(tag.stock_uom)}${tag.expiry_date ? ` · ${e(tag.expiry_date)}` : ""})`
			).join("<br>");
			return `<tr><td><strong>${e(line.item_code)}</strong><br><small>${e(line.item_name || "")}</small>
                ${plan.consolidated_customer_orders ? `<br><strong>${e(line.customer || '')}</strong> · ${e(line.customer_site || '')}<br><small>${e(line.sales_order || '')} · ${e(line.sales_order_item || '')}</small>` : ''}
				${suggestions ? `<br><small class="text-muted"><strong>${e(plan.stock_rotation_policy)} ${__("suggestion")}:</strong><br>${suggestions}</small>` : ""}</td>
				<td>${e(line.batch_no || "-")}</td><td>${format_number(line.requested_qty)} ${e(line.stock_uom)}</td>
				<td>${format_number(line.reserved_qty)} · ${e(line.line_state)}</td><td>
				${plan.can_reserve && can_tag && remaining > 0 ? `<button class="btn btn-xs btn-primary arm-plan-tag" data-line="${e(line.name)}">${__("Scan Tagged Stock")}</button>` : ""}
				${plan.can_reserve && can_untagged && remaining > 0 ? `<button class="btn btn-xs btn-default reserve-plan-untagged" data-line="${e(line.name)}" data-remaining="${remaining}">${__("Reserve Untagged")}</button>` : ""}
			</td></tr>`;
		}).join("");
		const allocations = (plan.allocations || []).map((row) => `<tr>
			<td>${e(row.visible_code || row.handling_unit || "ERP STOCK")}</td><td>${e(row.allocation_kind)}</td>
			<td>${e(row.item_code)} / ${e(row.batch_no || "-")}${plan.consolidated_customer_orders ? `<br><small>${e((plan.lines || []).find(line => line.name === row.dispatch_plan_line)?.customer || "")} · ${e((plan.lines || []).find(line => line.name === row.dispatch_plan_line)?.sales_order || "")}</small>` : ""}</td><td>${format_number(row.allocated_qty)} ${e(row.stock_uom)}</td>
			<td>${e(row.state)}</td><td>${row.state === "Reserved" && plan.can_reserve ? `<button class="btn btn-xs btn-danger release-plan-allocation" data-name="${e(row.name)}">${__("Release")}</button>` : ""}</td>
		</tr>`).join("") || `<tr><td colspan="6" class="text-muted">${__("No stock is reserved yet.")}</td></tr>`;
		const scan_notice = state.scan_mode === "dispatch-plan-tag" && state.dispatch_plan_line ?
			`<div class="alert alert-warning"><strong>${__("TAG RESERVATION SCANNING ARMED")}</strong><br>${__("Scan one physical Stock Tag for the selected Item line. The system reserves only up to the remaining Plan quantity.")}</div>` : "";
		const vehicle_scan_notice = state.scan_mode === "dispatch-plan-vehicle" ?
			`<div class="alert alert-warning"><strong>${__("LORRY CLAIM SCAN ARMED")}</strong><br>${__("Scan the Warehouse Operations card fixed to the assigned lorry. The Plan and reservations remain unchanged until a valid Company-specific lorry card is accepted.")}</div>` : "";
		const vehicle_notice = plan.vehicle_warehouse ?
			`<div class="alert alert-success"><strong>${__("Claimed vehicle")}: ${e(plan.vehicle_reference || plan.vehicle_warehouse)}</strong><br>${e(plan.vehicle_warehouse)}${plan.movement_manifest ? ` · ${__("Loading Manifest")}: ${e(plan.movement_manifest)}` : ""}</div>` :
			(plan.state === "Ready for Vehicle" ? `<div class="alert alert-info"><strong>${__("Ready for late vehicle assignment")}</strong><br>${__("Scan the actual lorry Warehouse card only when the vehicle is physically available for loading.")}</div>` : "");
		const actions = [
			plan.fulfilment_mode==="Vehicle Delivery" && plan.vehicle_warehouse ? `<button class="btn btn-default view-plan-route">${__("Customer Route Sheet")}</button><button class="btn btn-default edit-plan-route">${__("Plan / Approve Route Sequence")}</button>` : "",
			plan.can_close_plan ? `<button class="btn btn-success close-dispatch-plan">${__("Close Plan")}</button>` : "",
			plan.can_review_dispatch ? `<button class="btn btn-default review-dispatch-trip">${__("Review / Reconcile Trip")}</button>` : "",
			["Reviewing","Held"].includes(plan.dispatch_review_state) ? `<button class="btn btn-default recover-dispatch-stock">${__("Return / Transfer Leftovers")}</button>` : "",
			plan.can_start_route_delivery ? `<button class="btn btn-success start-open-route">${__("Start / Resume Route Visit")}</button>` : "",
			plan.route_delivery?.can_plan_stops ? `<button class="btn btn-default plan-route-stop">${__("Plan Customer Stop")}</button>${plan.route_delivery.can_approve_order ? `<button class="btn btn-default approve-route-order">${__("Approve Stop Order")}</button>` : ""}<button class="btn btn-default skip-route-stop">${__("Skip Planned Stop")}</button>` : "",
			plan.can_start_fulfilment ? `<button class="btn btn-success start-prepared-delivery" data-plan="${e(plan.name)}">${plan.delivery_session ? __("Open Customer Delivery") : plan.fulfilment_mode === "Customer Pickup" ? __("Start Customer Pickup") : plan.fulfilment_mode === "Direct Warehouse Delivery" ? __("Start Warehouse Delivery") : __("Start Prepared Customer Delivery")}</button>` : "",
			plan.can_submit ? `<button class="btn btn-primary submit-dispatch-plan">${__("Submit Plan")}</button>` : "",
			plan.can_approve ? `<button class="btn btn-success approve-dispatch-plan">${__("Approve Plan")}</button>` : "",
			state.scan_mode === "dispatch-plan-tag" ? `<button class="btn btn-default stop-plan-scan">${__("Stop Tag Scanning")}</button>` : "",
			plan.can_claim_vehicle && state.scan_mode !== "dispatch-plan-vehicle" ? `<button class="btn btn-primary arm-plan-vehicle">${__("Scan Lorry Card to Claim")}</button>` : "",
			state.scan_mode === "dispatch-plan-vehicle" ? `<button class="btn btn-default stop-plan-vehicle">${__("Stop Lorry Claim Scan")}</button>` : "",
			plan.movement_manifest ? `<button class="btn btn-success open-plan-manifest">${__("Open Loading Manifest")}</button>` : "",
			plan.can_cancel ? `<button class="btn btn-danger cancel-dispatch-plan">${__("Cancel Plan")}</button>` : "",
		].join(" ");
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Dispatch Plan")}</small><h3>${e(plan.name)}</h3>
			<strong>${e(plan.business_label)} · ${e(plan.state)}</strong></div><div>
			<button class="btn btn-default back-dispatch-point">${__("Back to Dispatch Point")}</button></div></div>
			<div class="alert alert-info mt-3"><strong>${e(plan.plan_type)} · ${e(plan.fulfilment_mode)}</strong><br>
			${e(plan.company)} · ${e(plan.source_warehouse)} · ${e(plan.customer || plan.territory || plan.logistics_route || "-")}<br>
			${__("Profile snapshot")}: ${e(plan.dispatch_profile)} Rev ${e(plan.profile_revision)} · ${e(plan.tag_policy)} · ${e(plan.stock_rotation_policy)}</div>
			${scan_notice}${vehicle_scan_notice}${vehicle_notice}
			${plan.dispatch_review_state ? `<div class="alert alert-warning">${__("Dispatch Review")}: ${e(plan.dispatch_review_state)} · ${e(plan.active_dispatch_review || "")}. ${__("New fulfilment remains frozen until this review is resolved or resumed.")}</div>` : ""}
			${plan.state === "Ready for Fulfilment" ? `<div class="alert alert-success">${__("Ready for customer fulfilment directly from this Warehouse. No lorry or loading transfer is required.")}</div>` : ""}
			${plan.route_delivery ? `<div class="alert alert-info"><strong>${__("Open Route Customer Stops")}</strong> · ${e(plan.route_delivery.stop_sequence_policy)}<br>${__("Visits started / completed")}: ${format_number(plan.actual_stop_count || 0)} / ${format_number(plan.completed_stop_count || 0)}<br>${(plan.route_delivery.stops || []).map(stop=>`${e(stop.site_name || stop.customer_scan_point)} · ${__("Planned")}: ${e(String(stop.planned_sequence || "-"))} · ${__("Actual")}: ${e(String(stop.actual_sequence || "-"))} · ${e(stop.state)}`).join("<br>") || __("No customer stops recorded yet.")}</div>` : ""}
			${["Loaded","Ready for Fulfilment","Fulfilment In Progress","Fulfilled"].includes(plan.state) && plan.plan_type === "Customer Order" ? `<div class="alert alert-info"><strong>${__("Customer Fulfilment")}: ${e(plan.fulfilment_status || __("Not Started"))}</strong>${plan.delivery_session ? ` · ${e(plan.delivery_session)}` : ""}${plan.delivery_note ? ` · ${e(plan.delivery_note)}` : ""}${plan.delivery_proof ? ` · ${e(plan.delivery_proof)}` : ""}</div>` : ""}
			<div class="mb-3">${actions}</div>
			<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr><th>${__("Item")}</th><th>${__("Batch")}</th><th>${__("Requested")}</th><th>${__("Reserved")}</th><th>${__("Picking Action")}</th></tr></thead><tbody>${lines}</tbody></table></div>
			<h4>${__("Reservation Audit")}</h4><div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr><th>${__("Tag / Source")}</th><th>${__("Kind")}</th><th>${__("Item / Batch")}</th><th>${__("Quantity")}</th><th>${__("State")}</th><th></th></tr></thead><tbody>${allocations}</tbody></table></div>
			<div class="alert alert-light">${plan.movement_manifest ?
				__("Use the linked loading Manifest to confirm every physical tag or untagged pick. ERPNext stock moves only after loading is prepared and dispatch is confirmed.") :
				(["Direct Warehouse Delivery","Customer Pickup"].includes(plan.fulfilment_mode) ? __("Reservation does not move stock. Start customer fulfilment from this Warehouse; only Delivery Note submission posts the delivery.") : __("Reservation does not move stock. A valid lorry Warehouse card atomically claims this Plan and creates its controlled loading Manifest."))}</div>
		</div>`);
		$lookup.find(".view-plan-route").on("click", () => open_lorry_route("driver",{plan:plan.name}));
		$lookup.find(".edit-plan-route").on("click", () => open_lorry_route("editor",{plan:plan.name}));
		$lookup.find(".back-dispatch-point").on("click", () => {
			state.scan_mode = "lookup"; state.dispatch_plan_line = null;
			update_scanner_state(); lookup_tag(plan.dispatch_point);
		});
		$lookup.find(".recover-dispatch-stock").on("click",()=>open_dispatch_review("recovery",plan.name));
		$lookup.find(".close-dispatch-plan").on("click",()=>open_dispatch_review("close",plan.name));
		$lookup.find(".review-dispatch-trip").on("click",()=>open_dispatch_review("begin",plan.name));
		$lookup.find(".start-open-route").on("click",()=>plan.route_approval_required || plan.active_route_sheet || plan.route_sequence_scope==="Combined Lorry Trip" ? open_lorry_route("driver",{plan:plan.name}) : open_route_action("visit",plan.name));
		$lookup.find(".plan-route-stop").on("click",()=>open_route_action("plan",plan.name));
		$lookup.find(".approve-route-order").on("click",()=>open_route_action("approve",plan.name));
		$lookup.find(".skip-route-stop").on("click",()=>open_route_action("skip",plan.name));
		$lookup.find(".start-prepared-delivery").on("click", () => plan.delivery_session ? open_delivery_session(plan.delivery_session) : plan.route_approval_required || plan.active_route_sheet || plan.route_sequence_scope==="Combined Lorry Trip" ? open_lorry_route("driver",{plan:plan.name}) : open_prepared_delivery(plan.name));
		$lookup.find(".submit-dispatch-plan").on("click", () => run_dispatch_plan_action("submit_dispatch_plan", { dispatch_plan: plan.name }, __("Submitting Dispatch Plan...")));
		$lookup.find(".approve-dispatch-plan").on("click", () => run_dispatch_plan_action("approve_dispatch_plan", { dispatch_plan: plan.name }, __("Approving Dispatch Plan...")));
		$lookup.find(".arm-plan-tag").on("click", function () {
			state.dispatch_plan_line = $(this).data("line");
			state.scan_mode = "dispatch-plan-tag";
			render_dispatch_plan(plan); update_scanner_state(); focus_scanner();
		});
		$lookup.find(".stop-plan-scan").on("click", () => {
			state.scan_mode = "lookup"; state.dispatch_plan_line = null;
			render_dispatch_plan(plan); update_scanner_state(); focus_scanner();
		});
		$lookup.find(".arm-plan-vehicle").on("click", () => {
			state.scan_mode = "dispatch-plan-vehicle";
			state.dispatch_plan_line = null;
			render_dispatch_plan(plan); update_scanner_state(); focus_scanner();
		});
		$lookup.find(".stop-plan-vehicle").on("click", () => {
			state.scan_mode = "lookup";
			render_dispatch_plan(plan); update_scanner_state(); focus_scanner();
		});
		$lookup.find(".open-plan-manifest").on("click", () => open_manifest(plan.movement_manifest));
		$lookup.find(".reserve-plan-untagged").on("click", function () {
			reserve_dispatch_untagged_dialog(plan, $(this).data("line"), Number($(this).data("remaining") || 0));
		});
		$lookup.find(".release-plan-allocation").on("click", function () {
			release_dispatch_allocation_dialog(plan, $(this).data("name"));
		});
		$lookup.find(".cancel-dispatch-plan").on("click", () => cancel_dispatch_plan_dialog(plan));
	}

	async function claim_dispatch_plan_vehicle(plan, scan_value) {
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.claim_dispatch_vehicle",
				args: { dispatch_plan: plan.name, scan_value, event_token: unique_token(),
					operator_session_token: state.token },
				freeze: true, freeze_message: __("Claiming lorry and creating loading Manifest..."),
			});
			state.lookup = { dispatch_plan: response.message };
			state.scan_mode = "lookup";
			render_lookup(); update_scanner_state();
			if (response.message.movement_manifest) {
				await open_manifest(response.message.movement_manifest, { keep_lookup: true });
			}
		} catch (error) {
			scanner_error(server_error_message(error, __("The lorry could not claim this Dispatch Plan.")));
		}
		focus_scanner();
	}

	async function run_dispatch_plan_action(method, args, freeze_message) {
		const response = await frappe.call({
			method: `cfg_kanban.services.dispatch_planning.${method}`,
			args: { ...args, event_token: unique_token(), operator_session_token: state.token },
			freeze: true, freeze_message,
		});
		state.lookup = { dispatch_plan: response.message };
		state.scan_mode = "lookup"; state.dispatch_plan_line = null;
		render_lookup(); update_scanner_state(); focus_scanner();
	}

	async function reserve_dispatch_plan_tag(raw) {
		const plan = state.lookup?.dispatch_plan;
		if (!plan || !state.dispatch_plan_line) {
			state.scan_mode = "lookup";
			return scanner_error(__("Select a Dispatch Plan Item before scanning stock."));
		}
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.reserve_dispatch_tag",
				args: { dispatch_plan: plan.name, dispatch_plan_line: state.dispatch_plan_line,
					scan_value: raw, qty: 0, event_token: unique_token(),
					operator_session_token: state.token },
				freeze: true, freeze_message: __("Reserving tagged stock..."),
			});
			state.lookup = { dispatch_plan: response.message };
			state.scan_mode = "lookup"; state.dispatch_plan_line = null;
			render_lookup(); update_scanner_state();
			$scanner.find(".scanner-message").html(`<small class="text-success">${__("Stock Tag reserved: {0}", [frappe.utils.escape_html(raw)])}</small>`);
		} catch (error) {
			scanner_error(server_error_message(error, __("Stock Tag could not be reserved.")));
		}
		focus_scanner();
	}

	function reserve_dispatch_untagged_dialog(plan, line_name, remaining) {
		const line = (plan.lines || []).find((row) => row.name === line_name);
		if (!line) return;
		const dialog = new frappe.ui.Dialog({ title: __("Reserve Verified Untagged ERP Stock"), fields: [
			{ fieldname: "notice", fieldtype: "HTML", options: `<div class="alert alert-warning">${__("ERPNext remains stock authority. This action records a picking reservation only and does not move stock.")}</div>` },
			{ fieldname: "item", label: __("Item"), fieldtype: "Data", read_only: 1, default: line.item_code },
			{ fieldname: "batch_no", label: __("Batch"), fieldtype: "Link", options: "Batch", default: line.batch_no || "", read_only: line.batch_no ? 1 : 0 },
			{ fieldname: "qty", label: __("Quantity"), fieldtype: "Float", reqd: 1, default: remaining,
				description: __("Remaining Plan quantity: {0} {1}", [format_number(remaining), line.stock_uom]) },
		], primary_action_label: __("Reserve Untagged Stock"), primary_action: async (values) => {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.reserve_dispatch_untagged",
				args: { dispatch_plan: plan.name, dispatch_plan_line: line.name, qty: values.qty,
					batch_no: values.batch_no, event_token: unique_token(), operator_session_token: state.token },
				freeze: true, freeze_message: __("Checking ERPNext stock and reserving..."),
			});
			dialog.hide(); state.lookup = { dispatch_plan: response.message }; render_lookup(); focus_scanner();
		} });
		dialog.onhide = focus_scanner; dialog.show();
	}

	function release_dispatch_allocation_dialog(plan, allocation_name) {
		const dialog = new frappe.ui.Dialog({ title: __("Release Stock Reservation"), fields: [
			{ fieldname: "reason", label: __("Release Reason"), fieldtype: "Small Text", reqd: 1 },
		], primary_action_label: __("Release Reservation"), primary_action: async (values) => {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.release_dispatch_allocation",
				args: { allocation_name, reason: values.reason, event_token: unique_token(),
					operator_session_token: state.token }, freeze: true,
				freeze_message: __("Releasing stock reservation..."),
			});
			dialog.hide(); state.lookup = { dispatch_plan: response.message }; render_lookup(); focus_scanner();
		} }); dialog.onhide = focus_scanner; dialog.show();
	}

	function cancel_dispatch_plan_dialog(plan) {
		const dialog = new frappe.ui.Dialog({ title: __("Cancel Dispatch Plan"), fields: [
			{ fieldname: "warning", fieldtype: "HTML", options: `<div class="alert alert-danger">${__("All active tagged and untagged reservations will be released. The audit records are retained.")}</div>` },
			{ fieldname: "reason", label: __("Cancellation Reason"), fieldtype: "Small Text", reqd: 1 },
		], primary_action_label: __("Cancel and Release Reservations"), primary_action: async (values) => {
			const response = await frappe.call({
				method: "cfg_kanban.services.dispatch_planning.cancel_dispatch_plan",
				args: { dispatch_plan: plan.name, reason: values.reason, event_token: unique_token(),
					operator_session_token: state.token }, freeze: true,
				freeze_message: __("Cancelling Plan and releasing reservations..."),
			});
			dialog.hide(); state.lookup = { dispatch_plan: response.message };
			state.scan_mode = "lookup"; state.dispatch_plan_line = null;
			render_lookup(); update_scanner_state(); focus_scanner();
		} }); dialog.onhide = focus_scanner; dialog.show();
	}

	function render_vehicle_overview(view) {
		const e=frappe.utils.escape_html;
		const quantities=(plan,field)=>Object.entries(plan.quantities_by_uom || {})
			.map(([uom,values])=>`${format_number(values[field] || 0)} ${e(uom)}`).join(" · ");
		const plans=(view.assigned_plans || []).map(plan=>`<div class="frappe-card cfg-logistics-list-row">
			<div><strong>${e(plan.name)} · ${e(plan.business_label)}</strong>
			<small>${e(plan.customer || plan.delivery_route_reference || plan.territory || plan.logistics_route || "-")} · ${e(plan.state)} · ${e(plan.fulfilment_status || "Not Started")}</small>
			<small>${__("Loaded")}: ${quantities(plan,"loaded")} · ${__("Trip / Required")}: ${e(plan.trip_date || plan.required_date || "-")}</small>
			${(plan.stops || []).map(stop=>`<small>${stop.planned_sequence || "—"}. ${e(stop.site_name || stop.customer)} · ${e(stop.customer_address || "")} · ${e(stop.state)}</small>`).join("")}</div>
			<button class="btn btn-default vehicle-open-plan" data-plan="${e(plan.name)}">${__("Open Plan / Route")}</button></div>`).join("") || `<p class="text-muted">${__("No active assigned Dispatch Plans for this operator. Stock below includes earlier loads that remain in this lorry.")}</p>`;
		const upcoming=(view.upcoming_plans || []).map(plan=>`<div class="cfg-logistics-line"><div><strong>${e(plan.name)} · ${e(plan.business_label)}</strong>
			<small>${e(plan.customer || plan.delivery_route_reference || plan.territory || "-")} · ${e(plan.source_warehouse)} · ${e(plan.required_date || plan.trip_date || "-")}</small></div>
			<div><span class="indicator-pill orange">${e(plan.state)}</span><small>${__("Prepared / Requested")}: ${quantities(plan,"reserved")} / ${quantities(plan,"requested")}</small></div></div>`).join("") || `<p class="text-muted">${__("No upcoming preparation for this lorry.")}</p>`;
		const sheets=(view.route_sheets || []).map(sheet=>`<div class="frappe-card p-3 mb-3"><strong>${e(sheet.name)} · ${e(sheet.state)}</strong><p>${e(sheet.scope)} · ${e(sheet.sequence_policy)} · ${e(sheet.verification_policy)}</p>
			${(sheet.stops || []).map((stop,index)=>`<div><strong>${index+1}. ${e(stop.site_name || stop.customer_scan_point)}</strong> · ${e(stop.customer)} · ${e(stop.state)}<small class="d-block">${e(stop.address_display || stop.customer_address || "")} · ${e(stop.instructions || "")} · ${e(stop.dispatch_plan)}</small></div>`).join("")}
			<button class="btn btn-primary vehicle-route-sheet" data-sheet="${e(sheet.name)}">${__("Open Customer Route")}</button> <button class="btn btn-default vehicle-edit-sheet" data-sheet="${e(sheet.name)}">${__("Supervisor Route Controls")}</button></div>`).join("");
		const rows=(view.stock || []).map(row=>`<tr><td><strong>${e(row.item_code)}</strong><br>${e(row.item_name || "")}</td><td>${e(row.batch_no || __("No Batch"))}<br>${e(row.expiry_date || "")}</td>
			<td>${row.erp_qty===null?e(__("Operational stock")):format_number(row.erp_qty)} ${e(row.stock_uom)}${row.identity_variance?`<br><span class="text-danger">${__("Tag quantity exceeds ERP balance; reconcile")}</span>`:""}</td>
			<td>${format_number(row.tag_qty)} ${e(row.stock_uom)}${row.untagged_qty===null?"":`<br>${__("Without tags")}: ${format_number(row.untagged_qty)} ${e(row.stock_uom)}`}</td>
			<td>${(row.tags || []).map(tag=>`${e(tag.physical_scan_code || tag.handling_unit_id)}: ${format_number(tag.current_qty)} ${e(tag.stock_uom)} · ${e(tag.quality_state)}${tag.expiry_date?` · ${__("Expiry")}: ${e(tag.expiry_date)}`:""}${tag.process_certificate_set?` · ${e(tag.process_certificate_set)}`:""}`).join("<br>") || e(__("Untagged ERP stock"))}</td></tr>`).join("");
		return `<section class="cfg-vehicle-overview mt-4"><h4>${__("Current Lorry Stock")}</h4>
			<p class="text-muted">${__("ERP quantities are the current posted balance. Tagged quantities identify part of that balance; they are not extra stock. Loaded quantities below are dispatch history.")}</p>
			${!view.can_view_stock?`<div class="alert alert-warning">${__("Warehouse read permission and the relevant Logistics responsibility are required to view stock.")}</div>`:
			`<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr><th>${__("Item")}</th><th>${__("Batch / Expiry")}</th><th>${__("ERP Balance")}</th><th>${__("Tag Coverage")}</th><th>${__("Tags / Containers")}</th></tr></thead><tbody>${rows || `<tr><td colspan="5">${__("No current stock in the readable Items for this lorry.")}</td></tr>`}</tbody></table></div>`}
			${view.item_rows_restricted?`<p class="text-warning">${__("Some Items are hidden by the terminal user's read permissions.")}</p>`:""}
			<h4>${__("Customer Route Sheets")}</h4>${sheets || `<p>${__("Open Lorry Route Sheet to select its Plan or prepare a combined trip sequence.")}</p>`}
			<h4>${__("Assigned Loads and Customer Stops")}</h4>${plans}
			<h4>${__("Upcoming Dispatch Preparation")}</h4>${upcoming}</section>`;
	}

	function render_warehouse_operations(context) {
		const e = frappe.utils.escape_html;
		const can_override = Boolean(state.operator?.can_override);
		const claimable_plans = (context.claimable_dispatch_plans || []).map((row) => `<div class="frappe-card cfg-logistics-list-row">
			<div><strong>${e(row.name)} · ${e(row.business_label)}</strong>
			<small>${e(row.plan_type)} · ${e(row.customer || row.territory || row.logistics_route || "-")}</small>
			<small>${__("Reserved")}: ${format_number(row.total_reserved_qty)} · ${__("Required/Trip")}: ${e(row.required_date || row.trip_date || "-")}</small></div>
			<div><span class="indicator-pill ${row.priority === "Urgent" ? "red" : "blue"}">${e(row.priority)}</span>
			<button class="btn btn-primary claim-plan-from-lorry" data-plan="${e(row.name)}">${__("Claim This Load")}</button></div>
		</div>`).join("") || `<div class="alert alert-light">${__("No Ready for Vehicle Dispatch Plans can be claimed by this lorry.")}</div>`;
		const receipts = (context.pending_orders || []).map((row) => `<div class="frappe-card cfg-logistics-list-row warehouse-receipt-row">
			<div><strong>${e(row.item_code)}</strong><small>${e(row.supplier)} · ${e(row.purchase_order)}</small>
			<small>${__("Purchase Card")}: ${e(row.card_number || "-")} · ${e(row.purchase_status)}</small></div>
			<div><strong>${format_number(row.outstanding_qty)} ${e(row.purchase_uom)} ${__("outstanding")}</strong>
			${can_override ? `<button class="btn btn-primary warehouse-receive-order" data-cycle="${e(row.cycle)}">${__("Supervisor Select")}</button>` : `<small>${__("Scan the Purchase Kanban card to receive")}</small>`}</div>
		</div>`).join("") || `<div class="alert alert-light">${context.can_receive_supplier ? __("No submitted Purchase Orders are awaiting receipt here.") : __("Supplier Receiving is outside this operator's responsibility.")}</div>`;
		const manifests = (context.manifests || []).map((row) => `<div class="frappe-card cfg-logistics-list-row">
			<div><strong>${e(row.name)}</strong><small>${e(row.manifest_type)} · ${e(row.logistics_route)}</small>
			<small>${e(row.source_warehouse)} → ${e(row.destination_warehouse)}</small></div>
			<div><span class="indicator-pill ${state_colour(row.state)}">${e(row.state)}</span>
			<button class="btn btn-primary warehouse-open-manifest" data-name="${e(row.name)}">${__("Open")}</button></div>
		</div>`).join("") || `<div class="alert alert-light">${__("No authorized open movement Manifests involve this warehouse.")}</div>`;
		const cards = (context.stock_cards || []).map((row) => `<div class="frappe-card cfg-logistics-list-row">
			<div><strong>${e(row.item_code)}</strong><small>${e(row.control_type)} · ${e(row.kanban_name || row.kanban_master)}</small>
			<small>${e(row.source_warehouse || "-")} → ${e(row.destination_warehouse || "-")}</small></div>
			<div><span class="indicator-pill ${state_colour(row.current_state)}">${e(row.current_state)}</span>
			<button class="btn btn-default warehouse-open-card" data-number="${e(row.card_number)}">${__("Open Card")}</button></div>
		</div>`).join("") || `<div class="alert alert-light">${__("No authorized Transfer or Withdrawal cards involve this warehouse.")}</div>`;
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Warehouse Operations Point")}</small>
			<h3>${e(context.location_reference || context.warehouse)}</h3><strong>${e(context.warehouse)} · ${e(context.company || "-")}</strong></div>
			<div>${context.can_adopt_stock ? `<button class="btn btn-primary adopt-existing-stock">${__("Tag Existing ERP Stock")}</button>` : ""}
			<button class="btn btn-default close-lookup">${__("Close")}</button></div></div>
			<div class="alert alert-info mt-3">${__("This permanent card is a read-only warehouse access point. Opening a listed transaction does not modify it until the operator explicitly confirms an action.")}</div>
			${context.vehicle_reference ? `<div class="alert alert-success"><strong>${__("Lorry Warehouse")}: ${e(context.vehicle_reference)}</strong><br>${__("Select only the approved load that this physical vehicle is collecting.")}</div>
			<button class="btn btn-primary view-vehicle-route">${__("Lorry Route Sheet")}</button><button class="btn btn-default edit-vehicle-route">${__("Plan / Approve Route Sequence")}</button><h4>${__("Ready Loads for this Lorry")}</h4><div>${claimable_plans}</div>` : ""}
			${context.vehicle_overview ? render_vehicle_overview(context.vehicle_overview) : ""}
			<h4>${__("Pending Supplier Receipts")}</h4><div class="cfg-supplier-receipts">${receipts}</div>
			<h4 class="mt-4">${__("Open Warehouse Movements")}</h4><div>${manifests}</div>
			<h4 class="mt-4">${__("Transfer and Withdrawal Cards")}</h4><div>${cards}</div>
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".adopt-existing-stock").on("click", () => existing_stock_adoption_dialog(context));
		$lookup.find(".warehouse-open-manifest").on("click", function () { open_manifest($(this).data("name")); });
		$lookup.find(".warehouse-open-card").on("click", function () { lookup_tag($(this).data("number")); });
		$lookup.find(".view-vehicle-route").on("click", () => open_lorry_route("driver",{warehouse:context.warehouse}));
		$lookup.find(".edit-vehicle-route").on("click", () => open_lorry_route("editor",{warehouse:context.warehouse}));
		$lookup.find(".vehicle-route-sheet").on("click", function () { open_lorry_route("driver",{sheet:$(this).data("sheet")}); });
		$lookup.find(".vehicle-edit-sheet").on("click", function () { open_lorry_route("editor",{sheet:$(this).data("sheet")}); });
		$lookup.find(".vehicle-open-plan").on("click", function () { open_dispatch_plan($(this).data("plan")); });
		$lookup.find(".claim-plan-from-lorry").on("click", function () {
			const plan = (context.claimable_dispatch_plans || []).find((row) => row.name === $(this).data("plan"));
			if (plan) claim_dispatch_plan_vehicle(plan, context.location_card);
		});
		$lookup.find(".warehouse-receive-order").on("click", function () {
			const row = (context.pending_orders || []).find((value) => value.cycle === $(this).data("cycle"));
			if (row) supplier_receipt_dialog(row, true);
		});
	}

	function existing_stock_adoption_dialog(warehouse_context) {
		const e = frappe.utils.escape_html;
		let adoption_context = null;
		const dialog = new frappe.ui.Dialog({
			title: __("Tag Existing ERP Stock"), size: "large", fields: [
				{ fieldname: "warning", fieldtype: "HTML", options: `<div class="alert alert-warning">
					<strong>${__("Identity only — no ERP stock movement")}</strong><br>
					${__("This action binds an unused physical tag to stock already posted in ERPNext. It never records new production or creates a Stock Entry.")}
				</div>` },
				{ fieldname: "item_code", label: __("Finished Item"), fieldtype: "Link", options: "Item", reqd: 1,
					get_query: () => ({ filters: { is_stock_item: 1, disabled: 0 } }),
					change: () => refresh_existing_stock_context(dialog, warehouse_context, (value) => { adoption_context = value; }) },
				{ fieldname: "batch_no", label: __("Batch"), fieldtype: "Link", options: "Batch",
					get_query: () => ({ filters: { item: dialog.get_value("item_code") || "" } }),
					change: () => refresh_existing_stock_context(dialog, warehouse_context, (value) => { adoption_context = value; }) },
				{ fieldname: "balance", fieldtype: "HTML", options: `<div class="text-muted">${__("Select an Item to check ERP and tagged balances.")}</div>` },
				{ fieldname: "qty", label: __("Quantity in this Container (Stock UOM)"), fieldtype: "Float", reqd: 1,
					description: __("Enter only the physical quantity carried by this tag. It may be lower than the remaining untagged ERP stock.") },
				{ fieldname: "scan_value", label: __("Unused Preprinted Main Tag"), fieldtype: "Data", reqd: 1 },
				{ fieldname: "camera_tag", label: __("Scan Tag with Camera"), fieldtype: "Button",
					click: () => camera_value((value) => dialog.set_value("scan_value", value)) },
				{ fieldname: "handling_unit_type", label: __("Handling Unit Type"), fieldtype: "Select",
					options: "Pallet\nMesh\nTote\nContainer\nReusable Box\nOther", default: "Container", reqd: 1 },
				{ fieldname: "packed_on", label: __("Packing Timestamp"), fieldtype: "Datetime",
					default: frappe.datetime.now_datetime(), reqd: 1 },
				{ fieldname: "expiry_date", label: __("Expiry Date Snapshot"), fieldtype: "Date" },
				{ fieldname: "serial_numbers", label: __("Serial Numbers (one per line)"), fieldtype: "Small Text",
					description: __("Required only for a serial-controlled Item; the count must equal the tag quantity.") },
				{ fieldname: "adoption_reason", label: __("Why was this existing stock not already tagged?"),
					fieldtype: "Small Text", reqd: 1 },
				...(warehouse_context.can_allocate_adopted_stock ? [
					{ fieldname: "kanban_cycle", label: __("Optional Eligible Kanban Cycle"), fieldtype: "Select",
						options: "", description: __("Supervisor-only. Reserves this complete tag but does not report production or close the Cycle.") },
					{ fieldname: "allocation_reason", label: __("Cycle Allocation Reason"), fieldtype: "Small Text",
						depends_on: "kanban_cycle", mandatory_depends_on: "kanban_cycle" },
				] : []),
				{ fieldname: "confirmed", label: __("I physically checked the Item, Batch, tag, quantity and Warehouse"),
					fieldtype: "Check", reqd: 1 },
			],
			primary_action_label: __("Adopt Existing Stock Tag"),
			primary_action: async (values) => {
				adoption_context = await refresh_existing_stock_context(
					dialog, warehouse_context, null, { preserve_quantity: true, show_error: true }
				);
				if (!adoption_context) return;
				if (adoption_context.batch_required && !values.batch_no) {
					return frappe.msgprint(__("Select the exact Batch before confirming this tag."));
				}
				if (!(values.qty > 0)) {
					return frappe.msgprint(__("Enter the positive physical quantity in this container."));
				}
				if (values.qty > adoption_context.untagged_qty) {
					return frappe.msgprint(__("This container quantity exceeds the verified untagged ERP stock of {0} {1}.", [
						format_number(adoption_context.untagged_qty), adoption_context.stock_uom,
					]));
				}
				const cycle = values.kanban_cycle ? String(values.kanban_cycle).split(" :: ")[0] : null;
				const response = await frappe.call({
					method: "cfg_kanban.services.stock_adoption.adopt_existing_stock",
					args: { warehouse: warehouse_context.warehouse, item_code: values.item_code,
						batch_no: values.batch_no, qty: values.qty, scan_value: values.scan_value,
						handling_unit_type: values.handling_unit_type, packed_on: values.packed_on,
						expiry_date: values.expiry_date, serial_numbers: values.serial_numbers,
						adoption_reason: values.adoption_reason, kanban_cycle: cycle,
						allocation_reason: values.allocation_reason, event_token: unique_token(),
						operator_session_token: state.token },
					freeze: true, freeze_message: __("Verifying ERP stock and activating physical tag..."),
				});
				dialog.hide();
				const result = response.message || {};
				frappe.msgprint({ title: __("Existing Stock Tagged"), indicator: "green",
					message: __("Tag {0} now represents {1} {2} of existing ERP stock.{3}", [
						e(result.visible_tag_code), format_number(result.adopted_qty), e(result.stock_uom),
						result.kanban_cycle ? ` ${__("Reserved for Cycle")}: ${e(result.kanban_cycle)}.` : "",
					]) });
				await refresh_list(); focus_scanner();
			},
		});
		dialog.show();
	}

	async function refresh_existing_stock_context(dialog, warehouse_context, callback, options = {}) {
		const item_code = dialog.get_value("item_code");
		if (!item_code) {
			if (callback) callback(null);
			return null;
		}
		if (callback) callback(null);
		dialog.get_field("balance").$wrapper.html(`<div class="text-muted">${__("Checking live ERP and tagged balances...")}</div>`);
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.stock_adoption.get_existing_stock_adoption_context",
				args: { warehouse: warehouse_context.warehouse, item_code,
					batch_no: dialog.get_value("batch_no"), operator_session_token: state.token },
			});
			const context = response.message || {};
			if (callback) callback(context);
			const e = frappe.utils.escape_html;
			const field = dialog.get_field("balance");
			field.$wrapper.html(context.batch_required && !context.batch_no ?
				`<div class="alert alert-warning">${__("Select the exact Batch before entering a quantity.")}</div>` :
				`<div class="alert ${context.tagged_excess_qty ? "alert-danger" : "alert-info"}">
					${__("ERP Actual Stock")}: <strong>${format_number(context.erp_qty)} ${e(context.stock_uom)}</strong><br>
					${__("Already Active under Tags")}: <strong>${format_number(context.active_tagged_qty)} ${e(context.stock_uom)}</strong><br>
					${__("Available for New Tagging")}: <strong>${format_number(context.untagged_qty)} ${e(context.stock_uom)}</strong>
					${context.tagged_excess_qty ? `<br><strong>${__("Stop: active tags exceed ERP stock by {0}.", [format_number(context.tagged_excess_qty)])}</strong>` : ""}
				</div>`);
			if (dialog.get_field("serial_numbers")) dialog.set_df_property("serial_numbers", "hidden", !context.serial_controlled);
			if (dialog.get_field("kanban_cycle")) {
				const options = [""].concat((context.eligible_cycles || []).map((row) =>
					`${row.name} :: ${row.remaining_qty} ${row.stock_uom} ${__("remaining")} :: ${row.status}`));
				dialog.set_df_property("kanban_cycle", "options", options.join("\n"));
				dialog.get_field("kanban_cycle").refresh();
			}
			return context;
		} catch (error) {
			if (callback) callback(null);
			const message = server_error_message(error, __("ERP stock balance could not be verified."));
			dialog.get_field("balance").$wrapper.html(`<div class="alert alert-danger">${frappe.utils.escape_html(message)}</div>`);
			if (options.show_error) frappe.msgprint(message);
			return null;
		}
	}

	function supplier_receipt_dialog(row, override) {
		const e = frappe.utils.escape_html;
		const operator_token = state.token;
		const event_token = unique_token();
		let busy = false;
		const dialog = new frappe.ui.Dialog({
			title: __("Receive Supplier Delivery"), size: "large", fields: [
				{ fieldname: "summary", fieldtype: "HTML", options: `<div class="alert alert-info">
					<strong>${e(row.item_code)}</strong> · ${e(row.purchase_order)} · ${e(row.supplier)}<br>
					${__("Outstanding")}: ${format_number(row.outstanding_qty)} ${e(row.purchase_uom)}
					(${format_number(row.outstanding_stock_qty)} ${e(row.stock_uom)})<br>
					${__("Receiving Warehouse")}: ${e(row.warehouse)}${override ? `<br><strong>${__("Supervisor cardless selection")}</strong>` : ""}
				</div>` },
				{ fieldname: "supplier_delivery_note", label: __("Supplier Delivery Note"), fieldtype: "Data" },
				{ fieldname: "delivered_qty", label: __("Delivered Qty ({0})", [row.purchase_uom]), fieldtype: "Float", reqd: 1, default: row.outstanding_qty },
				{ fieldname: "accepted_qty", label: __("Accepted Qty ({0})", [row.purchase_uom]), fieldtype: "Float", reqd: 1, default: row.outstanding_qty },
				{ fieldname: "rejected_qty", label: __("Rejected Qty ({0})", [row.purchase_uom]), fieldtype: "Float", default: 0 },
				...(override ? [{ fieldname: "override_reason", label: __("Why is the original Purchase Kanban card unavailable?"), fieldtype: "Small Text", reqd: 1 }] : []),
				{ fieldname: "confirmation", label: __("I checked the supplier, item, warehouse and physical quantities"), fieldtype: "Check", reqd: 1 },
				{ fieldname: "receipt_status", fieldtype: "HTML" },
			],
			primary_action_label: __("Confirm Supplier Receipt"),
			primary_action: async (values) => {
				if (busy) return;
				if (state.token !== operator_token || !is_current_panel()) {
					return scanner_error(__("Operator changed. Reopen the supplier receipt."));
				}
				busy = true;
				dialog.get_primary_btn().prop("disabled", true);
				try {
					const response = await frappe.call({
						method: "cfg_kanban.api.logistics.receive_supplier_purchase",
						args: { cycle_name: row.cycle, delivered_qty: values.delivered_qty,
							accepted_qty: values.accepted_qty, rejected_qty: values.rejected_qty,
							supplier_delivery_note: values.supplier_delivery_note,
							cardless_override: override ? 1 : 0, override_reason: values.override_reason,
							receipt_basis: row.receipt_basis,
							event_token, operator_session_token: operator_token },
						freeze: true, freeze_message: __("Creating controlled Purchase Receipt..."),
					});
					const result = await wait_supplier_receipt(response.message || {}, operator_token, message =>
						dialog.get_field("receipt_status").$wrapper.text(message));
					if (state.token !== operator_token || !is_current_panel() || !dialog.$wrapper.is(":visible")) return;
					dialog.hide();
					if (result.docstatus === 1) {
						if ((result.rejected_qty || 0) > 0) {
							frappe.show_alert({ message: __("Purchase Receipt submitted with {0} rejected. Keep it in the configured Rejected Warehouse; supervisor disposition is now open.", [result.rejected_qty]), indicator: "orange" }, 12);
						} else {
							frappe.show_alert({ message: __("Purchase Receipt submitted"), indicator: "green" }, 8);
						}
						open_supplier_tagging(result.purchase_receipt);
					} else {
						const mirrored = response.message?._cfg_supplier_receipt_bridge;
						frappe.msgprint({ title: __("ERP Completion Required"), indicator: "orange",
							message: __("Draft Purchase Receipt {0} was created. An authorised ERP user must complete its Batch, Serial, Quality Inspection, or approval requirements before stock and physical tags are released.", [result.purchase_receipt]),
							...(mirrored ? {} : {primary_action: { label: __("Open Purchase Receipt"), action: () => frappe.set_route("Form", "Purchase Receipt", result.purchase_receipt) }}) });
					}
					state.lookup = null; render_lookup(); focus_scanner();
				} catch (error) {
					dialog.get_field("receipt_status").$wrapper.text(
						server_error_message(error, error.message || __("Supplier receipt could not be confirmed.")));
				} finally {
					busy = false;
					dialog.get_primary_btn().prop("disabled", false);
				}
			},
		});
		dialog.show();
	}

	async function wait_supplier_receipt(value, token, show_status) {
		if (!value._cfg_supplier_receipt_bridge) return value;
		const job_name = value.job_name;
		for (let attempt = 0; attempt < 35; attempt++) {
			if (state.token !== token || !is_current_panel()) {
				throw new Error(__("Operator or panel changed. Review the existing supplier receipt request."));
			}
			if (value.state === "Completed" && value.value) return value.value;
			if (value.state === "Failed") {
				throw new Error(value.message + " " + __("Reopen the receiving order before trying again."));
			}
			show_status(__("Supplier receipt request {0}: {1}", [job_name, value.state]));
			await new Promise(resolve => setTimeout(resolve, attempt < 5 ? 250 : 1000));
			const response = await frappe.call({method: "cfg_kanban.services.supplier_receiving_bridge.result",
				args: {job_name, operator_session_token: token}});
			value = response.message;
		}
		throw new Error(__("Supplier receipt {0} is still pending. Confirm again here to read the same request.", [job_name]));
	}

	async function open_supplier_tagging(purchase_receipt) {
		const response = await frappe.call({
			method: "cfg_kanban.api.receiving.get_purchase_receipt_trace_plan",
			args: { purchase_receipt, operator_session_token: state.token },
		});
		const plan = response.message || {}; const rows = (plan.rows || []).filter((row) => row.tagging_ready);
		if (!rows.length) return frappe.msgprint({ title: __("Receipt Completed"), indicator: "green",
			message: __("ERP stock is received. No receipt row is currently ready or required for physical tag activation.") });
		const options = rows.map((row) => `${row.row_name} :: ${row.item_code} :: ${row.remaining_stock_qty} ${row.stock_uom}`);
		const dialog = new frappe.ui.Dialog({ title: __("Activate Received Stock Tag"), fields: [
			{ fieldname: "item_row", label: __("Receipt Item"), fieldtype: "Select", options: options.join("\n"), reqd: 1, default: options[0] },
			{ fieldname: "qty", label: __("Quantity in Stock UOM"), fieldtype: "Float", reqd: 1, default: rows[0].remaining_stock_qty },
			{ fieldname: "scan_value", label: __("Preprinted Main Tag"), fieldtype: "Data", reqd: 1 },
			{ fieldname: "camera_tag", label: __("Scan Tag with Camera"), fieldtype: "Button",
				click: () => camera_value((value) => dialog.set_value("scan_value", value)) },
			{ fieldname: "handling_unit_type", label: __("Handling Unit Type"), fieldtype: "Select", options: "Pallet\nMesh\nTote\nContainer\nReusable Box\nOther", default: "Container", reqd: 1 },
			{ fieldname: "confirmed", label: __("I checked the receipt row, tag and physical quantity"), fieldtype: "Check", reqd: 1 },
		], primary_action_label: __("Activate Tag"), primary_action: async (values) => {
			const item_row = String(values.item_row).split(" :: ")[0];
			await frappe.call({ method: "cfg_kanban.api.receiving.activate_purchase_receipt_tag", args: {
				purchase_receipt, item_row, scan_value: values.scan_value, qty: values.qty,
				handling_unit_type: values.handling_unit_type, operator_session_token: state.token,
			}, freeze: true, freeze_message: __("Activating received-material tag...") });
			dialog.hide(); frappe.show_alert({ message: __("Received-material tag activated"), indicator: "green" }, 8);
			open_supplier_tagging(purchase_receipt);
		} });
		dialog.show();
	}

	async function open_stock_retagging_dialog(mode) {
		if (!state.lookup?.handling_unit || !state.lookup.can_retag) return;
		const unit = state.lookup.handling_unit;
		const is_new_main = mode === "split";
		const is_child = mode === "child";
		const is_split = is_new_main || is_child;
		const plan_method = is_child ?
			"cfg_kanban.services.tag_to_tag_transfer.get_child_tag_split_plan" :
			(is_new_main ?
				"cfg_kanban.services.tag_to_tag_transfer.get_stock_tag_split_plan" :
				"cfg_kanban.services.tag_to_tag_transfer.get_tag_to_tag_transfer_plan");
		const response = await frappe.call({
			method: plan_method,
			args: { source_handling_unit: unit.name, operator_session_token: state.token },
		});
		const plan = response.message || {};
		const allowed = is_split ? plan.can_split : plan.can_transfer;
		if (!allowed) {
			frappe.msgprint({ title: is_split ? __("Stock Tag Split Not Available") : __("Tag Transfer Not Available"),
				message: plan.blocked_reason, indicator: "orange" });
			return;
		}
		const event_token = unique_token();
		const e = frappe.utils.escape_html;
		const child_codes = (plan.unused_child_tags || []).map((row) => row.visible_code);
		const dialog = new frappe.ui.Dialog({
			title: is_child ? __("Split Quantity to Detachable Child") :
				(is_new_main ? __("Split Quantity to New Main Tag") : __("Move Quantity to Active Tag")),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML", options: `<div class="alert alert-info">
					<strong>${e(plan.source_tag)}</strong> · ${e(plan.item_code)} · ${format_number(plan.available_qty)} ${e(plan.stock_uom)}<br>
					${e(plan.company)} · ${e(plan.warehouse)}<br><small>${is_child ?
						__("Destination must be one unused detachable child from this main Tag Family: {0}", [child_codes.join(", ")]) :
						(is_new_main ? __("Destination must be a new unused main Stock Tag.") :
						__("Destination must be an active tag with matching stock and process context."))}</small></div>` },
				{ fieldname: "qty", label: __("Quantity Moving"), fieldtype: "Float", reqd: 1 },
				{ fieldname: "reason", label: __("Physical Movement Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "destination_scan_value", label: is_child ? __("Unused Detachable Child Tag") :
					(is_new_main ? __("New Unused Main Tag") : __("Active Destination Tag")),
					fieldtype: "Data", reqd: 1 },
				{ fieldname: "camera_destination", label: __("Scan Destination with Camera"), fieldtype: "Button",
					click: () => camera_value((value) => dialog.set_value("destination_scan_value", value)) },
			],
			primary_action_label: __("Review Retagging"),
			primary_action: (values) => stock_retagging_review(
				dialog, plan, values, event_token, mode
			),
		});
		dialog.show();
	}

	function stock_retagging_review(source_dialog, plan, values, event_token, mode) {
		const e = frappe.utils.escape_html;
		const is_child = mode === "child";
		const is_split = mode === "split" || is_child;
		let review;
		review = new frappe.ui.Dialog({
			title: __("Confirm Physical Stock Retagging"),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML", options: `<div class="alert alert-warning">
					${__("Action")}: <strong>${is_child ? __("Split to detachable child") :
						(is_split ? __("Split to new main tag") : __("Move to active tag"))}</strong><br>
					${__("Source")}: <strong>${e(plan.source_tag)}</strong><br>
					${__("Destination")}: <strong>${e(values.destination_scan_value)}</strong><br>
					${__("Quantity")}: <strong>${format_number(values.qty)} ${e(plan.stock_uom)}</strong><br>
					${__("Warehouse")}: ${e(plan.warehouse)}<br>${__("Reason")}: ${e(values.reason)}
				</div>` },
				{ fieldname: "confirmed", label: __("I physically checked both tags and the moved quantity"),
					fieldtype: "Check", reqd: 1, change: () => {
						if (review.get_value("confirmed")) review.enable_primary_action();
						else review.disable_primary_action();
					} },
			],
			primary_action_label: __("Confirm Retagging"),
			primary_action: async () => {
				review.disable_primary_action();
				try {
					const method = is_child ?
						"cfg_kanban.services.tag_to_tag_transfer.split_to_unused_child_tag" :
						(is_split ? "cfg_kanban.services.tag_to_tag_transfer.split_to_unused_tag" :
							"cfg_kanban.services.tag_to_tag_transfer.transfer_between_active_tags");
					const response = await frappe.call({ method, args: {
						source_handling_unit: plan.source_handling_unit,
						destination_scan_value: values.destination_scan_value,
						qty: values.qty,
						reason: values.reason,
						event_token,
						operator_session_token: state.token,
					}, freeze: true, freeze_message: __("Posting balanced retagging ledger...") });
					review.hide(); source_dialog.hide();
					const result = response.message || {};
					frappe.show_alert({ message: __("Source {0}: {1}; destination {2}: {3} {4}", [
						result.source.visible_code, format_number(result.source.current_qty),
						result.destination.visible_code, format_number(result.destination.current_qty),
						result.stock_uom,
					]), indicator: result.idempotent_replay ? "blue" : "green" }, 10);
					await lookup_tag(plan.source_tag);
				} finally {
					review.enable_primary_action();
				}
			},
		});
		review.show();
		review.disable_primary_action();
	}

	function render_customer_site(site) {
		const e = frappe.utils.escape_html;
		const warehouses = site.vehicle_warehouses || [];
		const routes=(site.open_route_plans || []).map(plan=>`<div class="cfg-logistics-list-row"><div><strong>${e(plan.name)} · ${e(plan.business_label || "")}</strong><small>${e(plan.vehicle_reference || plan.vehicle_warehouse)} · ${e(plan.stop_sequence_policy)}</small></div><button class="btn btn-primary start-site-route-visit" data-plan="${e(plan.name)}">${__("Open Route Visit")}</button></div>`).join("");
		const prepared = [...(site.prepared_dispatch_plans || []),...(site.warehouse_dispatch_plans || [])].map((plan) => `<div class="cfg-logistics-list-row"><div><strong>${e(plan.name)} · ${e(plan.business_label || "")}</strong><small>${e(plan.fulfilment_mode || "Vehicle Delivery")} · ${e(plan.vehicle_reference || plan.vehicle_warehouse || plan.source_warehouse)} · ${e(plan.fulfilment_status || __("Not Started"))}</small></div><button class="btn btn-success start-site-prepared-delivery" data-plan="${e(plan.name)}">${plan.delivery_session ? __("Resume Prepared Delivery") : __("Start Prepared Delivery")}</button></div>`).join("");
		const start_action = site.can_start_delivery && warehouses.length ?
			`<button class="btn btn-primary start-delivery">${__("Start Customer Delivery")}</button>` : "";
		const return_action = site.can_start_return ?
			`<button class="btn btn-warning start-qc-return">${__("Customer Return for QC")}</button>` : "";
		const warning = !site.can_start_delivery ?
			__("The active operator is not assigned to Customer Delivery.") :
			(!warehouses.length && !(site.warehouse_dispatch_plans || []).length ? __("No active Vehicle Warehouse is configured for ad-hoc lorry delivery. Prepared warehouse delivery and pickup use their own source Warehouse.") : "");
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Customer Site identified")}</small>
				<h3>${e(site.site_name)}</h3><strong>${e(site.site_code)}</strong></div>
				<div>${start_action}${return_action}<button class="btn btn-default close-lookup">${__("Close")}</button></div></div>
			<div class="cfg-logistics-tag-grid">
				<div><small>${__("Selling Company")}</small><strong>${e(site.selling_company)}</strong></div>
				<div><small>${__("Customer")}</small><strong>${e(site.customer)}</strong></div>
				<div><small>${__("Delivery Address")}</small><strong>${e(site.customer_address)}</strong></div>
				<div><small>${__("Route")}</small><strong>${e(site.route_reference || __("Not assigned"))}</strong></div>
				<div><small>${__("Proof Policy")}</small><strong>${e(site.proof_policy)}</strong></div>
				<div><small>${__("Available Vehicle Warehouses")}</small><strong>${warehouses.length}</strong></div>
			</div>
			${prepared ? `<h4>${__("Prepared Customer Loads")}</h4>${prepared}` : ""}
			${routes ? `<h4>${__("Open Route Loads")}</h4>${routes}` : ""}
			${warning ? `<div class="alert alert-warning mt-3 mb-0">${e(warning)}</div>` :
				`<div class="alert alert-info mt-3 mb-0">${__("Customer, address, Company, price policy and proof policy will be locked into the new Delivery Session.")}</div>`}
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".start-site-route-visit").on("click",function(){open_route_action("visit",$(this).data("plan"),site.site_code);});
		$lookup.find(".start-site-prepared-delivery").on("click", function () {
			const plan=(site.prepared_dispatch_plans || []).find(row=>row.name===$(this).data("plan"));
			if(plan?.delivery_session) open_delivery_session(plan.delivery_session);
			else if(plan) open_prepared_delivery(plan.name,site.site_code);
		});
		$lookup.find(".start-delivery").on("click", () => start_delivery_dialog(site));
		$lookup.find(".start-qc-return").on("click", () => open_qc_return_intake(site));
	}

	async function open_qc_return_intake(site) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_returns.get_return_intake_context",
			args: { customer_scan: site.site_code, operator_session_token: state.token },
		});
		const context = response.message;
		const dialog = new frappe.ui.Dialog({
			title: __("Temporary Return Note: {0}", [context.site_name]), size: "extra-large",
			fields: [
				{ fieldname: "warning", fieldtype: "HTML", options: `<div class="alert alert-warning"><strong>${__("NOT A TAX CREDIT NOTE OR E-INVOICE")}</strong><br>${__("This note records physical return custody for QC only. It does not add available stock or approve customer credit.")}</div>` },
				{ fieldname: "customer_return_reason", label: __("Customer Return Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "customer_acknowledgement_name", label: __("Customer Representative (Optional)"), fieldtype: "Data",
					description: __("Record the name of the customer representative acknowledging physical handover. This is not credit approval.") },
				{ fieldname: "inspection_location", label: __("Inspection Custody Location"), fieldtype: "Data", read_only: 1, default: context.inspection_location },
				{ fieldname: "lines", label: __("Physical Items Received from Customer"), fieldtype: "Table",
					cannot_add_rows: false, cannot_delete_rows: false, in_place_edit: true,
					fields: [
						{ fieldname: "original_visible_code", label: __("Stock Tag / Reference"), fieldtype: "Data", in_list_view: 1, columns: 2 },
						{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item", reqd: 1, in_list_view: 1, columns: 2 },
						{ fieldname: "batch_no", label: __("Batch"), fieldtype: "Link", options: "Batch", in_list_view: 1, columns: 2 },
						{ fieldname: "expiry_date", label: __("Expiry"), fieldtype: "Date", in_list_view: 1, columns: 1 },
						{ fieldname: "claimed_qty", label: __("Physical Qty"), fieldtype: "Float", reqd: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "condition", label: __("Reported Condition"), fieldtype: "Select", options: "Unknown\nGood / Unwanted\nDamaged\nExpired\nPest or Contamination\nCustomer Handling Damage\nWrong Item or Quantity\nOther", default: "Unknown", in_list_view: 1, columns: 2 },
						{ fieldname: "details", label: __("Details"), fieldtype: "Small Text", in_list_view: 1, columns: 2 },
					] },
			],
			primary_action_label: __("Issue Temporary Return Note"),
			primary_action: async (values) => {
				const rows = values.lines || dialog.fields_dict.lines.df.data || [];
				if (!rows.length) return frappe.msgprint(__("Add at least one returned Item."));
				const created = await frappe.call({
					method: "cfg_kanban.services.customer_returns.create_qc_return_case",
					args: { customer_scan: site.site_code, customer_return_reason: values.customer_return_reason,
						customer_acknowledgement_name: values.customer_acknowledgement_name,
						lines: JSON.stringify(rows), event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Issuing controlled Temporary Return Note..."),
				});
				dialog.hide(); state.lookup = { return_case: created.message };
				render_lookup(); await refresh_list();
			},
		});
		dialog.show();
	}

	function start_delivery_dialog(site) {
		const options = (site.vehicle_warehouses || []).map((row) =>
			`${row.name} :: ${row.vehicle_reference}`).join("\n");
		if (!options) return frappe.msgprint(__("No Vehicle Warehouse is configured for this Company."));
		const dialog = new frappe.ui.Dialog({
			title: __("Start Delivery: {0}", [site.site_name]),
			fields: [
				{ fieldname: "site", label: __("Customer Site"), fieldtype: "Data", read_only: 1,
					default: `${site.site_code} · ${site.customer} · ${site.customer_address}` },
				{ fieldname: "vehicle_warehouse", label: __("Selling-company Lorry Warehouse"),
					fieldtype: "Select", options, reqd: 1,
					description: __("Choose the logical Warehouse for the physical lorry currently carrying this Company's stock.") },
			],
			primary_action_label: __("Lock Customer and Vehicle"),
			primary_action: async (values) => {
				const source_warehouse = String(values.vehicle_warehouse || "").split(" :: ")[0];
				const response = await frappe.call({
					method: "cfg_kanban.services.customer_delivery.start_delivery_session",
					args: { customer_scan: site.site_code, source_warehouse,
						event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Starting Customer Delivery Session..."),
				});
				dialog.hide();
				state.lookup = { delivery_session: response.message };
				render_lookup(); await refresh_list(); focus_scanner();
			},
		});
		dialog.show();
	}

	function render_delivery_session(delivery) {
		const e = frappe.utils.escape_html;
		const allocations = delivery.allocations || [];
		const active_allocations = allocations.filter((row) => ["Reserved", "Delivery Pending"].includes(row.state));
		const active_qty = active_allocations.reduce((total, row) => total + Number(row.allocated_qty || 0), 0);
		const rendered_containers = new Set();
		const allocation_rows = allocations.map((row) => {
			const release_group = row.container_visible_code || row.name;
			const show_release = !rendered_containers.has(release_group);
			rendered_containers.add(release_group);
			return `<div class="cfg-logistics-line">
			<div><strong>${e(row.visible_code)}</strong><small>${e(row.item_code)} · ${e(row.batch_no || __("No Batch"))}
				${row.container_visible_code ? ` · ${__("Container")}: ${e(row.container_visible_code)}` : ""}</small></div>
			<div><strong>${format_number(row.allocated_qty)} ${e(row.stock_uom)}</strong><small>${e(row.state)}</small></div>
			${show_release && ["Reserved", "Delivery Pending"].includes(row.state) && !row.delivery_note ? `<button class="btn btn-xs btn-danger release-allocation" data-name="${e(row.name)}">${row.container_visible_code ? __("Release Container") : __("Release")}</button>` : ""}
		</div>`;
		}).join("");
		let mode_notice = `<div class="alert alert-info mt-3"><strong>${__("Customer stock reservation")}</strong> · ${__("Start allocation scanning, then scan a complete Stock Tag or reusable container in this lorry Warehouse.")}</div>`;
		if (delivery.route_stop) mode_notice = `<div class="alert alert-info mt-3"><strong>${__("Open Route Stop")}: ${e(delivery.route_stop)} · ${e(delivery.dispatch_plan)}</strong><br>${__("Add the quantity for this customer from prepared route stock or unassigned lorry stock. Confirm allocations, create the Delivery Note, and complete proof before the next visit.")}</div>`;
		else if (["Direct Warehouse Delivery","Customer Pickup"].includes(delivery.fulfilment_mode)) mode_notice = `<div class="alert alert-info mt-3"><strong>${e(delivery.fulfilment_mode)} · ${e(delivery.dispatch_plan)}</strong><br>${__("Exact prepared reservations are held by this Delivery Session. Confirm allocations and create the Delivery Note. Pickup remains open until its configured attended acknowledgement is submitted. To change quantities before ERP creation, release all allocations and cancel the empty Session, then prepare the Plan again.")}</div>`;
		else if (delivery.dispatch_plan) mode_notice = `<div class="alert alert-info mt-3"><strong>${__("Prepared Dispatch Plan")}: ${e(delivery.dispatch_plan)}</strong><br>${__("Tagged and untagged quantities come from the exact loaded Plan. Confirm the allocation, create the Delivery Note, then complete proof. To restart before ERP creation, release every allocation and cancel the empty Session. Partial/replacement delivery requires reconciliation.")}</div>`;
		if (state.scan_mode === "delivery") mode_notice = `<div class="alert alert-warning mt-3"><strong>${__("CUSTOMER ALLOCATION SCANNING ARMED")}</strong> · ${e(delivery.name)} · ${__("Scanned stock will be reserved for this customer.")}</div>`;
		const can_scan = !delivery.dispatch_plan && ["Customer Identified", "Allocating Stock"].includes(delivery.state);
		const delivery_note = delivery.delivery_note ? `<div class="alert ${delivery.delivery_note_status?.docstatus === 1 ? "alert-success" : delivery.delivery_note_status?.docstatus === 2 ? "alert-danger" : "alert-warning"} mt-3 mb-0">
			<strong>${__("ERPNext Delivery Note")}: ${e(delivery.delivery_note)}</strong> · ${e(delivery.delivery_note_status?.status || __("Unknown"))}
			<button class="btn btn-xs btn-default ml-2 open-customer-dn">${__("Open Delivery Note")}</button></div>` : "";
		const delivery_action = ["Awaiting Confirmation", "Exception"].includes(delivery.state) ?
			`<button class="btn btn-success prepare-customer-dn">${delivery.delivery_note_status?.docstatus === 2 ? __("Create Amended Delivery Note") : __("Create Delivery Note")}</button>` : "";
		const proof_action = delivery.state === "Delivered" ?
			`<button class="btn btn-success capture-delivery-proof">${delivery.fulfilment_mode === "Customer Pickup" ? __("Acknowledge Pickup") : __("Capture / Close Delivery")}</button>` : "";
		const return_action = ["Delivered", "Closed", "Invoiced"].includes(delivery.state) ?
			`<button class="btn btn-warning start-customer-return">${__("Correct Wrong Delivery Note")}</button>` : "";
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Active Customer Delivery")}</small>
				<h3>${e(delivery.site_name)}</h3><strong>${e(delivery.name)} · ${e(delivery.state)}</strong></div>
				<div>${delivery.state === "Customer Identified" && !active_allocations.length ? `<button class="btn btn-danger cancel-delivery">${__("Cancel Empty Session")}</button>` : ""}
				<button class="btn btn-default close-lookup">${__("Close")}</button></div></div>
			<div class="cfg-logistics-tag-grid">
				<div><small>${__("Customer")}</small><strong>${e(delivery.customer)}</strong></div>
				<div><small>${__("Delivery Address")}</small><strong>${e(delivery.customer_address)}</strong></div>
				<div><small>${__("Selling Company")}</small><strong>${e(delivery.selling_company)}</strong></div>
				<div><small>${__("Fulfilment Mode")}</small><strong>${e(delivery.fulfilment_mode || "Vehicle Delivery")} ${e(delivery.vehicle_reference || "")}</strong></div>
				<div><small>${__("Source Warehouse")}</small><strong>${e(delivery.source_warehouse)}</strong></div>
				<div><small>${__("Proof Policy")}</small><strong>${e(delivery.proof_policy)}</strong></div>
				<div><small>${__("Delivery Note Policy")}</small><strong>${delivery.auto_submit_delivery_note ? __("Auto-submit") : __("Keep Draft for ERP review")}</strong></div>
			</div>
			${mode_notice}
			<div class="cfg-logistics-receipt-progress"><strong>${__("Reserved for this customer")}: ${format_number(active_qty)}</strong>
				<span>${active_allocations.length} ${__("active stock allocation(s)")}</span></div>
			<div class="cfg-logistics-lines">${allocation_rows || `<div class="text-muted p-3">${__("No stock allocated yet")}</div>`}</div>
			<div class="cfg-logistics-actions">
				${delivery.route_stop && ["Customer Identified","Allocating Stock"].includes(delivery.state) ? `<button class="btn btn-primary allocate-route-stock">${__("Add Route Stock")}</button>` : ""}
				${can_scan ? (state.scan_mode === "delivery" ? `<button class="btn btn-warning stop-delivery-scan">${__("Stop Allocation Scanning")}</button>` : `<button class="btn btn-primary arm-delivery">${__("Start Allocation Scanning")}</button>`) : ""}
				${delivery.state === "Allocating Stock" && active_allocations.length && state.scan_mode !== "delivery" ? `<button class="btn btn-success confirm-allocations">${__("Confirm Customer Allocation")}</button>` : ""}
				${delivery.product_verification?.required && ["Allocating Stock","Awaiting Confirmation","ERP Document Pending"].includes(delivery.state) ? `<button class="btn ${delivery.product_verification.ready ? "btn-success" : "btn-warning"} verify-delivery-goods">${delivery.product_verification.ready ? __("Product Checks Complete") : __("Verify Delivery Goods")}</button>` : ""}
				${delivery_action}
				${proof_action}
				${return_action}
			</div>
			${delivery.state === "Awaiting Confirmation" ? `<div class="alert alert-success mt-3 mb-0">${__("Allocation confirmed. Stock remains reserved until the ERPNext Delivery Note is submitted.")}</div>` : ""}
			${delivery.state === "ERP Document Pending" ? `<div class="alert alert-warning mt-3 mb-0">${__("The Delivery Note is Draft. An authorized ERPNext user must review and submit it; only submission posts Kanban delivery quantities.")}</div>` : ""}
			${delivery.state === "Delivered" ? `<div class="alert alert-warning mt-3 mb-0">${__("ERPNext confirmed the stock delivery. Record the customer proof required by this site before closing the session.")}</div>` : ""}
			${delivery.state === "Closed" ? `<div class="alert alert-success mt-3 mb-0">${__("Delivery closed")} · ${e(delivery.proof_disposition || __("No Proof Recorded"))}${delivery.delivery_proof ? ` · <button class="btn btn-xs btn-default open-delivery-proof">${__("Open Proof")}</button>` : ""}</div>` : ""}
			${delivery.exception ? `<div class="alert alert-danger mt-3 mb-0"><strong>${__("Supervisor attention required")}</strong> · ${e(delivery.exception)}</div>` : ""}
			${delivery_note}
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.scan_mode = "lookup"; state.lookup = null; render_lookup(); update_scanner_state(); focus_scanner(); });
		$lookup.find(".allocate-route-stock").on("click",()=>open_route_action("stock"));
		$lookup.find(".arm-delivery").on("click", () => { state.scan_mode = "delivery"; render_delivery_session(delivery); update_scanner_state(); focus_scanner(); });
		$lookup.find(".stop-delivery-scan").on("click", () => { state.scan_mode = "lookup"; render_delivery_session(delivery); update_scanner_state(); focus_scanner(); });
		$lookup.find(".release-allocation").on("click", function () { release_delivery_allocation($(this).data("name")); });
		$lookup.find(".verify-delivery-goods").on("click", () => verify_delivery_goods(delivery));
		$lookup.find(".confirm-allocations").on("click", () => confirm_delivery_allocations(delivery));
		$lookup.find(".prepare-customer-dn").on("click", () => prepare_customer_delivery_note(delivery));
		$lookup.find(".capture-delivery-proof").on("click", () => open_delivery_proof(delivery));
		$lookup.find(".start-customer-return").on("click", () => open_customer_return(delivery));
		$lookup.find(".open-delivery-proof").on("click", () => frappe.set_route("Form", "CFG Kanban Delivery Proof", delivery.delivery_proof));
		$lookup.find(".open-customer-dn").on("click", () => frappe.set_route("Form", "Delivery Note", delivery.delivery_note));
		$lookup.find(".cancel-delivery").on("click", () => frappe.prompt([
			{ fieldname: "reason", label: __("Cancellation Reason"), fieldtype: "Small Text", reqd: 1 },
		], async (values) => {
			const response = await frappe.call({
				method: "cfg_kanban.services.customer_delivery.cancel_delivery_session",
				args: { delivery_session: delivery.name, reason: values.reason,
					event_token: unique_token(), operator_session_token: state.token },
				freeze: true, freeze_message: __("Cancelling Delivery Session..."),
			});
			state.lookup = { delivery_session: response.message };
			render_lookup(); await refresh_list();
		}, __("Cancel Empty Delivery Session"), __("Cancel Session")));
	}

	async function open_customer_return(delivery) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_returns.get_delivery_correction_candidate",
			args: { delivery_session: delivery.name, operator_session_token: state.token },
			freeze: true, freeze_message: __("Loading submitted Delivery Note quantities..."),
		});
		const candidate = response.message;
		if (!(candidate.lines || []).length) {
			return frappe.msgprint(__("No remaining quantity is available for Delivery Note correction."));
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Correct Wrong Delivery Note: {0}", [candidate.delivery_note]), size: "extra-large",
			fields: [
				{ fieldname: "delivery_context", label: __("Original ERP-confirmed Delivery"), fieldtype: "HTML",
					options: `<div class="alert alert-info"><strong>${frappe.utils.escape_html(candidate.delivery_note)}</strong> · ${frappe.utils.escape_html(candidate.customer)} · ${frappe.utils.escape_html(candidate.site_code)}<br><small>${__("This reverses physical delivery only; it does not create an accounting Credit Note.")}</small></div>${candidate.accounting_attention_required ? `<div class="alert alert-danger"><strong>${__("Accounting attention required")}</strong><br>${__("Submitted Sales Invoice(s):")} ${candidate.linked_sales_invoices.map((name) => frappe.utils.escape_html(name)).join(", ")}. ${__("The Return Delivery Note will remain Draft.")}</div>` : ""}` },
				{ fieldname: "customer_return_reason", label: __("Correction Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "correction_return_warehouse", label: __("Stock Returns To"), fieldtype: "Data", read_only: 1, default: candidate.correction_return_warehouse },
				{ fieldname: "lines", label: __("Delivery Note Lines to Reverse"), fieldtype: "Table",
					cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true, data: candidate.lines,
					fields: [
						{ fieldname: "original_delivery_allocation", fieldtype: "Data", hidden: 1 },
						{ fieldname: "original_visible_code", label: __("Stock Tag"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 2 },
						{ fieldname: "item_code", label: __("Item"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 2 },
						{ fieldname: "batch_no", label: __("Batch"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "available_to_correct_qty", label: __("Available"), fieldtype: "Float", read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "claimed_qty", label: __("Reverse Qty"), fieldtype: "Float", in_list_view: 1, columns: 1 },
						{ fieldname: "details", label: __("Details"), fieldtype: "Small Text", in_list_view: 1, columns: 3 },
					] },
				{ fieldname: "correction_warning", fieldtype: "HTML", options: `<div class="alert alert-warning"><strong>${__("Physical delivery correction only")}</strong><br>${__("For damaged, expired, or disputed goods, scan the Customer Site and use Customer Return for QC.")}</div>` },
			],
			primary_action_label: __("Create Return Delivery Note"),
			primary_action: async (values) => {
				const rows = (values.lines || dialog.fields_dict.lines.df.data || []).filter((row) => Number(row.claimed_qty || 0) > 0);
				if (!rows.length) return frappe.msgprint(__("Enter a reverse quantity on at least one line."));
				const created = await frappe.call({
					method: "cfg_kanban.services.customer_returns.create_delivery_correction_case",
					args: { delivery_session: delivery.name,
						customer_return_reason: values.customer_return_reason, lines: JSON.stringify(rows),
						event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Creating controlled Return Delivery Note..."),
				});
				dialog.hide(); state.lookup = { return_case: created.message };
				render_lookup(); await refresh_list();
				frappe.show_alert({ message: __("Delivery correction recorded"), indicator: "green" });
			},
		});
		dialog.show();
	}

	async function open_return_case(name) {
        const expectedToken=state.token, version=++state.interaction_epoch;
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_returns.get_return_case",
			args: { return_case: name, operator_session_token: state.token },
		});
        if (localStorage.getItem(session_key)!==expectedToken || state.token!==expectedToken ||
                state.interaction_epoch!==version || frappe.get_route()?.[0]!=="kanban-logistics") return;
		state.lookup = { return_case: response.message }; render_lookup();
	}

	function render_return_case(return_case) {
		const e = frappe.utils.escape_html;
		const rows = (return_case.lines || []).map((row) => `<div class="cfg-logistics-line">
			<div><strong>${e(row.original_visible_code || "-")}</strong><small>${e(row.item_code)} · ${e(row.batch_no || __("No Batch"))} · ${e(row.condition)}</small></div>
			<div><strong>${format_number(row.claimed_qty)} ${e(row.stock_uom)}</strong><small>${__("Received")}: ${format_number(row.received_qty)} · ${__("Accepted")}: ${format_number(row.accepted_qty)} · ${e(row.qc_disposition || __("Pending"))}</small></div>
		</div>`).join("");
		const qc_actions = `${return_case.can_start_qc ? `<button class="btn btn-primary start-return-qc">${__("Receive and Start QC")}</button>` : ""}${return_case.can_complete_qc ? `<button class="btn btn-success complete-return-qc">${__("Complete QC Result")}</button>` : ""}`;
		const evidence_open = return_case.return_flow === "Customer Return for QC" && ["Awaiting QC Receipt", "QC In Progress"].includes(return_case.state);
		const print_url = `/printview?doctype=CFG%20Kanban%20Return%20Case&name=${encodeURIComponent(return_case.name)}&format=CFG%20Temporary%20Return%20Note&no_letterhead=1`;
		$lookup.html(`<div class="frappe-card cfg-logistics-tag-status">
			<div class="cfg-logistics-tag-head"><div><small>${__("Controlled Return Workflow")} · ${e(return_case.intake_method || "Customer Site")}</small><h3>${e(return_case.name)}</h3>
			<strong>${e(return_case.site_name || return_case.customer)} · ${e(return_case.state)}</strong></div><button class="btn btn-default close-lookup">${__("Close")}</button></div>
			<div class="cfg-logistics-tag-grid">
				<div><small>${__("Workflow")}</small><strong>${e(return_case.return_flow)}</strong></div>
				<div><small>${__("Original Delivery Note")}</small><strong>${e(return_case.original_delivery_note || __("Not required for QC intake"))}</strong></div>
				<div><small>${__("Customer")}</small><strong>${e(return_case.customer)}</strong></div>
				<div><small>${__("Selling Company")}</small><strong>${e(return_case.selling_company)}</strong></div>
				<div><small>${__("Inspection Location")}</small><strong>${e(return_case.inspection_location || "-")}</strong></div>
				<div><small>${__("Customer Acknowledged By")}</small><strong>${e(return_case.customer_acknowledgement_name || __("Not recorded"))}</strong></div>
				<div><small>${__("Return Delivery Note")}</small><strong>${e(return_case.correction_return_delivery_note || __("Not applicable"))}</strong></div>
			</div>
			${return_case.stock_already_owned ? `<div class="alert alert-warning mt-3">${__("Undelivered company stock: QC inspection only. No customer credit or duplicate stock receipt. Held stock uses controlled transfer/recovery or Supervisor release after QC.")}</div>` : ""}
			${return_case.return_flow === "Customer Return for QC" && !return_case.stock_already_owned ? `<div class="alert alert-warning mt-3"><strong>${__("NOT A TAX CREDIT NOTE OR ERP STOCK RECEIPT")}</strong> · ${__("QC must finish before a supervisor/accountant selects any accounting source.")}</div>` : return_case.stock_already_owned ? "" : `<div class="alert alert-info mt-3"><strong>${__("Physical Delivery Note correction")}</strong> · ${__("Accounting remains a separate ERPNext responsibility.")}</div>`}
			<div class="cfg-logistics-lines">${rows}</div>
			${return_case.return_flow === "Customer Return for QC" ? `<div class="cfg-return-evidence mt-3">
				<h5>${__("Private Return Evidence")}</h5>
				<div class="cfg-return-media text-muted">${__("Loading evidence...")}</div>
				${evidence_open ? `<div class="cfg-logistics-actions mt-2">
					<label class="btn btn-primary mb-0">${__("Take Timestamped Photo")}<input class="cfg-return-camera" type="file" accept="image/*" capture="environment" hidden></label>
					<label class="btn btn-default mb-0">${__("Upload File / PDF")}<input class="cfg-return-file" type="file" accept="image/jpeg,image/png,image/webp,video/mp4,application/pdf" multiple hidden></label>
				</div><div class="cfg-return-media-status mt-2"></div>` : `<div class="text-muted">${__("Evidence is locked because QC is complete.")}</div>`}
			</div>` : ""}
			<div class="cfg-logistics-actions">${qc_actions}<a class="btn btn-default" href="${print_url}" target="_blank">${__("Print Temporary Return Note")}</a><button class="btn btn-default open-return-record">${__("Open Audit Record")}</button></div>
		</div>`);
		$lookup.find(".close-lookup").on("click", () => { state.lookup = null; render_lookup(); focus_scanner(); });
		$lookup.find(".open-return-record").on("click", () => frappe.set_route("Form", "CFG Kanban Return Case", return_case.name));
		$lookup.find(".start-return-qc").on("click", async () => {
			const response = await frappe.call({ method: "cfg_kanban.services.customer_returns.start_qc_inspection",
				args: { return_case: return_case.name, event_token: unique_token(), operator_session_token: state.token },
				freeze: true, freeze_message: __("Starting QC inspection...") });
			state.lookup = { return_case: response.message }; render_lookup(); await refresh_list();
		});
		$lookup.find(".complete-return-qc").on("click", () => complete_return_qc_dialog(return_case));
		if (return_case.return_flow === "Customer Return for QC") bind_return_case_evidence(return_case, evidence_open);
	}

	function bind_return_case_evidence(return_case, evidence_open) {
		const $evidence = $lookup.find(".cfg-return-evidence");
		let rows = [];
		const render_rows = () => {
			const e = frappe.utils.escape_html;
			$evidence.find(".cfg-return-media").html(rows.length ? rows.map((row) =>
				`<div class="cfg-logistics-line" data-media-id="${e(row.media_id)}"><div><strong>${e(row.evidence_kind || "attachment")}</strong><small>${e(row.original_filename)} · ${e(row.capture_timestamp || row.confirmed_at || "")}</small></div><div><button class="btn btn-xs btn-default cfg-open-return-media">${__("Open")}</button>${evidence_open ? ` <button class="btn btn-xs btn-danger cfg-remove-return-media">${__("Remove")}</button>` : ""}</div></div>`
			).join("") : `<div class="text-muted">${__("No return evidence uploaded yet")}</div>`);
			$evidence.find(".cfg-open-return-media").off("click").on("click", async function () {
				const media_id = $(this).closest("[data-media-id]").data("media-id");
				const view = await frappe.call({ method: "cfg_kanban.api.media.create_return_case_view_url", args: {
					return_case: return_case.name, media_id, operator_session_token: state.token,
				} }); window.open(view.message.url, "_blank", "noopener");
			});
			$evidence.find(".cfg-remove-return-media").off("click").on("click", async function () {
				const media_id = $(this).closest("[data-media-id]").data("media-id");
				await frappe.call({ method: "cfg_kanban.api.media.archive_return_case_media", args: {
					return_case: return_case.name, media_id, operator_session_token: state.token,
				} }); rows = rows.filter((row) => row.media_id !== media_id); render_rows();
			});
		};
		const refresh = async () => {
			const response = await frappe.call({ method: "cfg_kanban.api.media.list_return_case_media", args: {
				return_case: return_case.name, operator_session_token: state.token,
			} }); rows = response.message || []; render_rows();
		};
		const upload = async (files, camera = false) => {
			const $status = $evidence.find(".cfg-return-media-status");
			try {
				let location = null; let captured_at = null; let selected = Array.from(files || []);
				if (camera) {
					location = await delivery_geotag();
					const stamp = await frappe.call({ method: "cfg_kanban.api.media.get_return_case_camera_stamp", args: {
						return_case: return_case.name, operator_session_token: state.token,
					} }); captured_at = stamp.message.captured_at;
					selected = [await stamp_delivery_photo(selected[0], captured_at, return_case.name, location,
						"CFG Kanban customer return evidence")];
				}
				for (const file of selected) {
					$status.html(`<div class="alert alert-info">${__("Uploading {0}", [frappe.utils.escape_html(file.name)])}</div>`);
					const auth = await frappe.call({ method: "cfg_kanban.api.media.create_return_case_upload_url", args: {
						return_case: return_case.name, original_filename: file.name, content_type: file.type,
						size_bytes: file.size, idempotency_key: unique_token(), operator_session_token: state.token,
						evidence_kind: camera ? "photo" : "attachment", capture_source: camera ? "timestamped-camera" : "file-upload",
						capture_timestamp: captured_at, latitude: location && location.latitude,
						longitude: location && location.longitude, location_accuracy: location && location.accuracy,
					} });
					const data = auth.message; if (data.already_available) continue;
					const form = new FormData(); Object.entries(data.fields || {}).forEach(([key, value]) => form.append(key, value)); form.append("file", file);
					const result = await fetch(data.url, { method: data.method, body: form });
					if (!result.ok) throw new Error(__("Private upload failed with HTTP {0}", [result.status]));
					await frappe.call({ method: "cfg_kanban.api.media.confirm_return_case_upload", args: {
						return_case: return_case.name, media_id: data.media_id, confirmation_token: data.confirmation_token,
						operator_session_token: state.token,
					} });
				}
				await refresh(); $status.html(`<div class="alert alert-success">${__("Return evidence uploaded")}</div>`);
			} catch (error) { $status.html(`<div class="alert alert-danger">${frappe.utils.escape_html(error.message || __("Upload failed"))}</div>`); }
		};
		$evidence.find(".cfg-return-camera").on("change", function () { if (this.files.length) upload(this.files, true); this.value = ""; });
		$evidence.find(".cfg-return-file").on("change", function () { if (this.files.length) upload(this.files); this.value = ""; });
		refresh();
	}

	function complete_return_qc_dialog(return_case) {
		const data = (return_case.lines || []).map((row) => ({ name: row.name, item_code: row.item_code,
			claimed_qty: row.claimed_qty, received_qty: row.claimed_qty, accepted_qty: 0,
			rejected_qty: row.claimed_qty, qc_disposition: "Hold for Investigation", qc_reason: "" }));
		const dialog = new frappe.ui.Dialog({
			title: __("QC Result: {0}", [return_case.name]), size: "extra-large",
			fields: [
				{ fieldname: "notice", fieldtype: "HTML", options: `<div class="alert alert-info">${return_case.stock_already_owned ? __("Verify received quantities. QC approval alone keeps refused company stock held; Supervisor release or controlled stock disposition is required. No credit or duplicate receipt.") : __("Accepted + Rejected must equal the physically received quantity. Accepted quantity becomes accounting-pending, not available stock.")}</div>` },
				{ fieldname: "lines", label: __("Inspection Results"), fieldtype: "Table", cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true, data,
					fields: [
						{ fieldname: "name", fieldtype: "Data", hidden: 1 },
						{ fieldname: "item_code", label: __("Item"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 2 },
						{ fieldname: "claimed_qty", label: __("Intake"), fieldtype: "Float", read_only: 1, in_list_view: 1, columns: 1 },
						{ fieldname: "received_qty", label: __("Received"), fieldtype: "Float", in_list_view: 1, columns: 1 },
						{ fieldname: "accepted_qty", label: __("Accepted"), fieldtype: "Float", in_list_view: 1, columns: 1 },
						{ fieldname: "rejected_qty", label: __("Rejected"), fieldtype: "Float", in_list_view: 1, columns: 1 },
						{ fieldname: "qc_disposition", label: __("Disposition"), fieldtype: "Select", options: return_case.stock_already_owned ? "Release Own Stock\nAccept for Rework\nAccept for Disposal\nHold for Investigation" : "Accept for Credit\nReject Customer Claim\nAccept for Rework\nAccept for Disposal\nHold for Investigation", reqd: 1, in_list_view: 1, columns: 3 },
						{ fieldname: "qc_reason", label: __("Reason"), fieldtype: "Small Text", in_list_view: 1, columns: 3 },
					] },
				{ fieldname: "qc_notes", label: __("Overall QC Notes"), fieldtype: "Small Text" },
			],
			primary_action_label: return_case.stock_already_owned ? __("Complete QC; Keep Company Stock Controlled") : __("Complete QC and Hand Off to Accounting"),
			primary_action: async (values) => {
				const response = await frappe.call({ method: "cfg_kanban.services.customer_returns.complete_qc_inspection",
					args: { return_case: return_case.name, lines: JSON.stringify(values.lines || dialog.fields_dict.lines.df.data || []),
						qc_notes: values.qc_notes, event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Saving controlled QC disposition...") });
				dialog.hide(); state.lookup = { return_case: response.message }; render_lookup(); await refresh_list();
			},
		});
		dialog.show();
	}

	async function open_delivery_proof(delivery) {
		const expectedOwner=state.operator?.employee;
		const response = await frappe.call({
			method: "cfg_kanban.services.delivery_proof.get_or_create_delivery_proof",
			args: { delivery_session: delivery.name, operator_session_token: state.token },
			freeze: true, freeze_message: __("Opening delivery proof..."),
		});
		if (state.operator?.employee !== expectedOwner) return scanner_error(__("Operator changed; reopen the proof."));
		const proof = response.message;
		if (proof.state === "Submitted") {
			frappe.set_route("Form", "CFG Kanban Delivery Proof", proof.name); return;
		}
		const dialog = await delivery_action_dialog({
			delivery, title: __("Customer Delivery Proof: {0}", [proof.site_name]),
			fields: [
				{ fieldname: "policy", label: __("Proof Policy"), fieldtype: "Data", read_only: 1,
					default: proof.proof_policy },
				{ fieldtype:"HTML",options:`<p>${frappe.utils.escape_html(proof.pickup_acknowledgement || "")} ${proof.require_signature ? __("Signature required.") : ""} ${proof.require_photo ? __("Photo required.") : ""} ${proof.require_gps ? __("GPS required.") : ""}</p>` },
				{ fieldname: "disposition", label: __("Delivery Disposition"), fieldtype: "Select",
					options: (proof.allowed_dispositions || []).join("\n"), reqd: 1,
					default: (proof.allowed_dispositions || [])[0] },
				{ fieldname: "recipient_name", label: __("Recipient Name"), fieldtype: "Data", reqd: proof.require_recipient_name ? 1 : 0 },
				{ fieldname: "unattended_reason", label: __("Unattended Delivery Reason"), fieldtype: "Small Text" },
				{ fieldname: "notes", label: __("Delivery Notes"), fieldtype: "Small Text" },
				{ fieldname: "evidence", label: __("Private Delivery Evidence"), fieldtype: "HTML",
					options: `<div class="cfg-delivery-proof-tools">
					<label class="btn btn-primary cfg-proof-camera">${__("Take Delivery Photo")}<input type="file" accept="image/*" capture="environment" hidden></label>
					<label class="btn btn-default cfg-proof-file">${__("Upload File")}<input type="file" accept="image/*,application/pdf,video/mp4" multiple hidden></label>
					<div class="cfg-proof-status mt-2"></div><div class="cfg-proof-media mt-2"></div></div>` },
				{ fieldname: "signature", label: __("Recipient Signature"), fieldtype: "HTML",
					options: `<div class="cfg-signature-wrap"><canvas class="cfg-signature-pad" width="700" height="220" style="width:100%;height:180px;border:1px solid #aaa;background:#fff;touch-action:none"></canvas>
					<div class="mt-2"><button type="button" class="btn btn-default cfg-clear-signature">${__("Clear")}</button>
					<button type="button" class="btn btn-primary cfg-save-signature">${__("Save Signature")}</button></div></div>` },
			],
			label: __("Submit Proof and Close"),
			inputs: [{name:"recipient_name",label:__("Recipient Name")},{name:"unattended_reason",label:__("Unattended Reason")},{name:"notes",label:__("Notes")}],
			submit: async (values,event_token) => {
				let location = null;
				if (proof.require_gps && values.disposition !== "No Proof Recorded") {
					location = await delivery_geotag();
				}
				await frappe.call({
					method: "cfg_kanban.services.delivery_proof.submit_delivery_proof",
					args: { proof_name: proof.name, disposition: values.disposition,
						recipient_name: values.recipient_name, unattended_reason: values.unattended_reason,
						notes: values.notes, latitude: location && location.latitude,
						longitude: location && location.longitude, location_accuracy: location && location.accuracy,
						event_token, operator_session_token: state.token },
					freeze: true, freeze_message: __("Submitting delivery proof..."),
				});
				frappe.show_alert({ message: __("Delivery proof submitted and session closed"), indicator: "green" });
			},
		});
		if (dialog) bind_delivery_proof_evidence(dialog, proof);
	}

	async function fetch_delivery(name) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_delivery.get_delivery_session",
			args: { delivery_session: name, operator_session_token: state.token },
		});
		return response.message;
	}

	async function delivery_proof_tools() {
		await frappe.require('/assets/cfg_kanban/js/delivery_proof_tools.js');
		return window.cfg_delivery_proof_tools;
	}

	async function bind_delivery_proof_evidence(dialog, proof) {
		const token = state.token; let binding = null, closed = false;
		const old_hide = dialog.onhide;
		dialog.onhide = () => { closed = true; binding?.close(); old_hide?.(); };
		try {
			const tools = await delivery_proof_tools();
			if (closed || state.token !== token) return;
			binding = tools.bind({ frappe, proof, field: name => dialog.get_field(name),
				token: () => state.token, valid: () => !closed && state.token === token,
				nonce: unique_token, error: error => error.message || __('Evidence upload failed') });
		} catch (error) { if (!closed && state.token === token) frappe.msgprint(error.message); }
	}

	async function delivery_geotag() {
		return (await delivery_proof_tools()).geotag();
	}

	async function stamp_delivery_photo(file, captured_at, reference_name, location, evidence_label) {
		return (await delivery_proof_tools()).stampPhoto(file, captured_at, reference_name, location, evidence_label);
	}

	async function delivery_allocation_scan(raw) {
		const delivery = state.lookup && state.lookup.delivery_session;
		if (!delivery) return scanner_error(__("Open a Delivery Session before allocation scanning."));
		try {
			const response = await frappe.call({
				method: "cfg_kanban.services.customer_delivery.get_delivery_allocation_candidate",
				args: { delivery_session: delivery.name, scan_value: raw, operator_session_token: state.token },
				freeze: true, freeze_message: __("Checking customer stock allocation..."),
			});
			const candidate = response.message;
			if (candidate.mode === "container") return confirm_container_allocation(delivery, raw, candidate);
			const row = candidate.contents[0];
			const dialog = new frappe.ui.Dialog({
				title: __("Allocate Stock Tag {0}", [row.visible_code]),
				fields: [
					{ fieldname: "item", label: __("Item / Batch"), fieldtype: "Data", read_only: 1,
						default: `${row.item_code} · ${row.batch_no || __("No Batch")}` },
					{ fieldname: "available", label: __("Available Quantity"), fieldtype: "Data", read_only: 1,
						default: `${format_number(row.available_qty)} ${row.stock_uom}` },
					{ fieldname: "qty", label: __("Customer Allocation Quantity"), fieldtype: "Float", reqd: 1,
						default: row.available_qty, read_only: candidate.full_quantity_only ? 1 : 0,
						description: candidate.full_quantity_only ? __("Serialized Stock Tags must remain complete.") : __("Enter a partial quantity only when the physical balance remains with this tag in the lorry.") },
				],
				primary_action_label: __("Reserve for Customer"),
				primary_action: async (values) => {
					dialog.hide(); await submit_delivery_allocation(delivery, raw, values.qty);
				},
			});
			dialog.show();
		} catch (error) { scanner_error(__("Stock Tag cannot be allocated. Review the validation message.")); }
	}

	function confirm_container_allocation(delivery, raw, candidate) {
		const e = frappe.utils.escape_html;
		const lines = candidate.contents.map((row) => `<li><strong>${e(row.visible_code)}</strong> · ${e(row.item_code)} · ${format_number(row.available_qty)} ${e(row.stock_uom)}</li>`).join("");
		frappe.confirm(
			`<strong>${__("Allocate complete container {0}?", [e(candidate.container_visible_code)])}</strong><ul class="mt-2">${lines}</ul><p>${__("Every contained Stock Tag will be reserved at full quantity. Individual partial allocation is not permitted while physically loaded.")}</p>`,
			() => submit_delivery_allocation(delivery, raw, candidate.total_qty)
		);
	}

	async function submit_delivery_allocation(delivery, raw, qty) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_delivery.allocate_delivery_stock",
			args: { delivery_session: delivery.name, scan_value: raw, allocated_qty: qty,
				event_token: unique_token(), operator_session_token: state.token },
			freeze: true, freeze_message: __("Reserving Stock Tag for customer..."),
		});
		state.lookup = { delivery_session: response.message };
		render_lookup(); await refresh_list();
		$scanner.find(".scanner-message").html(`<small class="text-success">${__("Customer stock reserved")}</small>`);
		focus_scanner();
	}

	function release_delivery_allocation(name) {
		frappe.prompt([{ fieldname: "reason", label: __("Release Reason"), fieldtype: "Small Text", reqd: 1 }],
			async (values) => {
				const response = await frappe.call({
					method: "cfg_kanban.services.customer_delivery.release_delivery_allocation",
					args: { allocation: name, reason: values.reason, event_token: unique_token(), operator_session_token: state.token },
					freeze: true, freeze_message: __("Releasing customer reservation..."),
				});
				state.scan_mode = "lookup"; state.lookup = { delivery_session: response.message };
				render_lookup(); await refresh_list(); focus_scanner();
			}, __("Release Customer Stock Allocation"), __("Release Allocation"));
	}

	async function open_lorry_route(mode="driver",args={}) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_repack || opening_repack) return active_repack?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (!state.operator || !state.token || state.scan_mode!=="lookup") return scanner_error(__("Identify an operator and stop transaction scanning first."));
		const owner=state.operator.employee;opening_delivery_action=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/route_sheet.js");
			if (state.operator?.employee!==owner) throw new Error(__("Operator changed; reopen the lorry route."));
			active_delivery_action=await window.cfg_route_sheet.open({frappe,mode,...args,
				owner:()=>state.operator?.employee,token:()=>state.token,nonce:unique_token,storage:localStorage,locks:navigator.locks,errorMessage:server_error_message,
				onClose:()=>{active_delivery_action=null;focus_scanner();},
				openReview:plan=>open_dispatch_review("begin",plan),openDelivery:name=>open_delivery_session(name),
				openHandover:name=>frappe.set_route("kanban-trip-handover",name),
				routeSaved:async()=>{await refresh_live_work_context();await refresh_list();focus_scanner();},
				success:async(result)=>{state.lookup={delivery_session:result};render_lookup();await refresh_list();}});
		} catch(error){scanner_error(server_error_message(error,error.message || __("Lorry route could not open.")));}
		finally{opening_delivery_action=false;}
	}

	async function open_direct_customer_return() {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_repack || opening_repack) return active_repack?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (!state.operator || !state.token || state.scan_mode !== "lookup")
			return scanner_error(__("Identify an operator and stop transaction scanning first."));
		const owner=state.operator.employee;
		opening_delivery_action=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/direct_customer_return.js");
			if (state.operator?.employee !== owner) throw new Error(__("Operator changed; reopen Direct Customer Return."));
			active_delivery_action=await window.cfg_direct_customer_return.open({frappe,
				owner:()=>state.operator?.employee,token:()=>state.token,nonce:unique_token,
				storage:localStorage,locks:navigator.locks,errorMessage:server_error_message,
				onClose:()=>{active_delivery_action=null;focus_scanner();},
				success:async(result)=>{await open_return_case(result.name);await refresh_list();}});
		} catch(error) { scanner_error(server_error_message(error,error.message || __("Direct Customer Return could not open."))); }
		finally { opening_delivery_action=false; }
	}

	async function delivery_action_dialog(options) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) { active_delivery_action?.focus(); return null; }
		for (const active of [active_route_delivery,active_prepared_delivery,active_repack,active_isolation]) {
			if (active) {active.focus();return null;}
		}
		if (!state.operator || !state.token || state.scan_mode !== "lookup") return scanner_error(__("Identify an operator and stop transaction scanning first."));
		const owner=state.operator.employee;
		opening_delivery_action=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/delivery_action_scanner.js");
			if (state.operator?.employee !== owner) throw new Error(__("Operator changed; reopen the action."));
			const api=window.cfg_delivery_action_scanner;
			const dialog=new frappe.ui.Dialog({title:options.title,size:"large",fields:[...api.fields(),...(options.fields || [])]});
			active_delivery_action=api.bind({frappe,dialog,fields:(options.inputs || []).map(field=>({...field,name:field.name || field.fieldname})),label:options.label,
				owner:()=>state.operator?.employee,nonce:unique_token,errorMessage:server_error_message,
				submit:options.submit,onClose:()=>{active_delivery_action=null;focus_scanner();},
				success:async()=>{state.lookup={delivery_session:await fetch_delivery(options.delivery.name)};render_lookup();await refresh_list();focus_scanner();}});
			return dialog;
		} finally {opening_delivery_action=false;}
	}

	async function verify_delivery_goods(delivery) {
        if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
        if (active_dispatch_review || active_route_delivery || active_prepared_delivery || active_repack || active_isolation)
            return scanner_error(__("Close the current transaction action before verifying customer goods."));
        if (!state.operator || !state.token || state.scan_mode!=="lookup") return scanner_error(__("Identify an operator and stop transaction scanning first."));
        const owner=state.operator.employee, token=state.token;opening_delivery_action=true;
        try {
            await frappe.require("/assets/cfg_kanban/js/delivery_product_checks.js");
            if(state.operator?.employee!==owner || state.token!==token) return;
            active_delivery_action=window.cfg_delivery_product_checks.open({frappe,delivery,
                owner:()=>state.operator?.employee,token:()=>state.token,nonce:unique_token,
                active:()=>frappe.get_route()?.[0]==="kanban-logistics"&&localStorage.getItem(session_key)===state.token,
                error:error=>server_error_message(error,error.message||__("Product check failed")),
                updated:result=>{state.lookup={delivery_session:result};render_lookup();},
                onClose:()=>{active_delivery_action=null;focus_scanner();}});
        } finally {opening_delivery_action=false;}
    }

	function confirm_delivery_allocations(delivery) {
        if(delivery.product_verification?.required&&!delivery.product_verification.ready) return verify_delivery_goods(delivery);
		return delivery_action_dialog({delivery,title:__("Confirm Customer Allocation"),label:__("Confirm Allocations"),
			fields:[{fieldtype:"HTML",options:__("Confirm these exact tagged/untagged quantities for this customer. They remain reserved until the Delivery Note is submitted.")}],
			submit:async(values,event_token)=>{await frappe.call({
				method:"cfg_kanban.services.customer_delivery.confirm_delivery_allocations",
				args:{delivery_session:delivery.name,event_token,operator_session_token:state.token},freeze:true});}});
	}

	async function prepare_customer_delivery_note(delivery) {
        if(delivery.product_verification?.required&&!delivery.product_verification.ready) return verify_delivery_goods(delivery);
		const expectedOwner=state.operator?.employee;
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_delivery.get_customer_delivery_requirements",
			args: { delivery_session: delivery.name, operator_session_token: state.token },
			freeze: true, freeze_message: __("Checking Delivery Note requirements..."),
		});
		if (state.operator?.employee !== expectedOwner) return scanner_error(__("Operator changed; reopen delivery details."));
		if (response.message.existing_draft) {
			frappe.set_route("Form", "Delivery Note", response.message.existing_draft);
			return;
		}
		const requirements = response.message.fields || [];
		const fields=required_erp_dialog_fields(requirements);
		return delivery_action_dialog({delivery,title:__("Customer Delivery Note Details"),
			label:delivery.auto_submit_delivery_note ? __("Create and Submit") : __("Create Draft"),
			fields:[{fieldtype:"HTML",options:delivery.auto_submit_delivery_note ? __("Create and submit the Delivery Note for these confirmed quantities?") : __("Create the Delivery Note as Draft for authorized review?")},...fields],
			inputs:fields,
			submit:async(values,event_token)=>submit_customer_delivery_note(delivery,
				JSON.stringify(required_erp_values(requirements,values)),event_token)});
	}

	function required_erp_dialog_fields(requirements) {
		return requirements.map((row, index) => {
			if (row.scope === "table") return {
				fieldname: `customer_required_erp_${index}`, label: __(row.label),
				fieldtype: "Table", options: row.options, reqd: 1,
				data: row.default || [], in_place_edit: true,
				fields: (row.fields || []).map((column) => ({
					fieldname: column.fieldname, label: __(column.label),
					fieldtype: column.fieldtype, options: column.options,
					default: column.default, reqd: column.reqd ? 1 : 0,
					in_list_view: 1, columns: 2,
				})),
				description: __("Add all mandatory ERP rows. Sales Team allocations must total 100%."),
			};
			return {
				fieldname: `customer_required_erp_${index}`, label: __(row.label),
				fieldtype: row.fieldtype, options: row.options, default: row.default,
				reqd: 1, description: __("Required ERP document value"),
			};
		});
	}

	function required_erp_values(requirements, values) {
		const result = { parent: {}, tables: {} };
		requirements.forEach((row, index) => {
			const value = values[`customer_required_erp_${index}`];
			if (row.scope === "table") { result.tables[row.fieldname] = value || []; return; }
			if (row.scope === "parent") { result.parent[row.fieldname] = value; return; }
			if (!result.tables[row.table_field]) result.tables[row.table_field] = [];
			if (!result.tables[row.table_field][row.row_index]) result.tables[row.table_field][row.row_index] = {};
			result.tables[row.table_field][row.row_index][row.fieldname] = value;
		});
		return result;
	}

	async function submit_customer_delivery_note(delivery, required_erp_inputs, event_token) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_delivery.create_customer_delivery_document",
			args: { delivery_session: delivery.name, event_token: event_token || unique_token(),
				operator_session_token: state.token, required_erp_inputs },
			freeze: true,
			freeze_message: delivery.auto_submit_delivery_note ? __("Creating and submitting Delivery Note...") : __("Creating Draft Delivery Note..."),
		});
		return response.message;
	}

	async function open_delivery_session(name) {
		const response = await frappe.call({
			method: "cfg_kanban.services.customer_delivery.get_delivery_session",
			args: { delivery_session: name, operator_session_token: state.token },
		});
		state.scan_mode = "lookup"; state.lookup = { delivery_session: response.message };
		render_lookup(); focus_scanner();
	}

	function manage_container_dialog() {
		const status = state.lookup && state.lookup.container_status;
		if (!status || status.mode !== "container") return;
		const container = status.container;
		const is_quantity_bin = container.reusable_container_role === "Logistics Quantity Bin";
		const is_production_container = container.reusable_container_role === "Production Output Container";
		const dialog = new frappe.ui.Dialog({
			title: __("Reusable Container {0}", [container.visible_code]),
			size: "extra-large",
			fields: [
				{ fieldname: "content_scan", label: is_quantity_bin ? __("Source Stock Tag") : __("Stock Tag"), fieldtype: "Data",
					description: is_production_container ? __("Use Move / Repack to load or move received stock. Native Manufacture uses its controlled output receipt.") : is_quantity_bin ? __("Scan the source Stock Tag. The selected quantity will use this permanent bin QR; no child tag is required.") : __("Scan one complete physical Stock Tag, then select Load Tag.") },
				{ fieldname: "scan_camera", fieldtype: "Button",
					label: is_quantity_bin ? __("Scan Source Tag with Camera") : __("Scan Stock Tag with Camera") },
				{ fieldname: "load_qty", label: __("Quantity to Load"), fieldtype: "Float",
					reqd: is_quantity_bin ? 1 : 0, hidden: !is_quantity_bin },
				{ fieldname: "load_reason", label: __("Loading Reason"), fieldtype: "Small Text",
					reqd: is_quantity_bin ? 1 : 0, hidden: !is_quantity_bin,
					default: is_quantity_bin ? __("Loaded into reusable lorry/bin identity") : "" },
				{ fieldname: "content_html", fieldtype: "HTML" },
			],
			primary_action_label: is_production_container ? __("Move / Repack") : is_quantity_bin ? __("Load Quantity") : __("Load Tag"),
			primary_action: async (values) => {
				const content_scan = String(values.content_scan || "").trim();
				if (is_production_container) {
					dialog.hide();
					return open_container_repack(content_scan || ((status.current_contents || []).length ? container.visible_code : null));
				}
				if (!content_scan) return frappe.msgprint(__("Scan or enter a Stock Tag first."));
				if (is_quantity_bin) {
					if (Number(values.load_qty || 0) <= 0) return frappe.msgprint(__("Enter a positive Quantity to Load."));
					return change_quantity_bin_content("load_quantity_into_bin", {
						container_scan: container.visible_code, source_scan: content_scan,
						qty: values.load_qty, reason: values.load_reason,
						event_token: unique_token(), operator_session_token: state.token,
					}, dialog);
				}
				await change_container_content("load_content_tag", {
					container_scan: container.visible_code, content_scan,
					event_token: unique_token(), operator_session_token: state.token,
				}, dialog);
			},
		});
		dialog.fields_dict.scan_camera.$input.on("click", () => camera_value((value) => {
			dialog.set_value("content_scan", value);
		}));
		dialog.fields_dict.content_scan.$input.on("keydown", (event) => {
			if (event.key === "Enter") { event.preventDefault(); dialog.get_primary_btn().trigger("click"); }
		});
		render_container_dialog(dialog, status);
		dialog.show();
	}

	function render_container_dialog(dialog, status) {
		const e = frappe.utils.escape_html;
		const summary = status.content_summary || { tag_count: 0, by_uom: [] };
		const quantity_summary = (summary.by_uom || []).map((row) =>
			`${format_number(row.current_qty)} ${e(row.stock_uom || "")}`
		).join(" + ") || __("Empty");
		const is_quantity_bin = status.container.reusable_container_role === "Logistics Quantity Bin";
		const current = (status.current_contents || []).map((row) => `<tr>
			<td><strong>${e(is_quantity_bin ? status.container.visible_code : row.content_visible_code)}</strong>${row.source_visible_code ? `<br><small>${__("Source")}: ${e(row.source_visible_code)}</small>` : ""}</td><td>${e(row.item_code || "-")}</td>
			<td>${e(row.batch_no || __("No Batch"))}</td><td>${format_number(row.live_current_qty)} ${e(row.live_stock_uom || row.stock_uom || "")}</td>
			<td>${e(display_datetime(row.loaded_on))}</td><td>${is_quantity_bin && row.virtual_content && row.return_to_source_supported ? `<button class="btn btn-xs btn-danger return-bin-quantity" data-content="${e(row.content_handling_unit)}" data-qty="${e(row.live_available_qty)}" data-source="${e(row.source_visible_code || "")}">${__("Return to Source")}</button>` : !row.virtual_content && status.container.reusable_container_role !== "Production Output Container" ? `<button class="btn btn-xs btn-danger unload-content" data-code="${e(row.content_visible_code)}">${__("Unload")}</button>` : ""} <button class="btn btn-xs btn-primary repack-content">${__("Move / Repack")}</button> <button class="btn btn-xs btn-default release-content-stock">${__("Release Stock Tag")}</button></td></tr>`).join("");
		const history = (status.history || []).slice(0, 20).map((row) => `<tr>
			<td>${e(row.content_visible_code)}</td><td>${e(row.item_code || "-")}</td><td>${format_number(row.qty)} ${e(row.stock_uom || "")}</td>
			<td>${e(display_datetime(row.unloaded_on))}</td><td>${e(row.unload_reason || "-")}</td></tr>`).join("");
		const content_label = is_quantity_bin ? __("controlled fill(s) currently loaded") : __("Stock Tags currently loaded");
		const html = `<div class="cfg-container-summary"><strong>${summary.tag_count || 0} ${content_label} · ${quantity_summary}</strong>
			<span>${e(status.container.inventory_company || "-")} · ${e(status.container.current_warehouse || "-")}</span></div>
			<h5>${__("Current Contents")}</h5><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Tag")}</th><th>${__("Item")}</th><th>${__("Batch")}</th><th>${__("Quantity")}</th><th>${__("Loaded")}</th><th></th></tr></thead>
			<tbody>${current || `<tr><td colspan="6" class="text-muted">${__("Container is empty")}</td></tr>`}</tbody></table></div>
			<h5>${__("Recent Unloads")}</h5><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Tag")}</th><th>${__("Item")}</th><th>${__("Quantity")}</th><th>${__("Unloaded")}</th><th>${__("Reason")}</th></tr></thead>
			<tbody>${history || `<tr><td colspan="5" class="text-muted">${__("No unload history")}</td></tr>`}</tbody></table></div>`;
		const $html = dialog.fields_dict.content_html.$wrapper.html(html);
		$html.find(".repack-content").on("click", () => { dialog.hide(); open_container_repack(status.container.visible_code); });
		$html.find(".release-content-stock").on("click", () => { dialog.hide(); open_container_repack(status.container.visible_code,true); });
		$html.find(".unload-content").on("click", function () {
			const content_scan = $(this).data("code");
			frappe.prompt([{ fieldname: "reason", label: __("Unload Reason"), fieldtype: "Small Text", reqd: 1 }],
				async (values) => change_container_content("unload_content_tag", {
					container_scan: status.container.visible_code, content_scan, reason: values.reason,
					event_token: unique_token(), operator_session_token: state.token,
				}, dialog), __("Unload {0}", [content_scan]), __("Unload Tag"));
		});
		$html.find(".return-bin-quantity").on("click", function () {
			const content_handling_unit = $(this).data("content");
			const available_qty = Number($(this).data("qty") || 0);
			const source = $(this).data("source") || __("original source");
			frappe.prompt([
				{ fieldname: "qty", label: __("Quantity to Return"), fieldtype: "Float", reqd: 1, default: available_qty },
				{ fieldname: "reason", label: __("Return Reason"), fieldtype: "Small Text", reqd: 1,
					default: __("Unused quantity returned to source tag") },
			], async (values) => change_quantity_bin_content("return_quantity_to_source", {
				container_scan: status.container.visible_code, content_handling_unit,
				qty: values.qty, reason: values.reason, event_token: unique_token(),
				operator_session_token: state.token,
			}, dialog), __("Return Quantity to {0}", [source]), __("Return Quantity"));
		});
	}

	async function change_container_content(method, args, dialog) {
		const response = await frappe.call({ method: `cfg_kanban.services.container_contents.${method}`,
			args, freeze: true, freeze_message: method === "load_content_tag" ? __("Loading Stock Tag...") : __("Unloading Stock Tag...") });
		state.lookup.container_status = { mode: "container", ...response.message };
		render_container_dialog(dialog, state.lookup.container_status);
		dialog.set_value("content_scan", "");
		render_lookup();
	}

	async function change_quantity_bin_content(method, args, dialog) {
		const response = await frappe.call({
			method: `cfg_kanban.services.logistics_quantity_bins.${method}`,
			args, freeze: true,
			freeze_message: method === "load_quantity_into_bin" ? __("Loading quantity into bin...") : __("Returning quantity to source tag..."),
		});
		state.lookup.container_status = { mode: "container", ...response.message };
		render_container_dialog(dialog, state.lookup.container_status);
		dialog.set_value("content_scan", "");
		if (method === "load_quantity_into_bin") dialog.set_value("load_qty", 0);
		render_lookup();
	}

	let active_dispatch_review = null, opening_dispatch_review = false;
    let active_reservations = null, opening_reservations = false;
    let active_route_count_action = null;
    let active_loose_tag=null, opening_loose_tag=false;
    async function open_loose_tag(scan=null){
        if(active_loose_tag||opening_loose_tag)return active_loose_tag?.focus();
        if(!state.operator||!state.token)return scanner_error(__('Identify an operator first.'));
        if(state.scan_mode!=='lookup')return scanner_error(__('Stop transaction scanning before packing or cancelling a Loose Tag.'));
        if([active_route_count_action,active_dispatch_review,active_delivery_action,active_repack,active_isolation,active_route_delivery,active_prepared_delivery].some(Boolean))return focus_scanner();
        opening_loose_tag=true;
        try{
            await frappe.require('/assets/cfg_kanban/js/loose_tags.js');
            active_loose_tag=await window.cfg_loose_tags.open({frappe,scan,plan:state.lookup?.dispatch_plan?.name,
                token:()=>state.token,owner:()=>state.operator?.employee,nonce:unique_token,errorMessage:server_error_message,
                onClose:()=>{active_loose_tag=null;state.loose_tag_action=null;focus_scanner();}});
            state.loose_tag_action=active_loose_tag;
        }catch(error){scanner_error(server_error_message(error,error.message));}
        finally{opening_loose_tag=false;}
    }
	let active_delivery_action = null, opening_delivery_action = false;
	let active_repack = null, opening_repack = false, active_isolation = null, opening_isolation = false, active_prepared_delivery = null, opening_prepared_delivery = false, active_route_delivery = null, opening_route_delivery = false;
	async function open_container_repack(sourceScan, release = false) {
        if(active_loose_tag||opening_loose_tag)return active_loose_tag?.focus();
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (opening_repack || active_repack) return active_repack?.focus();
		if (!state.operator || !state.token) return scanner_error(__("Identify an operator first."));
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before Move / Repack."));
		opening_repack = true;
		try {
			await frappe.require("/assets/cfg_kanban/js/container_repack.js");
			active_repack = await window.cfg_container_repack.open({ frappe, sourceScan, release,
				token: () => state.token, owner: () => state.operator?.employee,
				nonce: unique_token, errorMessage: server_error_message,
				onClose: () => { active_repack = null; focus_scanner(); },
				success: async (result) => {
					frappe.show_alert({message: __(release ? "Released {0} {1} as standalone tag {3}. Re-reading stock; warehouse is unchanged." : "Moved {0} {1} into {2}; tag {3}. Re-reading current balance.", [result.moved_qty, result.stock_uom, result.destination_code, result.destination_tag].map((value) => frappe.utils.escape_html(String(value)))), indicator:"green"});
					await lookup_tag(result.destination_code);
				} });
		} catch (error) { scanner_error(server_error_message(error, error.message || __("Move / Repack could not open."))); }
		finally { opening_repack = false; }
	}
	async function open_stock_isolation(sourceScan, action=null) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_repack || opening_repack) return active_repack?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (!state.operator || !state.token) return scanner_error(__("Identify a supervisor first."));
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before changing isolation."));
		opening_isolation=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/stock_isolation.js");
			active_isolation=await window.cfg_stock_isolation.open({frappe,sourceScan,action,token:()=>state.token,nonce:unique_token,errorMessage:server_error_message,
				onClose:()=>{active_isolation=null;focus_scanner();},
				success:async(result)=>{frappe.show_alert({message:__("Isolation rule recorded. Other Batch, tag or bin rules remain in force."),indicator:"green"});await lookup_tag(result.source_scan);}
			});
		} catch(error){scanner_error(server_error_message(error,error.message || __("Isolation could not open.")));}
		finally{opening_isolation=false;}
	}

	async function open_dispatch_review(mode="begin",planScan=null) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		for (const active of [active_delivery_action,active_route_delivery,active_prepared_delivery,active_repack,active_isolation]) {
			if (active) return active.focus();
		}
		if (opening_delivery_action || opening_route_delivery || opening_prepared_delivery || opening_repack || opening_isolation) return;
		if (!state.operator || !state.token || state.scan_mode!=="lookup") return scanner_error(__("Identify an operator and stop transaction scanning first."));
		opening_dispatch_review=true;
		try {
			const recovery=mode==="recovery";
			await frappe.require(recovery?"/assets/cfg_kanban/js/dispatch_recovery.js":"/assets/cfg_kanban/js/dispatch_review.js");
			active_dispatch_review=await (recovery?window.cfg_dispatch_recovery:window.cfg_dispatch_review).open({frappe,mode,planScan,
				recover:plan=>open_dispatch_review("recovery",plan),finish:plan=>open_dispatch_review("finish",plan),
				owner:()=>state.operator?.employee,token:()=>state.token,nonce:unique_token,errorMessage:server_error_message,
				onClose:()=>{active_dispatch_review=null;focus_scanner();},
				success:async(result)=>{await open_dispatch_plan(result.plan.name);await refresh_list();}});
		} catch(error){scanner_error(server_error_message(error,error.message || __("Dispatch Review could not open.")));}
		finally{opening_dispatch_review=false;}
	}

	async function open_prepared_delivery(planScan=null, siteScan=null) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_repack || opening_repack) return active_repack?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (!state.operator || !state.token) return scanner_error(__("Identify an operator first."));
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before starting a prepared delivery."));
		opening_prepared_delivery = true;
		try {
			await frappe.require("/assets/cfg_kanban/js/dispatch_fulfilment.js");
			active_prepared_delivery = await window.cfg_dispatch_fulfilment.open({frappe,planScan,siteScan,
				token:()=>state.token,owner:()=>state.operator?.employee,nonce:unique_token,errorMessage:server_error_message,
				onClose:()=>{active_prepared_delivery=null;focus_scanner();},
				success:async(result)=>{state.scan_mode="lookup";state.lookup={delivery_session:result};render_lookup();await refresh_list();},
			});
		} catch(error) { scanner_error(server_error_message(error,error.message || __("Prepared delivery could not open."))); }
		finally { opening_prepared_delivery=false; }
	}

	async function open_route_action(mode="visit", planScan=null, siteScan=null) {
		if (active_dispatch_review || opening_dispatch_review) return active_dispatch_review?.focus();
		if (active_delivery_action || opening_delivery_action) return active_delivery_action?.focus();
		if (active_route_delivery || opening_route_delivery) return active_route_delivery?.focus();
		if (active_prepared_delivery || opening_prepared_delivery) return active_prepared_delivery?.focus();
		if (active_repack || opening_repack) return active_repack?.focus();
		if (active_isolation || opening_isolation) return active_isolation?.focus();
		if (!state.operator || !state.token) return scanner_error(__("Identify an operator first."));
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before Open Route delivery."));
		const deliverySession=state.lookup?.delivery_session?.route_stop ? state.lookup.delivery_session.name : null;
		if (mode==="stock" && !deliverySession) return scanner_error(__("Open the active Open Route Delivery Session before allocating stock. Start Route Delivery can reopen a pending action."));
		opening_route_delivery=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/route_delivery.js");
			active_route_delivery=await window.cfg_route_delivery.open({frappe,mode,planScan,siteScan,deliverySession,
				token:()=>state.token,owner:()=>state.operator?.employee,nonce:unique_token,errorMessage:server_error_message,
				onClose:()=>{active_route_delivery=null;focus_scanner();},
				success:async(result,action,args)=>{
					state.scan_mode="lookup";
					if(action==="visit" || action==="stock"){state.lookup={delivery_session:result};render_lookup();await refresh_list();}
					else await open_dispatch_plan(args.dispatch_plan || result.dispatch_plan);
				},
			});
		} catch(error){scanner_error(server_error_message(error,error.message || __("Open Route action could not open.")));}
		finally{opening_route_delivery=false;}
	}

	function repack_scanner_help() {
        frappe.msgprint(__("Loose Tag: PACK_LOOSE_TAG opens picking. Scan DPL, select customer stop for an Open Route pool, source Stock Tag, Plan row if ambiguous, CFG:QTY:MATERIAL:n, LOOSE_TAG_ADD. Repeat, Confirm, LOOSE_TAG_PRINT. CANCEL_LOOSE_TAG plus pack QR and reason undoes an unused unclaimed pack. LOOSE_TAG_READBACK / VOID preserve unknown writes. Camera and Tab/Enter are supported. All action commands use CFG:CMD:. Customer Return QC: VIEW_RETURN_QC_MONITOR opens the full return worklist. Sign in with Customer Return QC responsibility. Scan a Temporary Return Note or CFG:SELECT:1–10; NEXT_MATERIALS / PREVIOUS_MATERIALS page cases. QC_INSPECT_RETURN opens the existing authorized QC workflow; RETURN_CASE_RECORD opens the case form. REFRESH updates; CANCEL clears selection. These commands use CFG:CMD: and can be printed from Scanner Command Labels."));
		frappe.msgprint(__("Read-only genealogy: CFG:CMD:GENEALOGY opens live contents and five latest quantity/movement activities. GENEALOGY_HISTORY / GENEALOGY_DETAILS opens one 20-row History section; GENEALOGY_OVERVIEW returns to current facts. GENEALOGY_FILTERS chooses a numbered filter; scan its exact value, then CONFIRM / GENEALOGY_SEARCH. Exact-reference search covers all dates unless you deliberately set dates. GENEALOGY_ALL_DATES / TODAY / 7_DAYS / 30_DAYS selects dates; GENEALOGY_CLEAR_FILTERS resets. GENEALOGY_INSPECT selects a fill/trace/Run for bounded detail; GENEALOGY_CONTAINER returns to fill episodes. A valid reading session revalidates the displayed page in the background without resetting scroll or extending operator inactivity. GENEALOGY_TAGS / GENEALOGY_SECTIONS then Select 1–10 choose tags or views. GENEALOGY_NEXT / PREVIOUS page current contents or the selected history page. GENEALOGY_PRINT freshly authorizes and prints the selected view; GENEALOGY_REFRESH retries current facts. SCROLL_UP / DOWN / TOP / BOTTOM scroll while the scanner stays ready. CANCEL clears the investigation; LOGISTICS_PANEL returns. All suffixes use CFG:CMD:. Reservations / Consume Pending: scan a Card/bin/tag, then CFG:CMD:RESERVATIONS. The view lists exact Work Orders, Job Cards, Material Runs, Draws, Draft traces and recorded WIP consumption. RESERVATION_CONSUME_PENDING filters used-but-unsettled sources; RESERVATION_ALL restores all holds. Select 1–10; RESERVATION_RELEASE reviews affected quantities, RESERVATION_REASON arms your reason, then Confirm. Supervisor authority is required. Used stock must be settled/corrected, never simply unreserved. RESERVATION_SOURCE / REFRESH / NEXT / PREVIOUS / RETRY / OPEN_WORK use CFG:CMD:; Cancel closes safely and retains any unconfirmed release. Stock Entries are not submitted or deleted. Take & Return home points: scan the saved Home Location Card QR, UUID or Card Number in lookup mode. Home Point Contents lists only your authorized items and recorded states; it never receives stock or confirms a return. CUSTODY_HOME_REFRESH rechecks current contents and access, CUSTODY_HOME_NEXT / CUSTODY_HOME_PREVIOUS page the list, and CUSTODY_HOME_CLEAR clears it. These commands use CFG:CMD: and are available in Scanner Command Labels. Lorry routes: CFG:CMD:VIEW_LORRY_ROUTE shows customer names and addresses without a Site QR. EDIT_ROUTE_SEQUENCE opens Supervisor planning. Scan a lorry card or Plan; select an exact numbered trip/Plan if several apply. ROUTE_TEMPLATE selects a preset; ROUTE_ADD_STOP and ROUTE_ASSIGN_PLAN capture customer/source choices. ROUTE_MOVE_UP / ROUTE_MOVE_DOWN provide scanner and touch alternatives to dragging. ROUTE_SAVE_DRAFT / ROUTE_APPROVE_SEQUENCE choose the action, then Confirm. Drivers select the assigned Stop and scan Customer Site QR when the Supervisor policy requires it, then Confirm. ROUTE_SHEET_CAMERA / ROUTE_SHEET_REFRESH and standard numbered choice paging work throughout. ROUTE_SHEET_REASON arms the reason for ROUTE_CANCEL_SHEET / ROUTE_CLOSE_SHEET / ROUTE_VOID_PENDING. A started legacy sheet enters Cancellation Pending: no new visits. ROUTE_OPEN_DELIVERIES and ROUTE_REVIEW_PLANS show numbered existing Sessions and E5 reviews. Resolve and settle them, Refresh, then finish cancellation; posted documents remain intact. Cancel preserves pending requests. All action names use CFG:CMD:. Direct Customer Return: CFG:CMD:DIRECT_CUSTOMER_RETURN opens Company/Customer selection without a Customer Site QR. Select numbered header inputs and scan exact values. RETURN_ITEMS, RETURN_ADD_ITEM, numbered columns and Material Qty enter returned stock quantities; RETURN_NEXT_ITEM / RETURN_PREVIOUS_ITEM move rows, RETURN_INPUTS returns to headers. RETURN_REASON arms the return reason; RETURN_CAMERA opens the camera. Confirm first reviews stock UOM quantities, then Confirm issues the Temporary Return Note. RETURN_EDIT corrects before submission. Unknown submissions retain their original payload across reopening. RETURN_RECONCILE reads the outcome; RETURN_VOID_REASON plus a reason and RETURN_VOID_PENDING abandons only an unrecorded action. Cancel preserves pending details. These actions use CFG:CMD:; Next/Previous Material Choices page inputs. QC/accounting and disposition use the existing Return Case. Route counts: START_ROUTE_COUNT opens numbered scanner inputs for the lorry; Confirm starts the existing D3 count. ROUTE_COUNT_SCAN arms tag/container counting; ROUTE_COUNT_LOOSE opens the scanner table using DELIVERY_ADD_ROW, numbered columns and scanned values. DELIVERY_INPUTS returns to headers. ROUTE_COUNT_EVALUATE compares stock; ROUTE_COUNT_CLOSE opens scanner-operable closing notes/correction details, then Confirm. These commands use CFG:CMD:. Trip Handover: CFG:CMD:TRIP_HANDOVER opens the full-page per-item recovery view. Select a Trip/Plan; HANDOVER_BEGIN_REVIEW freezes fulfilment after Confirm. HANDOVER_ITEMS, numbered source, HANDOVER_DESTINATION, numbered route or Keep on Lorry, Material Qty and HANDOVER_ADD build choices. HANDOVER_REASON arms the reason; HANDOVER_APPROVE then Confirm freezes every quantity. HANDOVER_MOVEMENTS opens each existing scan/post checklist. HANDOVER_CANCEL_DECISIONS then reason and Confirm cancels the whole unused arrangement only before ERP work. HANDOVER_RETURNS opens existing QC custody. After all movements, use a fresh D3 count and HANDOVER_FINISH. Scanner Help is available on that page. Guided leftovers: RECOVER_DISPATCH opens the Return / Transfer checklist for an active Review. Select an approved route, RECOVERY_REASON and reason, Confirm. Scan tags/containers; select loose rows, Material Qty and Confirm. RECOVERY_PREPARE then Confirm reserves; RECOVERY_POST then Confirm creates/posts the Stock Entry. RECOVERY_CANCEL with a new reason cancels only an unused recovery. RECOVERY_REFRESH / CAMERA / SOURCE are available. After posting, close a fresh D3 count and FINISH_DISPATCH_REVIEW. Close Route validates completed stops, submitted deliveries/proof and this route’s remaining quantities without counting unrelated lorry stock. CLOSE_DISPATCH_PLAN opens standalone Open Route Stock closure; select the exact completed return Manifest or scan it after CLOSE_PLAN_RETURN, enter DISPATCH_REVIEW_REASON and a reason, then Confirm. Camera, numbered choices, paging and Refresh work in the same dialog; no new stock movement is posted. E5 remains available for incomplete evidence. Dispatch Review: REVIEW_DISPATCH opens Plan/Review selection and freezes new fulfilment after Confirm. FINISH_DISPATCH_REVIEW, HOLD_DISPATCH_REVIEW and RESUME_DISPATCH_REVIEW select the action. Scan a numbered closing choice, closed KREC count, optional submitted Stock Entry using DISPATCH_REVIEW_MOVEMENT, reason and Confirm. DISPATCH_REVIEW_COUNT / REASON arm input; DISPATCH_REVIEW_CAMERA opens camera; DISPATCH_REVIEW_REFRESH re-reads recorded status. Stock-stays closes the trip and releases commitments; Continue Same Plan Overnight retains them until explicit Resume. Counting uses the existing D3 panel. These commands use CFG:CMD:. Open Route: START_ROUTE_DELIVERY opens Plan/Site selection. PLAN_ROUTE_STOP adds one planned visit as Supervisor; APPROVE_ROUTE_ORDER and SKIP_ROUTE_STOP require a selected planned Stop and reason. ALLOCATE_ROUTE_STOCK opens source selection in the current Route Delivery Session. Scan a tag/container or ERP Item, exact Batch when required, select prepared/unassigned stock, CFG:QTY:MATERIAL:n and Confirm. Quantity bins allow partial stock quantities; ordinary logistics containers deliver all current tags. ROUTE_ITEM / ROUTE_BATCH / ROUTE_REASON / ROUTE_SOURCE arm inputs. ROUTE_CAMERA opens the camera. Numbered choices and Next/Previous Material Choices page selections; Cancel preserves unknown requests for the original operator. ROUTE_RECONCILE re-reads its recorded result; ROUTE_VOID_PENDING requires a reason and cancels only an unrecorded action, preventing late execution. Recorded allocations are reopened and must use their ordinary release controls. All action commands use CFG:CMD:. Warehouse Delivery/Pickup: CFG:CMD:START_WAREHOUSE_DELIVERY opens the same prepared Plan/Site selection without a lorry. CONFIRM_CUSTOMER_ALLOCATION, CREATE_CUSTOMER_DELIVERY_NOTE, CAPTURE_DELIVERY_PROOF and ACKNOWLEDGE_PICKUP open scanner-operable actions for the current Session. DELIVERY_RECIPIENT arms the name, numbered choices select input fields, DELIVERY_CAMERA scans a value; Confirm/Cancel complete or close. ERP table inputs use DELIVERY_ADD_ROW, DELIVERY_NEXT_ROW, DELIVERY_PREVIOUS_ROW, numbered column values and DELIVERY_INPUTS to return. Next/Previous Material Choices page inputs. Profile Pickup Acknowledgement selects name, signature or both; Customer Site evidence also applies. Prepared Customer Delivery: CFG:CMD:START_PREPARED_DELIVERY opens the action. Scan a loaded or warehouse-ready Plan or Customer Site, choose CFG:SELECT:1–10 if needed, scan the exact Customer Site and Confirm. For a consolidated Plan, select the exact customer scope; one Plan can cover several stops. Loaded quantities are reused without re-entry. NEXT_MATERIALS / PREVIOUS_MATERIALS page Plans; PREPARED_DELIVERY_SOURCE starts another selection; PREPARED_DELIVERY_CAMERA opens camera; CANCEL exits safely. Continue with the existing allocation confirmation, Delivery Note and proof workflow. FEFO / FIFO Isolation: CFG:CMD:STOCK_ISOLATION opens the action. Scan a tag/bin, select CFG:SELECT:1–10 if several targets, scan CFG:CMD:ISOLATE_STOCK or CFG:CMD:RELEASE_STOCK, reason and CFG:CMD:CONFIRM. CFG:CMD:ISOLATION_SOURCE arms another source; Next/Previous Material Choices page targets; Cancel exits. Bin isolation covers future loads until released. Tag isolation follows stock splits/replacements. Batch isolation remains independent. Only an unrestricted Supervisor with Override permission may change rules. Explicit scans still require normal validity. Release Stock Tag: CFG:CMD:RELEASE_CONTAINER_STOCK. Source container/tag, numbered fill if needed, Material Qty, unused Main tag for internal or partial releases, reason, Confirm. Whole physical tags can keep their current tag. No destination bin is required; stock remains in the same warehouse, and certificates/expiry stay with it. Camera and Tab/Enter scans work. Intermediate Hopper WIP uses Recover Hopper. Move / Repack: tablets can use Scan with Camera, Scan Source with Camera, Scan Destination with Camera and Scan New Tag with Camera. CFG:CMD:REPACK_CAMERA opens the general camera. Destination requires an existing reusable bin; unused registered stock labels go in Optional New Preprinted Main Tag after an empty bin is selected. Scanners may end each code with Tab or Enter, including the global open command. Keep scanning in the dialog Scanner field; a blank Tab or Shift-Tab retains normal navigation. Scan CFG:CMD:MOVE_CONTAINER_STOCK, source Stock Tag or container, CFG:SELECT:1–10 if several fills, CFG:QTY:MATERIAL:n, destination container, numbered destination choice if needed, reason, then CFG:CMD:CONFIRM. Existing destination stock uses its current tag and combines quantities. For an empty destination only, CFG:CMD:REPACK_NEW_TAG arms a new unused Main Stock Tag. CFG:CMD:REPACK_SOURCE, REPACK_DESTINATION and REPACK_REASON re-arm those fields. NEXT_MATERIALS / PREVIOUS_MATERIALS page choices; CANCEL closes safely. An unacknowledged move remains locked for its original operator to retry, including after reopening or refresh. Print these commands from Kanban Operator → Scanner Command Labels. Intermediate Hopper WIP uses Recover Hopper."));
	}

    async function open_reservations(command=null) {
        if(active_reservations)return typeof command==='string'?active_reservations.scan(command):active_reservations.focus();
        if(opening_reservations)return;
        if(!state.operator||!state.token)return scanner_error(__("Scan your operator QR first."));
        if([active_route_count_action,active_dispatch_review,active_delivery_action,active_repack,active_isolation,active_loose_tag].some(Boolean))return focus_scanner();
        const requestedToken=state.token, requestedEmployee=state.operator.employee;
        opening_reservations=true;
        try{
            await frappe.require('/assets/cfg_kanban/js/reservation_inspection.js');
            if(state.token!==requestedToken||state.operator?.employee!==requestedEmployee)return;
            active_reservations=window.cfg_reservations.open({frappe,
                token:()=>state.token, employee:()=>state.operator?.employee,
                initialScan:state.lookup?.handling_unit?.name||state.lookup?.identity?.visible_code||'', translate:__, errorMessage:server_error_message,
                notify:message=>frappe.show_alert({message:frappe.utils.escape_html(message),indicator:'orange'}),nonce:unique_token,
                onOpenWork:scan=>{frappe.route_options={cfg_reservation_owner_card:scan};frappe.set_route('kanban-operator');},
                onClose:async({changed})=>{
                    active_reservations=null;
                    const original=state.lookup?.handling_unit?.name;
                    if(changed&&original&&state.token===requestedToken&&state.operator?.employee===requestedEmployee){
                        try{const r=await frappe.call({method:'cfg_kanban.api.logistics.lookup_logistics_tag',args:{scan_value:state.lookup.handling_unit.visible_code,operator_session_token:requestedToken}});
                            if(state.token===requestedToken&&state.lookup?.handling_unit?.name===original){state.lookup=r.message;render_lookup();}}
                        catch(_){scanner_error(__("Release was confirmed. Rescan the tag/bin to refresh its balance."));}
                    }
                    focus_scanner();}});
            await active_reservations?.ready;
            if(typeof command==='string'&&command.toUpperCase()!=='CFG:CMD:RESERVATIONS')await active_reservations?.scan(command);
        }catch(_){scanner_error(__("Reservations could not open. Refresh the browser and try again."));}
        finally{opening_reservations=false;}
    }

	async function process_scan(value) {
		const $input = $scanner.find(".logistics-scan-input");
		const raw = String(value || $input.val() || "").trim(); $input.val("");
		if (!raw) return focus_scanner();
        if(active_loose_tag){if(!state.operator||!state.token){active_loose_tag.close();return focus_scanner();}return active_loose_tag.scan(raw);}
        if(opening_loose_tag)return scanner_error(__('Wait for Loose Tag packing to open.'));
		if (active_reservations) return active_reservations.scan(raw);
		if (opening_reservations) return scanner_error(__("Wait for Reservations to open."));
		if (active_route_count_action) return active_route_count_action.scan(raw);
		if (active_dispatch_review) return active_dispatch_review.scan(raw);
		if (opening_dispatch_review) return scanner_error(__("Wait for Dispatch Review to open."));
		if (active_delivery_action) return active_delivery_action.scan(raw);
		if (opening_delivery_action) return scanner_error(__("Wait for the delivery action to open."));
		if (active_route_delivery) return active_route_delivery.scan(raw);
		if (opening_route_delivery) return scanner_error(__("Wait for Open Route to open, then scan again."));
		if (active_prepared_delivery) return active_prepared_delivery.scan(raw);
		if (opening_prepared_delivery) return scanner_error(__("Wait for Prepared Delivery to open, then scan again."));
		if (active_isolation) return active_isolation.scan(raw);
		if (opening_isolation) return scanner_error(__("Wait for Isolation to open, then scan again."));
		if (active_repack) return active_repack.scan(raw);
		if (opening_repack) return scanner_error(__("Wait for Move / Repack to open, then scan again."));
		if (globalThis.cfg_field_ui?.command(raw, {employee: state.operator?.employee})) return;
        if(['CFG:CMD:PACK_LOOSE_TAG','CFG:CMD:CANCEL_LOOSE_TAG'].includes(raw.toUpperCase())||raw.startsWith('CFG:LOOSE:'))return open_loose_tag(raw);
        if (raw.toUpperCase() === 'CFG:CMD:RESERVATIONS' || raw.toUpperCase().startsWith('CFG:CMD:RESERVATION_')) return open_reservations(raw);
        const countCommand=raw.toUpperCase();
        if(countCommand==='CFG:CMD:START_ROUTE_COUNT')return reconciliation_dialog();
        if(countCommand.startsWith('CFG:CMD:ROUTE_COUNT_')&&!state.reconciliation)return scanner_error(__('Open a Route Stock Count first.'));
        if(countCommand==='CFG:CMD:ROUTE_COUNT_SCAN'){
            if(!state.reconciliation?.can_count)return scanner_error(__('Open an active Route Stock Count first.'));
            state.scan_mode='reconciliation';render_reconciliation();update_scanner_state();return focus_scanner();
        }
        if(countCommand==='CFG:CMD:ROUTE_COUNT_LOOSE')return loose_count_dialog();
        if(countCommand==='CFG:CMD:ROUTE_COUNT_EVALUATE')return evaluate_reconciliation();
        if(countCommand==='CFG:CMD:ROUTE_COUNT_CLOSE')return close_reconciliation_dialog();
		if(raw.toUpperCase() === 'CFG:CMD:PLAN_FOLLOW_ON_TRIP'){frappe.route_options={cfg_follow_on:true};return frappe.set_route('kanban-trip-handover');}
		if (["CFG:CMD:TRIP_HANDOVER","CFG:CMD:HANDOVER_NEXT_STEP"].includes(raw.toUpperCase())) return frappe.set_route("kanban-trip-handover");
		if (raw.toUpperCase() === "CFG:CMD:HELP") return repack_scanner_help();
		if (["CFG:CMD:VIEW_LORRY_ROUTE","CFG:CMD:EDIT_ROUTE_SEQUENCE"].includes(raw.toUpperCase())) return open_lorry_route(raw.toUpperCase().includes("EDIT_")?"editor":"driver",state.lookup?.dispatch_plan?{plan:state.lookup.dispatch_plan.name}:{});
		if (raw.toUpperCase() === "CFG:CMD:VIEW_RETURN_QC_MONITOR") return frappe.set_route("kanban-return-qc");
		if (raw.toUpperCase() === "CFG:CMD:DIRECT_CUSTOMER_RETURN") return open_direct_customer_return();
		const reviewCommands={CLOSE_DISPATCH_PLAN:"close",RECOVER_DISPATCH:"recovery",REVIEW_DISPATCH:"begin",FINISH_DISPATCH_REVIEW:"finish",HOLD_DISPATCH_REVIEW:"hold",RESUME_DISPATCH_REVIEW:"resume"};
		const reviewMode=reviewCommands[raw.toUpperCase().replace(/^CFG:CMD:/,"")];
		if (raw.toUpperCase().startsWith("CFG:CMD:") && reviewMode) return open_dispatch_review(reviewMode,
			state.lookup?.dispatch_plan?.name || state.lookup?.delivery_session?.dispatch_plan || null);
		const routeCommands={START_ROUTE_DELIVERY:"visit",PLAN_ROUTE_STOP:"plan",APPROVE_ROUTE_ORDER:"approve",SKIP_ROUTE_STOP:"skip",ALLOCATE_ROUTE_STOCK:"stock"};
		const routeMode=routeCommands[raw.toUpperCase().replace(/^CFG:CMD:/,"")];
		if (raw.toUpperCase().startsWith("CFG:CMD:") && routeMode) return open_route_action(routeMode,
			state.lookup?.dispatch_plan?.name || state.lookup?.delivery_session?.dispatch_plan || null,
			state.lookup?.customer_site?.site_code || null);
		if (raw.toUpperCase()==="CFG:CMD:ROUTE_CAMERA") {await open_route_action();return active_route_delivery?.scan(raw);}
		if (["CFG:CMD:START_PREPARED_DELIVERY","CFG:CMD:START_WAREHOUSE_DELIVERY"].includes(raw.toUpperCase())) return open_prepared_delivery(
			state.lookup?.dispatch_plan?.name || null, state.lookup?.customer_site?.site_code || null);
		const customerActions={VERIFY_DELIVERY_GOODS:verify_delivery_goods,CONFIRM_CUSTOMER_ALLOCATION:confirm_delivery_allocations,CREATE_CUSTOMER_DELIVERY_NOTE:prepare_customer_delivery_note,
			CAPTURE_DELIVERY_PROOF:open_delivery_proof,ACKNOWLEDGE_PICKUP:open_delivery_proof};
		const customerAction=customerActions[raw.toUpperCase().replace(/^CFG:CMD:/,"")];
		if (raw.toUpperCase().startsWith("CFG:CMD:") && customerAction) {
			const delivery=state.lookup?.delivery_session;
			if (!delivery) return scanner_error(__("Open the Customer Delivery Session first."));
			if (raw.toUpperCase()==="CFG:CMD:ACKNOWLEDGE_PICKUP" && delivery.fulfilment_mode!=="Customer Pickup") return scanner_error(__("Select a Customer Pickup Session."));
			return customerAction(delivery);
		}
		if (raw.toUpperCase() === "CFG:CMD:PREPARED_DELIVERY_CAMERA") {
			await open_prepared_delivery(); return active_prepared_delivery?.scan(raw);
		}
		if (raw.toUpperCase() === "CFG:CMD:MOVE_CONTAINER_STOCK") return open_container_repack();
		if (raw.toUpperCase() === "CFG:CMD:RELEASE_CONTAINER_STOCK") return open_container_repack(null,true);
		if (raw.toUpperCase() === "CFG:CMD:REPACK_CAMERA") {
			await open_container_repack();
			return active_repack?.scan(raw);
		}
		if (raw.toUpperCase() === "CFG:CMD:STOCK_ISOLATION") return open_stock_isolation();
		if (raw.toUpperCase() === "CFG:CMD:ISOLATE_STOCK") return open_stock_isolation(null,1);
		if (raw.toUpperCase() === "CFG:CMD:RELEASE_STOCK") return open_stock_isolation(null,0);
		const home_command = home_point_scan_command(raw);
		if (home_command) {
			if (!state.token) return scanner_error(__("Identify an operator before scanning a home point."));
			return home_point_command(home_command);
		}
		const operator = operator_token(raw);
		if (!state.token || operator) return login_operator(operator || raw);
		if (state.scan_mode === "dispatch-plan-vehicle" && state.lookup?.dispatch_plan) {
			return claim_dispatch_plan_vehicle(state.lookup.dispatch_plan, raw);
		}
		if (/^KMF-/i.test(raw)) return open_manifest(raw);
		if (/^KREC-/i.test(raw)) return open_reconciliation(raw);
		if (/^DPL-/i.test(raw)) return open_dispatch_plan(raw);
		if (state.scan_mode === "delivery") return delivery_allocation_scan(raw);
		if (state.scan_mode === "reconciliation") return reconciliation_scan(raw);
		if (state.scan_mode === "dispatch-plan-tag") return reserve_dispatch_plan_tag(raw);
		if (state.scan_mode === "lookup") return lookup_tag(raw);
		if (!state.manifest) return scanner_error(__("No Manifest is armed for transaction scanning."));
		const receipt_mode = state.scan_mode === "receipt";
		const method = receipt_mode ? "scan_receipt_tag" : "scan_dispatch_tag";
		try {
			const response = await frappe.call({ method: `cfg_kanban.api.logistics.${method}`, args: {
				manifest_name: state.manifest.name, scan_value: raw, event_token: unique_token(),
				operator_session_token: state.token,
			}, freeze: true, freeze_message: receipt_mode ? __("Confirming receipt tag...") : __("Adding dispatch tag...") });
			state.manifest = response.message; render_active(); await refresh_list();
			$scanner.find(".scanner-message").html(`<small class="text-success">${__("Tag accepted: {0}", [frappe.utils.escape_html(raw)])}</small>`);
		} catch (error) {
			scanner_error(server_error_message(error, __("Tag was not accepted.")));
		}
		focus_scanner();
	}

	async function lookup_tag(raw) {
		const token = state.token, epoch = ++state.lookup_epoch;
		const current = () => is_current_panel() && state.token === token && localStorage.getItem(session_key) === token && state.lookup_epoch === epoch;
		try {
			const response = await frappe.call({
				method: "cfg_kanban.api.logistics.lookup_logistics_tag",
				args: { scan_value: raw, operator_session_token: token },
				freeze: true,
				freeze_message: __("Looking up tag status..."),
			});
			if (!current()) return;
			if (state.lookup?.home_point_contents?.location_card !== response.message.home_point_contents?.location_card) state.home_point_page = 0;
			state.lookup = response.message; render_lookup();
			if (state.lookup.transfer_manifest?.name) await open_manifest(state.lookup.transfer_manifest.name, { keep_lookup: true });
			else if (state.lookup.preferred_manifest) await open_manifest(state.lookup.preferred_manifest, { keep_lookup: true });
			else clear_manifest_view({ keep_lookup: true });
			if (state.lookup.dispatch_operations?.auto_selected_profile &&
				!(state.lookup.dispatch_operations.plans || []).length && state.operator?.can_start) {
				const selected = (state.lookup.dispatch_operations.profiles || []).find((profile) =>
					profile.name === state.lookup.dispatch_operations.auto_selected_profile);
				if (selected) window.setTimeout(() => create_dispatch_plan_dialog(selected), 0);
			}
			$scanner.find(".scanner-message").html(`<small class="text-success">${__("Status loaded: {0}", [frappe.utils.escape_html(raw)])}</small>`);
		} catch (error) {
			if (!current()) return;
			scanner_error(server_error_message(error, __("Tag status could not be loaded.")));
		}
		focus_scanner();
	}

	async function open_manifest(name, options) {
		state.scan_mode = "lookup";
		if (!options?.keep_lookup) { state.lookup = null; render_lookup(); }
		try {
			const response = await frappe.call({ method: "cfg_kanban.api.logistics.get_manifest", args: {
				manifest_name: name, operator_session_token: state.token,
			} });
			state.manifest = response.message;
			if (options?.restore && TERMINAL_STATES.has(state.manifest.state)) {
				localStorage.removeItem(last_manifest_key);
				state.manifest = null;
				render_active(); await prime_live_revision(); focus_scanner(); return false;
			}
			localStorage.setItem(last_manifest_key, state.manifest.name);
			render_active();
			await prime_live_revision();
			if (options?.scroll_to_active) scroll_manifest_into_view(state.manifest.name);
			else focus_scanner();
			return true;
		} catch (error) {
			localStorage.removeItem(last_manifest_key); state.manifest = null; render_active();
			await prime_live_revision();
			if (!options?.quiet) scanner_error(__("Manifest could not be opened for this operator."));
			return false;
		}
	}

	function scroll_manifest_into_view(manifest_name) {
		const card = $active.find(".cfg-logistics-manifest").get(0);
		if (!card) return;
		card.style.scrollMarginTop = `${Math.ceil($sticky.outerHeight() || 0) + 12}px`;
		$(card).addClass("cfg-manifest-just-loaded");
		$scanner.find(".scanner-message").html(
			`<small class="text-success">${__("Manifest loaded: {0}", [frappe.utils.escape_html(manifest_name)])}</small>`
		);
		window.requestAnimationFrame(() => card.scrollIntoView({ behavior: "smooth", block: "start" }));
		window.setTimeout(() => $(card).removeClass("cfg-manifest-just-loaded"), 1800);
	}

	function new_manifest_dialog() {
		if (!state.token) return identify_operator();
		const options = state.routes.filter((route) => route.can_dispatch);
		if (!options.length) {
			const assigned = (state.operator.responsibilities || []).join(", ") || __("None");
			return frappe.msgprint({ title: __("No Dispatch Route Assigned"), indicator: "orange",
				message: __("No active Logistics Route authorizes this operator for dispatch. Active Kanban Role: {0}. Responsible Roles: {1}.",
					[state.operator.kanban_role || "-", assigned]) });
		}
		const dialog = new frappe.ui.Dialog({ title: __("New Movement Manifest"), fields: [
			{ fieldname: "route", label: __("Logistics Route"), fieldtype: "Select", reqd: 1,
				options: options.map((route) => route.name).join("\n") },
		], primary_action_label: __("Create Manifest"), primary_action: async (values) => {
			const response = await frappe.call({ method: "cfg_kanban.api.logistics.create_manifest", args: {
				logistics_route: values.route, event_token: unique_token(), operator_session_token: state.token,
			}, freeze: true });
			dialog.hide(); state.manifest = response.message; state.scan_mode = "lookup";
			localStorage.setItem(last_manifest_key, state.manifest.name);
			render_active(); await refresh_list(); focus_scanner();
		} }); dialog.show();
	}

	function set_scan_mode(mode) {
		if (!state.manifest) return scanner_error(__("Select a Manifest before arming transaction scanning."));
		if (mode === "dispatch" && !(state.manifest.can_dispatch && state.manifest.state === "Draft")) {
			return scanner_error(__("This Manifest is not available for dispatch scanning."));
		}
		if (mode === "receipt" && !state.manifest.can_receive) {
			return scanner_error(__("This operator or Manifest is not available for receipt scanning."));
		}
		state.scan_mode = mode; render_active(); focus_scanner();
	}

	function clear_manifest_view(options) {
		state.scan_mode = "lookup"; state.manifest = null; state.dispatch_plan_line = null;
		localStorage.removeItem(last_manifest_key);
		if (!options?.keep_lookup) { state.lookup_epoch += 1; state.home_point_page = 0; state.lookup = null; render_lookup(); }
		render_active(); prime_live_revision(); focus_scanner();
	}

	async function remove_line(line_name, unit) {
		const response = await frappe.call({ method: "cfg_kanban.api.logistics.remove_dispatch_tag", args: {
			manifest_name: state.manifest.name, line_name, handling_unit: unit,
			operator_session_token: state.token,
		} }); state.manifest = response.message; render_active(); await refresh_list(); focus_scanner();
	}

	function prepare_manifest() {
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before preparing the Manifest."));
		frappe.confirm(__("Reserve every scanned tag for this Manifest?"), async () => {
			await manifest_action("prepare_manifest", __("Preparing Manifest..."));
		});
	}

	function use_untagged_stock() {
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before selecting untagged ERP stock."));
		frappe.confirm(__("Use the Transfer Card quantity as ordinary ERP warehouse stock without creating a physical tag?"), async () => {
			await manifest_action("use_untagged_transfer_stock", __("Adding ERP stock line..."));
		});
	}

	async function confirm_dispatch() {
		if (state.dispatch_busy || !state.manifest) return;
		state.dispatch_busy = true;
		const manifest_name = state.manifest.name, token = state.token;
		try {
			const internal = state.manifest.manifest_type === "Internal Warehouse Transfer";
			const document_label = state.manifest.non_stock_operational_tracking ?
				__("Kanban Movement") : internal ? __("Stock Entry") : __("Delivery Note");
			const post = async (extra) => {
				if (state.token !== token || localStorage.getItem(session_key) !== token ||
					state.manifest?.name !== manifest_name || !is_current_panel()) {
					return dispatch_failure(new Error(__("Manifest or operator changed. Close this confirmation and review the current Manifest.")));
				}
				return manifest_action("confirm_dispatch", __("Creating {0}...", [document_label]), extra);
			};
			const response = await frappe.call({
				method: "cfg_kanban.api.logistics.get_dispatch_requirements",
				args: { manifest_name: state.manifest.name, operator_session_token: state.token },
				freeze: true,
				freeze_message: __("Checking {0} requirements...", [document_label]),
			});
			const checked = await wait_dispatch(response.message, manifest_name, token);
			const requirements = checked.fields || [];
			if (!requirements.length) {
				return frappe.confirm(internal ?
					(state.manifest.non_stock_operational_tracking ?
						__("Confirm physical tagged movement? This non-stock Item will update only the Kanban Handling Unit ledger and location.") :
						__("Confirm physical movement and create the ERPNext Material Transfer Stock Entry?")) :
					__("Confirm physical dispatch and create the source-company Delivery Note?"), async () => {
					await post();
				});
			}
			const fields = requirements.map((row, index) => {
				if (row.scope === "table") {
					return {
						fieldname: `required_erp_${index}`,
						label: __(row.label),
						fieldtype: "Table",
						options: row.options,
						reqd: 1,
						data: row.default || [],
						in_place_edit: true,
						fields: (row.fields || []).map((column) => ({
							fieldname: column.fieldname,
							label: __(column.label),
							fieldtype: column.fieldtype,
							options: column.options,
							default: column.default,
							reqd: column.reqd ? 1 : 0,
							in_list_view: 1,
							columns: 2,
						})),
						description: __("Add one or more rows. Percentage allocations must total 100%."),
					};
				}
				return {
					fieldname: `required_erp_${index}`,
					label: __(row.label),
					fieldtype: row.fieldtype,
					options: row.options,
					default: row.default,
					reqd: 1,
					description: __("Required ERP document value"),
				};
			});
			const dialog = new frappe.ui.Dialog({
				title: __("Required {0} Details", [document_label]),
				fields,
				primary_action_label: __("Confirm Dispatch"),
				primary_action: async (values) => {
					const required_erp_inputs = { parent: {}, tables: {} };
					requirements.forEach((row, index) => {
						const value = values[`required_erp_${index}`];
						if (row.scope === "table") {
							required_erp_inputs.tables[row.fieldname] = value || [];
							return;
						}
						if (row.scope === "parent") {
							required_erp_inputs.parent[row.fieldname] = value;
							return;
						}
						if (!required_erp_inputs.tables[row.table_field]) required_erp_inputs.tables[row.table_field] = [];
						if (!required_erp_inputs.tables[row.table_field][row.row_index]) required_erp_inputs.tables[row.table_field][row.row_index] = {};
						required_erp_inputs.tables[row.table_field][row.row_index][row.fieldname] = value;
					});
					dialog.hide();
					await post({
						required_erp_inputs: JSON.stringify(required_erp_inputs),
					});
				},
			});
			dialog.show();
		} catch (error) {
			dispatch_failure(error);
		} finally {
			state.dispatch_busy = false;
			focus_scanner();
		}
	}

	function confirm_receipt() {
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop receipt scanning before confirming receipt."));
		const internal = state.manifest.manifest_type === "Internal Warehouse Transfer";
		frappe.confirm(internal ?
			(state.manifest.non_stock_operational_tracking ?
				__("Confirm every tagged non-stock item was received at the destination Warehouse?") :
				__("Confirm receipt at the destination Warehouse and create the transit receipt Stock Entry?")) :
			__("Confirm all scanned tags were received and create the destination Purchase Receipt?"), async () => {
			await manifest_action("confirm_receipt", state.manifest.non_stock_operational_tracking ?
				__("Confirming tagged receipt...") : internal ? __("Creating receipt Stock Entry...") : __("Creating Purchase Receipt..."));
		});
	}

	function cancel_manifest() {
		if (state.scan_mode !== "lookup") return scanner_error(__("Stop transaction scanning before cancelling the Manifest."));
		const failed_dispatch = state.manifest.can_cancel_failed_dispatch;
		frappe.prompt([{ fieldname: "reason", label: __("Cancellation Reason"), fieldtype: "Small Text", reqd: 1 }],
			async (values) => { await manifest_action("cancel_manifest", __("Cancelling Manifest..."), { reason: values.reason }); },
			failed_dispatch ? __("Cancel Failed Dispatch") : __("Cancel Movement Manifest"),
			failed_dispatch ? __("Cancel Failed Dispatch") : __("Cancel Manifest"));
	}

	async function manifest_action(method, message, extra) {
		const posting = method === "confirm_dispatch";
		if (posting && state.dispatch_busy) return;
		if (posting) { state.dispatch_busy = true; $active.find(".confirm-dispatch").prop("disabled", true); }
		const manifest_name = state.manifest.name, token = state.token;
		try {
			const response = await frappe.call({ method: `cfg_kanban.api.logistics.${method}`, args: {
				manifest_name: state.manifest.name, event_token: unique_token(), operator_session_token: state.token,
				...(extra || {}),
			}, freeze: true, freeze_message: message });
			const value = await wait_dispatch(response.message, manifest_name, token);
			if (posting && (state.token !== token || state.manifest?.name !== manifest_name)) return;
			if (response.message?._cfg_dispatch_bridge) {
				const current = await frappe.call({method: "cfg_kanban.api.logistics.get_manifest",
					args: {manifest_name, operator_session_token: token}});
				if (state.token !== token || state.manifest?.name !== manifest_name) return;
				state.manifest = current.message;
			} else state.manifest = value;
			if (TERMINAL_STATES.has(state.manifest.state)) localStorage.removeItem(last_manifest_key);
			else localStorage.setItem(last_manifest_key, state.manifest.name);
			if ((state.scan_mode === "dispatch" && state.manifest.state !== "Draft") ||
				(state.scan_mode === "receipt" && !state.manifest.can_receive)) state.scan_mode = "lookup";
			render_active(); await refresh_list(); focus_scanner();
		} catch (error) {
			if (!posting) throw error;
			// Read back the original Manifest after a lost/failed posting response.
			// This is never a retry of the stock mutation.
			if (state.token === token && state.manifest?.name === manifest_name) {
				try {
					const current = await frappe.call({method: "cfg_kanban.api.logistics.get_manifest",
						args: {manifest_name, operator_session_token: token}});
					if (state.token === token && state.manifest?.name === manifest_name) { state.manifest = current.message; render_active(); }
				} catch (_) { /* Preserve the original dispatch error and request. */ }
			}
			dispatch_failure(error);
		} finally {
			if (posting) { state.dispatch_busy = false; $active.find(".confirm-dispatch").prop("disabled", false); }
			focus_scanner();
		}
	}

	function dispatch_failure(error) {
		const message = server_error_message(error,
			__("Dispatch was not completed. Review the Manifest and its ERP Command before retrying."));
		scanner_error(message);
		frappe.msgprint({title: __("Dispatch needs review"), indicator: "red", message: frappe.utils.escape_html(message)});
	}

	async function wait_dispatch(value, manifest_name, token) {
		if (!value?._cfg_dispatch_bridge) return value;
		const job_name = value.job_name;
		for (let attempt = 0; attempt < 90; attempt++) {
			if (state.token !== token || localStorage.getItem(session_key) !== token ||
				state.manifest?.name !== manifest_name || !is_current_panel()) {
				throw new Error(__("View or operator changed. Reopen the Manifest to review the recorded dispatch; do not start another posting."));
			}
			if (value.state === "Completed" && Object.prototype.hasOwnProperty.call(value, "value")) return value.value;
			if (["Failed", "Cancelled"].includes(value.state)) throw new Error(`${value.message} (${job_name})`);
			$scanner.find(".scanner-message").text(__("ERP dispatch request {0}: {1}. Waiting for the recorded request...", [job_name, value.state]));
			await new Promise(resolve => setTimeout(resolve, attempt < 5 ? 250 : 1000));
			const next = await frappe.call({method: "cfg_kanban.services.dispatch_posting_bridge.result",
				args: {job_name, operator_session_token: token}});
			value = next.message;
		}
		throw new Error(__("ERP dispatch request {0} is still pending. Reopen the same Manifest to review its command; do not post a second transfer.", [job_name]));
	}

	async function refresh_list(prime_revision = true, apply_guard = () => true) {
		const response = await frappe.call({ method: "cfg_kanban.api.logistics.get_logistics_console",
			args: { operator_session_token: state.token } });
		if (!apply_guard()) return false;
		state.routes = response.message.routes || []; state.manifests = response.message.manifests || [];
		state.recent_manifests = response.message.recent_manifests || [];
		state.internal_transfers = response.message.internal_transfers || [];
		state.delivery_sessions = response.message.delivery_sessions || [];
		state.return_cases = response.message.return_cases || [];
		state.vehicle_warehouses = response.message.vehicle_warehouses || [];
		state.open_reconciliations = response.message.open_reconciliations || [];
		state.recent_reconciliations = response.message.recent_reconciliations || [];
		state.can_reconcile = Boolean(response.message.can_reconcile);
		render_list();
		if (prime_revision) await prime_live_revision();
		return true;
	}

	async function prime_live_revision() {
		try {
			const response = await frappe.call({ method: "cfg_kanban.api.logistics.get_logistics_live_revision",
				args: { operator_session_token: state.token,
					selected_warehouse: state.lookup?.warehouse_operations?.warehouse, selected_manifest: state.manifest?.name || null }, error: () => {} });
			state.live_revision = response.message?.revision || state.live_revision;
		} catch (_live_error) { /* A later background check will establish the revision. */ }
	}

	function identify_operator() {
        active_reservations?.close();
		if (frappe.ui && frappe.ui.Scanner) return camera_operator();
		credential_dialog();
	}

	function camera_operator() {
		new frappe.ui.Scanner({ dialog: true, multiple: false, on_scan(data) {
			login_operator(operator_token(String(data.decodedText || "").trim()) || String(data.decodedText || "").trim());
		} });
	}

	function credential_dialog() {
		const dialog = new frappe.ui.Dialog({ title: __("Identify Logistics Operator"), fields: [
			{ fieldname: "token", label: __("Operator Credential"), fieldtype: "Data", reqd: 1 },
			{ fieldname: "pin", label: __("PIN"), fieldtype: "Password" },
			{ fieldname: "station", label: __("Terminal / Station"), fieldtype: "Data",
				default: localStorage.getItem("cfg_kanban_station") || "" },
		], primary_action_label: __("Continue"), primary_action: async (values) => {
			await login_operator(values.token, values.pin, values.station); dialog.hide();
		} }); dialog.show();
	}

	async function login_operator(token, pin, station) {
		try {
			const response = await frappe.call({ method: "cfg_kanban.api.operator.login_operator", args: {
				token, pin, station: station || localStorage.getItem("cfg_kanban_station") || "",
			}, freeze: true, freeze_message: __("Identifying operator...") });
			state.token = response.message.session_token; localStorage.setItem(session_key, state.token);
			if (station) localStorage.setItem("cfg_kanban_station", station);
			state.manifest = null; state.reconciliation = null; state.lookup = null;
			state.scan_mode = "lookup"; state.dispatch_plan_line = null; await load();
		} catch (error) { scanner_error(__("Operator identification failed.")); }
	}

	async function end_session() {
		if (state.token) await frappe.call({ method: "cfg_kanban.api.operator.logout_operator",
			args: { operator_session_token: state.token } });
		clear_session(); show_login();
	}

	function clear_session(expected_token) {
        active_reservations?.close();
		const stored_token = localStorage.getItem(session_key);
		if (!expected_token) globalThis.cfg_operator_session?.clearEnd(localStorage);
		if (!expected_token || stored_token === expected_token) localStorage.removeItem(session_key);
		state.token = null; state.loose_tag_action?.close(); state.operator = null;
		state.routes = []; state.manifests = []; state.recent_manifests = []; state.internal_transfers = [];
		state.delivery_sessions = []; state.return_cases = [];
		state.vehicle_warehouses = []; state.open_reconciliations = []; state.recent_reconciliations = [];
		state.can_reconcile = false; state.manifest = null; state.reconciliation = null;
		state.lookup = null; state.scan_mode = "lookup"; state.dispatch_plan_line = null;
		state.live_revision = null;
	}

	function camera_scan() {
		if (!(frappe.ui && frappe.ui.Scanner)) return frappe.msgprint(__("Camera scanning is unavailable. Use the scanner field."));
		new frappe.ui.Scanner({ dialog: true, multiple: false, on_scan(data) {
			process_scan(String(data.decodedText || "").trim());
		} });
	}

	function operator_token(value) {
		try { const url = new URL(value); return new URLSearchParams(url.hash.replace(/^#/, "")).get("operator"); }
		catch (error) { return null; }
	}

	function route_scan_value() {
		const route = frappe.get_route();
		return route && route[0] === "kanban-logistics" && route[1] ? decodeURIComponent(route[1]) : null;
	}

	function update_scanner_state() {
		let label = __("Operator required"); let colour = "orange";
		if (state.token) { label = __("Tag lookup ready"); colour = "blue"; }
		if (state.scan_mode === "dispatch" && state.manifest) { label = `${__("Dispatch")} → ${state.manifest.name}`; colour = "orange"; }
		if (state.scan_mode === "receipt" && state.manifest) { label = `${__("Receipt")} → ${state.manifest.name}`; colour = "green"; }
		if (state.scan_mode === "delivery" && state.lookup?.delivery_session) { label = `${__("Customer Allocation")} → ${state.lookup.delivery_session.name}`; colour = "orange"; }
		if (state.scan_mode === "reconciliation" && state.reconciliation) { label = `${__("Route Count")} → ${state.reconciliation.name}`; colour = "orange"; }
		if (state.scan_mode === "dispatch-plan-tag" && state.lookup?.dispatch_plan) {
			label = `${__("Dispatch Plan Stock")} → ${state.lookup.dispatch_plan.name}`; colour = "orange";
		}
		if (state.scan_mode === "dispatch-plan-vehicle" && state.lookup?.dispatch_plan) {
			label = `${__("Scan Lorry Card")} → ${state.lookup.dispatch_plan.name}`; colour = "orange";
		}
		$scanner.find(".scanner-state").removeClass("orange blue green red").addClass(colour).text(label);
	}

	function scanner_error(message) {
		const safe_message = frappe.utils.escape_html(message || __("Unexpected scanner error"));
		$scanner.find(".scanner-message").html(`<small class="text-danger">${safe_message}</small>`);
		frappe.show_alert({ message, indicator: "red" }, 6); focus_scanner();
	}

	function server_error_message(error, fallback) {
		if (error?.message && !String(error.message).includes("There was an error")) {
			return String(error.message);
		}
		const response = error?.responseJSON || error;
		if (response?._server_messages) {
			try {
				const messages = JSON.parse(response._server_messages)
					.map((value) => {
						const parsed = typeof value === "string" ? JSON.parse(value) : value;
						return parsed?.message || parsed;
					})
					.filter(Boolean);
				if (messages.length) return messages.join(" ");
			} catch (_ignored) { /* Fall through to the stable fallback. */ }
		}
		return fallback;
	}

	function focus_scanner() {
		if (active_reservations) return active_reservations.focus();
		if (active_loose_tag) return active_loose_tag.focus();
		if (active_route_count_action) return active_route_count_action.focus();
		if (active_dispatch_review) return active_dispatch_review.focus();
		if (active_delivery_action) return active_delivery_action.focus();
		if (active_isolation) return active_isolation.focus();
		if (active_repack) return active_repack.focus();
		if (window.matchMedia("(min-width: 768px) and (hover: hover)").matches)
			setTimeout(() => $scanner.find(".logistics-scan-input").trigger("focus").select(), 50);
	}

	function unique_token() {
		return window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID() :
			`${Date.now()}-${Math.random().toString(16).slice(2)}`;
	}

	function state_colour(value) {
		if (["Received", "Closed", "Ready for Vehicle", "Ready for Fulfilment", "Fulfilled", "Ready to Dispatch", "Loaded"].includes(value)) return "green";
		if (["Exception", "Hold"].includes(value)) return "red";
		if (["Awaiting Receipt", "Receipt Document Pending", "Awaiting Approval"].includes(value)) return "orange";
		if (value === "Cancelled") return "grey";
		return "blue";
	}

	function reconciliation_colour(value) {
		if (value === "Closed") return "green";
		if (value === "Variance") return "red";
		if (value === "Ready to Close") return "blue";
		if (value === "Cancelled") return "grey";
		return "orange";
	}

	function display_datetime(value) {
		if (!value) return "-";
		try { return frappe.datetime.prettyDate(value); }
		catch (error) { return String(value); }
	}

	const initial_scan = route_scan_value();
	install_live_updates();
	const initial_load = load().then(() => { if (is_current_panel() && initial_scan && state.token) return lookup_tag(initial_scan); });
	frappe.pages["kanban-logistics"].on_page_show = async () => {
		await initial_load;
		if (!is_current_panel()) return;
		if (sync_session_from_storage() || (state.token && !state.operator)) await load();
        if(frappe.route_options?.cfg_route_count_cmd){
            const command=frappe.route_options.cfg_route_count_cmd;delete frappe.route_options.cfg_route_count_cmd;
            if(sync_session_from_storage())await load();return process_scan(command);
        }
		if (frappe.route_options?.cfg_open_route_count) {
			delete frappe.route_options.cfg_open_route_count;
			if (sync_session_from_storage()) await load();
			return reconciliation_dialog();
		}
        if (frappe.route_options?.cfg_qc_return_case) {
            const request=frappe.route_options.cfg_qc_return_case;
            delete frappe.route_options.cfg_qc_return_case;
            state.lookup=null;render_lookup();
            try {
                await frappe.require('/assets/cfg_kanban/js/return_qc_monitor.js');
                await window.cfg_return_qc.handoff({request,
                    sync:async()=>{if(sync_session_from_storage())await load();},
                    token:()=>localStorage.getItem(session_key),operator:()=>state.operator,
                    active:()=>frappe.get_route()?.[0]==='kanban-logistics',
                    read:async(name,token)=>(await frappe.call({method:'cfg_kanban.services.return_qc_monitor.get_qc_case',
                        args:{scan_value:name,operator_session_token:token,interactive:1}})).message,
                    open:open_return_case});
            } catch(error) {
                $lookup.empty().text(window.cfg_return_qc?.message(error)||__('Refresh Customer Return QC and select the case again.'));
            } finally {focus_scanner();}
            return;
        }
		if (frappe.route_options?.cfg_driver_delivery_session) {
			const name=frappe.route_options.cfg_driver_delivery_session;
			delete frappe.route_options.cfg_driver_delivery_session;
			if (sync_session_from_storage()) await load();
			return open_delivery_session(name);
		}
		if (frappe.route_options?.cfg_lorry_route) {
			const mode=frappe.route_options.cfg_lorry_route,sheet=frappe.route_options.cfg_lorry_sheet;delete frappe.route_options.cfg_lorry_route;delete frappe.route_options.cfg_lorry_sheet;
			if (sync_session_from_storage()) await load();
			return open_lorry_route(mode,sheet?{sheet}:{});
		}
		if (frappe.route_options?.cfg_direct_customer_return) {
			delete frappe.route_options.cfg_direct_customer_return;
			if (sync_session_from_storage()) await load();
			return open_direct_customer_return();
		}
		if (frappe.route_options?.cfg_open_route_delivery) {
			const mode=frappe.route_options.cfg_route_action || "visit";
			delete frappe.route_options.cfg_open_route_delivery;delete frappe.route_options.cfg_route_action;
			if (sync_session_from_storage()) await load();
			return open_route_action(mode);
		}
		if (frappe.route_options?.cfg_dispatch_review_mode) {
			const mode=frappe.route_options.cfg_dispatch_review_mode;delete frappe.route_options.cfg_dispatch_review_mode;
			if (sync_session_from_storage()) await load();
			return open_dispatch_review(mode);
		}
		if (frappe.route_options?.cfg_customer_delivery_action) {
			const command=frappe.route_options.cfg_customer_delivery_action;delete frappe.route_options.cfg_customer_delivery_action;
			if (sync_session_from_storage()) await load();
			return process_scan(command);
		}
        if(frappe.route_options?.cfg_loose_tag){
            const scan=frappe.route_options.cfg_loose_tag;delete frappe.route_options.cfg_loose_tag;
            if(sync_session_from_storage())await load();
            return open_loose_tag(scan===true?null:scan);
        }
		if (frappe.route_options?.cfg_open_prepared_delivery) {
			delete frappe.route_options.cfg_open_prepared_delivery;
			if (sync_session_from_storage()) await load();
			return open_prepared_delivery();
		}
		if (frappe.route_options?.cfg_open_stock_isolation) {
			const sourceScan=frappe.route_options.cfg_isolation_source || null, action=frappe.route_options.cfg_isolation_action ?? null;
			delete frappe.route_options.cfg_open_stock_isolation;delete frappe.route_options.cfg_isolation_source;delete frappe.route_options.cfg_isolation_action;
			if (sync_session_from_storage()) await load();
			return open_stock_isolation(sourceScan,action);
		}
		if (!frappe.route_options?.cfg_open_container_repack) return;
		const use_camera = !!frappe.route_options.cfg_repack_camera, release = !!frappe.route_options.cfg_release_container_stock;
		delete frappe.route_options.cfg_open_container_repack;
		delete frappe.route_options.cfg_repack_camera;
		delete frappe.route_options.cfg_release_container_stock;
		if (sync_session_from_storage()) await load();
		await open_container_repack(null,release);
		if (use_camera) await active_repack?.scan("CFG:CMD:REPACK_CAMERA");
	};
};
