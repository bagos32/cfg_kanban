frappe.pages["kanban-operator"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Kanban Operator"),
		single_column: true,
	});

	const session_key = "cfg_kanban_operator_session";
	const command_print_key = "cfg_kanban_command_print_selection_v1";
	const live_poll_ms = 12000;
	const manual_scroll_guard_ms = 8000;
	const state = { context: null, operator: null, access: null,
		session_token: localStorage.getItem(session_key), awaiting_operator_scan: false,
		active_progress_dialog: null, active_material_trace_dialog: null,
		active_command_dialog: null, active_crew_dialog: null, active_certificate_dialog: null,
		pending_process_task: null, scanner_message: __("Scanner ready"),
		modal_scan_buffer: "", modal_scan_at: 0, live_revision: null,
		live_request: false, live_timer: null, live_checked_at: null,
		last_operator_interaction_at: 0, auto_scrolling: false, current_live_focus: null };
	const scan = page.add_field({
		label: __("Fixed scanner input — scan any card"),
		fieldtype: "Data",
		fieldname: "scan_token",
		change: () => process_scan(scan.get_value()),
	});
	page.set_primary_action(__("Find Card"), () => process_scan(scan.get_value()), "search");
	page.add_inner_button(__("Open Service Task Panel"), () => frappe.set_route("kanban-tasks"));
	page.add_inner_button(__("Open Logistics Panel"), () => frappe.set_route("kanban-logistics"));
	page.add_inner_button(__("Clear / Next Card (F3)"), clear_for_next_card);
	page.add_inner_button(__("Refresh Operator Session"), refresh_console);
	window.cfg_field_ui?.toolbar(page);
	const $sticky_header = $("<div class='cfg-operator-sticky-shell'></div>").appendTo(page.main);
	const $scanner_status = $(`<div class="cfg-scanner-status" aria-live="polite"></div>`)
		.appendTo($sticky_header);
	const $operator_identity = $("<div class='cfg-production-identity'></div>").appendTo($sticky_header);
	const $current_action = $("<div class='cfg-live-current-action'></div>")
		.appendTo($sticky_header).hide();
	const $root = $("<div class='cfg-kanban-operator cfg-active-work-region mt-3'></div>").appendTo(page.main);
	const $panel_switcher = $(`<div class="cfg-panel-switcher mt-3 mb-3">
		<div><strong>${__("Production Operator Panel")}</strong><small>${__("Use this panel for production cards, operations, and process tasks.")}</small></div>
		<div><button class="btn btn-primary btn-lg open-service-panel">${__("Open Service Task Panel")}</button>
		<button class="btn btn-info btn-lg open-logistics-panel">${__("Open Logistics Panel")}</button></div>
	</div>`).appendTo(page.main);
	$panel_switcher.find(".open-service-panel").on("click", () => frappe.set_route("kanban-tasks"));
	$panel_switcher.find(".open-logistics-panel").on("click", () => frappe.set_route("kanban-logistics"));

	const $card_camera = $(`<div class="cfg-kanban-card-camera mt-3 mb-3">
		<button class="btn btn-primary btn-lg btn-block">
			${__("Scan Kanban Card with Camera")}
		</button>
		<small class="text-muted d-block text-center mt-2">
			${__("Or paste/type the card number in the field above and select Find Card.")}
		</small>
	</div>`).appendTo(page.main).hide();
	$card_camera.find("button").on("click", scan_kanban_qr);
	page.add_inner_button(__("Switch Operator (F2)"), prepare_operator_switch, __("Operator Tools"));
	page.add_inner_button(__("End Operator Session (F8)"), confirm_end_operator_session, __("Operator Tools"));
	page.add_inner_button(__("Scan Operator QR"), scan_operator_qr, __("Operator Tools"));
	page.add_inner_button(__("Camera Scan (F4)"), scan_kanban_qr, __("Operator Tools"));
	page.add_inner_button(__("Scanner Help (F1)"), show_scanner_help, __("Operator Tools"));
	page.add_inner_button(__("Recover Hopper"), open_hopper_recovery, __("Operator Tools"));
    page.add_inner_button(__("Reservations / Consume Pending"), () => open_reservations(), __("Operator Tools"));
    page.add_inner_button(__("Production Resources"),()=>open_production_resource(),__("Operator Tools"));
	install_scanner_shortcuts();
	install_live_updates();

	async function load_console() {
		const response = await frappe.call({ method: "cfg_kanban.api.operator.get_console_access" });
		state.access = response.message;
		if (await consume_deep_link()) return;
		await restore_operator();
	}

	async function refresh_console() {
		await load_console();
		frappe.show_alert({ message: state.operator ? __("Operator session refreshed") : __("No active operator session"),
			indicator: state.operator ? "green" : "orange" });
		focus_scanner();
	}

	async function consume_deep_link() {
		const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
		const token = params.get("operator");
		if (!token) return false;
		window.history.replaceState({}, document.title, window.location.pathname + window.location.search);
		try {
			const response = await frappe.call({ method: "cfg_kanban.api.operator.login_operator", args: {
				token, station: localStorage.getItem("cfg_kanban_station") || "",
			}, freeze: true, freeze_message: __("Identifying operator...") });
			activate_operator(response.message);
			render();
		} catch (error) {
			show_operator_login(false, token);
		}
		return true;
	}

	function is_current_panel() {
		return frappe.get_route?.()?.[0] === "kanban-operator" && !document.hidden;
	}

	async function restore_operator() {
		if (!is_current_panel()) return;
		sync_session_from_storage();
		if (!state.session_token) return render();
		const requested_token = state.session_token;
		const epoch = state.restore_epoch = (state.restore_epoch || 0) + 1;
		const current = () => is_current_panel() && epoch === state.restore_epoch &&
			state.session_token === requested_token && localStorage.getItem(session_key) === requested_token;
		try {
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.operator_session_status",
				args: { operator_session_token: requested_token },
			});
			if (!current()) return;
			state.operator = response.message;
			render();
		} catch (error) {
			if (!current()) return;
			state.context = null;
			state.live_revision = null;
			state.current_live_focus = null;
			const verdict = await globalThis.cfg_operator_session?.confirmInvalid({ error, token: requested_token, current,
				call: async (method, args) => (await frappe.call({ method, args, error: () => {} })).message });
			if (!current()) return;
			if (verdict) {
				globalThis.cfg_operator_session.recordEnd(localStorage, verdict, "Production");
				clear_operator(requested_token);
				show_operator_login(false);
			} else {
				render();
				set_scanner_message(__("Could not refresh operator access. Retry Refresh Operator Session."), "red");
				frappe.show_alert({ message: __("Operator access could not be refreshed; the Kanban login was retained."), indicator: "red" });
			}
		}
	}

	function sync_session_from_storage() {
		const stored_token = localStorage.getItem(session_key);
		if (stored_token === state.session_token) return false;
		state.session_token = stored_token;
		state.operator = null;
		state.context = null;
		state.live_revision = null;
		state.current_live_focus = null;
		state.awaiting_operator_scan = false;
		$operator_identity.empty();
		$current_action.hide().empty();
		return true;
	}

	function clear_operator(expected_token) {
        state.active_reservations?.close();
		const stored_token = localStorage.getItem(session_key);
		if (!expected_token) globalThis.cfg_operator_session?.clearEnd(localStorage);
		if (!expected_token || stored_token === expected_token) localStorage.removeItem(session_key);
		state.session_token = null;
		state.operator = null;
		state.context = null;
		state.live_revision = null;
		state.current_live_focus = null;
		state.awaiting_operator_scan = false;
		$operator_identity.empty();
		$current_action.hide().empty();
	}

	function activate_operator(message) {
		clear_operator();
		state.session_token = message.session_token;
		state.operator = message.operator;
		localStorage.setItem(session_key, state.session_token);
	}

	async function end_operator_session() {
		if (state.session_token) {
			await frappe.call({ method: "cfg_kanban.api.operator.logout_operator",
				args: { operator_session_token: state.session_token }, freeze: true });
		}
		clear_operator();
		render();
		frappe.show_alert({ message: __("Operator session ended; ERP terminal remains signed in"), indicator: "green" });
		focus_scanner();
	}

	function confirm_end_operator_session() {
		frappe.confirm(
			__("End the active operator session on this terminal?"),
			end_operator_session,
			focus_scanner
		);
	}

	function prepare_operator_switch() {
        state.active_reservations?.close();
		state.awaiting_operator_scan = true;
		set_scanner_message(__("Scan the NEXT OPERATOR credential now"), "orange");
		focus_scanner();
	}

	function clear_for_next_card() {
        state.active_reservations?.close();
		scan.set_value("");
		state.context = null;
		state.live_revision = null;
		state.current_live_focus = null;
		state.awaiting_operator_scan = false;
		$current_action.hide().empty();
		set_scanner_message(__("Ready for next Kanban card"), "green");
		render();
		focus_scanner();
	}

	function show_operator_login(switching, scanned_token) {
		const dialog = new frappe.ui.Dialog({
			title: switching ? __("Switch Operator") : __("Operator Login"),
			fields: [
				{ fieldname: "token", label: __("Scan Operator QR"), fieldtype: "Data", reqd: 1,
					default: scanned_token || "", read_only: Boolean(scanned_token) },
				{ fieldname: "pin", label: __("PIN (if required)"), fieldtype: "Password" },
				{ fieldname: "station", label: __("Terminal / Station"), fieldtype: "Data",
					default: localStorage.getItem("cfg_kanban_station") || "" },
			],
			primary_action_label: __("Continue"),
			primary_action: async (values) => {
				const response = await frappe.call({ method: "cfg_kanban.api.operator.login_operator",
					args: values, freeze: true, freeze_message: __("Identifying operator...") });
				activate_operator(response.message);
				localStorage.setItem("cfg_kanban_station", values.station || "");
				dialog.hide();
				render();
				scan.set_focus();
			},
		});
		dialog.show();
		dialog.get_field("token").set_focus();
	}

	function show_development_proxy_login() {
		if (!(state.access && state.access.can_use_development_proxy)) return;
		const dialog = new frappe.ui.Dialog({
			title: __("Development Proxy Operator"),
			fields: [
				{ fieldname: "warning", fieldtype: "HTML", options:
					`<div class="alert alert-warning">${__("Development bypass: actions will be attributed to the selected Employee and Administrator. Do not enable this in production.")}</div>` },
				{ fieldname: "employee", label: __("Operate as Employee"), fieldtype: "Link",
					options: "Employee", reqd: 1, get_query: () => ({ filters: { status: "Active" } }) },
				{ fieldname: "station", label: __("Terminal / Station"), fieldtype: "Data",
					default: localStorage.getItem("cfg_kanban_station") || "" },
			],
			primary_action_label: __("Start Development Proxy Session"),
			primary_action: async (values) => {
				const response = await frappe.call({
					method: "cfg_kanban.api.operator.login_development_proxy",
					args: values,
					freeze: true,
					freeze_message: __("Starting development proxy session..."),
				});
				activate_operator(response.message);
				localStorage.setItem("cfg_kanban_station", values.station || "");
				dialog.hide();
				render();
			},
		});
		dialog.show();
	}

	function operator_token_from_scan(decoded_text) {
		const value = String(decoded_text || "").trim();
		if (!value) return "";
		try {
			const url = new URL(value, window.location.origin);
			return new URLSearchParams(url.hash.replace(/^#/, "")).get("operator") || value;
		} catch (error) {
			return value;
		}
	}

	async function login_scanned_operator(token) {
		try {
			const station = localStorage.getItem("cfg_kanban_station") || "";
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.login_operator",
				args: { token, station },
				freeze: true,
				freeze_message: __("Identifying operator..."),
			});
			activate_operator(response.message);
			render();
			scan.set_focus();
		} catch (error) {
			show_operator_login(Boolean(state.operator), token);
		}
	}

	function open_camera_scanner(on_scan) {
		if (!window.isSecureContext && !["localhost", "127.0.0.1"].includes(window.location.hostname)) {
			frappe.msgprint(__("Camera scanning requires HTTPS. Open the secure ERP site and try again."));
			return false;
		}
		if (!(frappe.ui && frappe.ui.Scanner)) {
			frappe.msgprint(__("Camera scanning is unavailable in this browser. Enter the code manually."));
			return false;
		}
		new frappe.ui.Scanner({
			dialog: true,
			multiple: false,
			on_scan(data) {
				const value = String((data && data.decodedText) || "").trim();
				if (value) on_scan(value);
			},
		});
		return true;
	}

	function scan_operator_qr() {
		open_camera_scanner((value) => {
			const token = operator_token_from_scan(value);
			if (token) login_scanned_operator(token);
		});
	}

	function scan_kanban_qr() {
		if (!state.operator) return scan_operator_qr();
		open_camera_scanner((token) => process_scan(token));
	}

	async function process_scan(raw_value) {
		const value = String(raw_value || "").trim();
		if (!value) return;
		state.last_operator_interaction_at = Date.now();
		scan.set_value("");
		if (/^CMD:/i.test(value) && !state.active_certificate_dialog?.dialog?.$wrapper?.is(":visible") &&
                !(state.active_command_dialog?.cfg_material_run_dialog && state.active_command_dialog.$wrapper?.is(":visible"))) return scanner_command_message(__("Open Report Certificate Progress or Complete Certificate Process, or Start Material Run on a Card with scan commands enabled, before scanning CMD data."));
		if (state.active_reservations) return state.active_reservations.scan(value);
		if (state.opening_reservations) return scanner_command_message(__("Wait for Reservations to open."));
		if (state.active_source_recovery) return state.active_source_recovery.scan(value);
		if (state.active_short_close) return state.active_short_close.scan(value);
        if (state.opening_short_close) return scanner_command_message(__("Wait for the short-close review to open."));
		if (state.active_output_declaration) return state.active_output_declaration.scan(value);
		if (state.opening_output_declaration) return scanner_command_message(__("Wait for output declaration to open, then scan again."));
		const trace_dialog = state.active_material_trace_dialog?.dialog;
		if (trace_dialog?.$wrapper?.is(":visible")) {
			return run_material_trace_scan(trace_dialog, value);
		}
		const crew_dialog = state.active_crew_dialog?.dialog;
		if (crew_dialog?.$wrapper?.is(":visible")) {
			return handle_crew_dialog_scan(crew_dialog, value);
		}
		const progress = state.active_progress_dialog;
		if (progress?.dialog?.$wrapper?.is(":visible") && progress_is_foreground(progress) && progress_scan_is_local(progress,value)) {
			return handle_progress_scan(progress, value);
		}
		const certificate_dialog = state.active_certificate_dialog?.dialog;
		if (certificate_dialog?.$wrapper?.is(":visible")) {
			return handle_certificate_dialog_scan(certificate_dialog, value);
		}
		if (await dispatch_scanner_command(value)) return;
		if (!state.operator || state.awaiting_operator_scan) {
			state.awaiting_operator_scan = false;
			return login_scanned_operator(operator_token_from_scan(value));
		}
		if (/^CFG:RESOURCE:/i.test(value)) return open_production_resource(value);
		if (/^CFG:(PROCESS_TASK|SAMPLE):/i.test(value)) return load_process_task_scan(value);
		return load_card(value);
	}

	async function load_process_task_scan(value) {
		const response = await frappe.call({ method: "cfg_kanban.api.process_task.resolve_scan", args: {
			scan_value: value, operator_session_token: state.session_token,
		} });
        // Occupancy QC belongs to its original contents even after a reusable Card advances.
        if(response.message.task.resource_cycle){
            const task=response.message.task;
            if(task.status==='Blocked')return authorize_qc_retest(task,response.message.resource_scan);
            if(!['Ready','In Progress','Awaiting Verification'].includes(task.status))return frappe.msgprint({title:__('Occupancy QC'),message:frappe.utils.escape_html(task.task_name+' · '+task.status+' · '+task.qc_result)});
            return process_task_dialog(task,task.status==='Ready'?'Start':task.status==='Awaiting Verification'?'Verify':'Complete');
        }
		state.pending_process_task = response.message.task.name;
		await load_card(response.message.card_qr);
		const task = (state.context.process_tasks || []).find((row) => row.name === state.pending_process_task);
		state.pending_process_task = null;
		if (!task) return frappe.msgprint(__("The scanned Process Task is not available in this cycle."));
		const action = task.status === "Ready" ? "Start" : task.status === "Awaiting Verification" ? "Verify" : "Complete";
		return process_task_dialog(task, action);
	}

	async function dispatch_scanner_command(raw_value) {
		const value = raw_value.toUpperCase();
        const number_dialog = state.active_command_dialog;
        if (/^CMD:/i.test(raw_value) && number_dialog?.cfg_material_run_dialog && number_dialog.$wrapper?.is(":visible")) {
            await handle_confirmation_scanner_value(number_dialog, raw_value);
            return true;
        }
        if (number_dialog?.cfg_accept_number_scans && number_dialog.$wrapper?.is(":visible") &&
            (window.CFGNumberInput?.parse(raw_value) || value.startsWith("+"))) {
            await handle_confirmation_scanner_value(number_dialog, raw_value);
            return true;
        }
		const command = value.startsWith("CFG:CMD:") ? value.slice(8) : "";
		if (!command && !value.startsWith("CFG:QTY:")) return false;
		if (/^SCROLL_(UP|DOWN|TOP|BOTTOM)$/.test(command)) {
			const certificate=state.active_certificate_dialog;
			if (certificate?.mode === "progress" && certificate.dialog.cfg_certificate_coach && certificate_progress_foreground(certificate.dialog)) return handle_certificate_dialog_scan(certificate.dialog,value);
			const progress=state.active_progress_dialog;
			if (progress?.dialog?.$wrapper?.is(":visible") && progress_is_foreground(progress)) return handle_progress_scan(progress,value);
			if (number_dialog?.cfg_material_run_dialog && number_dialog.$wrapper?.is(":visible")) {
				await handle_confirmation_scanner_value(number_dialog, value);
			} else scanner_command_message(__("Open Start Material Run, Report Progress or Report Certificate Progress before scrolling its details."));
			return true;
		}

		if (value.startsWith("CFG:QTY:")) {
			const active_dialog = state.active_command_dialog;
			if (value.startsWith("CFG:QTY:MATERIAL:") && active_dialog?.$wrapper?.is(":visible")) {
				await handle_confirmation_scanner_value(active_dialog, value);
				return true;
			}
			apply_scanned_quantity(value);
			return true;
		}

		const commands = {
			HELP: show_scanner_help,
			CLEAR: clear_for_next_card,
			NEXT_CARD: clear_for_next_card,
			SWITCH_OPERATOR: prepare_operator_switch,
			END_SESSION: confirm_end_operator_session,
			CAMERA: scan_kanban_qr,
			CAMERA_CARD: scan_kanban_qr,
			ACTIVATE: () => consume_card(true),
			CONSUME: () => consume_card(true),
			TRIGGER: () => consume_card(true),
			ACCEPT_OWNER: accept_context_job_ownership,
			TRANSFER_OWNER: transfer_context_job_ownership,
			REQUEST_CORRECTION: open_context_correction_request,
			START: () => run_context_execution_action("start"),
            COMPLETE_JOB_CARD: () => run_context_execution_action("complete"),
			REPORT_PROGRESS: () => run_context_execution_action("report_progress"),
			PROGRESS_CHECKS: () => progress_check_command("CFG:CMD:PROGRESS_CHECKS"),
			PROGRESS_MATERIALS: () => progress_check_command("CFG:CMD:PROGRESS_MATERIALS"),
			PROGRESS_YES: () => progress_check_command("CFG:CMD:PROGRESS_YES"),
			PROGRESS_NO: () => progress_check_command("CFG:CMD:PROGRESS_NO"),
			GO_TO_CURRENT_WORK: go_to_current_work,
			CLOSE_CYCLE: close_context_runtime_cycle,
			START_MATERIAL_RUN: open_material_run_dialog,
            MATERIAL_RUN_BOUNDARY: material_run_boundary_command,
            MATERIAL_RUN_DATA: () => material_run_data_command("scan"),
            MATERIAL_RUN_DATA_CLEAR: () => material_run_data_command("clear"),
            MATERIAL_RUN_DATA_CAMERA: () => material_run_data_command("camera"),
			NEXT_MATERIALS: () => page_material_choices("CFG:CMD:NEXT_MATERIALS"),
			PREVIOUS_MATERIALS: () => page_material_choices("CFG:CMD:PREVIOUS_MATERIALS"),
            MATERIAL_TABLE_COLUMNS: () => material_table_column_command("open"),
            COLUMN_SHOW_HIDE: () => material_table_column_command("toggle"),
            COLUMN_UP: () => material_table_column_command("up"),
            COLUMN_DOWN: () => material_table_column_command("down"),
            COLUMN_RESET: () => material_table_column_command("reset"),
            PRODUCTION_SHORT_CLOSE: () => open_production_short_close("CFG:CMD:PRODUCTION_SHORT_CLOSE"),
            SHORT_CLOSE_APPROVE: () => open_production_short_close("CFG:CMD:SHORT_CLOSE_APPROVE"),
            SHORT_CLOSE_REPLAN: () => open_production_short_close("CFG:CMD:SHORT_CLOSE_REPLAN"),
            SHORT_CLOSE_FINALIZE: () => open_production_short_close("CFG:CMD:SHORT_CLOSE_FINALIZE"),
            SHORT_CLOSE_WITHDRAW: () => open_production_short_close("CFG:CMD:SHORT_CLOSE_WITHDRAW"),
            APPROVE_WO_YIELD: () => open_work_order_yield_override(false),
            REVOKE_WO_YIELD: () => open_work_order_yield_override(true),
            CORRECT_MATERIAL_USE: open_material_use_correction,
            RECOVER_MATERIAL_RUN: open_material_run_recovery,
            RESERVATIONS: open_reservations,
            ...Object.fromEntries(['RESERVATION_SOURCE','RESERVATION_REFRESH','RESERVATION_NEXT','RESERVATION_PREVIOUS',
                'RESERVATION_REASON','RESERVATION_RELEASE','RESERVATION_RETRY','RESERVATION_CONSUME_PENDING',
                'RESERVATION_ALL','RESERVATION_OPEN_WORK'].map(name=>[name,()=>open_reservations('CFG:CMD:'+name)])),
            MATERIAL_SOURCE_RECOVERY: open_material_source_recovery,
            SOURCE_RECOVERY_REVIEW: () => open_material_source_recovery("CFG:CMD:SOURCE_RECOVERY_REVIEW"),
            SOURCE_RECOVERY_APPROVE: () => open_material_source_recovery("CFG:CMD:SOURCE_RECOVERY_APPROVE"),
            RECOVER_HOPPER: open_hopper_recovery,
            RESOURCE_CONTROL:()=>open_production_resource(),
            RESOURCE_EMPTY:()=>open_production_resource(null,'Confirm Empty'),
            RESOURCE_CLEAN:()=>open_production_resource(null,'Confirm Cleaning'),
            RESOURCE_DISCREPANCY:()=>open_production_resource(null,'Report Discrepancy'),
            RESOURCE_HOLD:()=>open_production_resource(null,'Maintenance Hold'),
            RESOURCE_RECONCILE:()=>open_production_resource(null,'Clear Operational Hold'),
            RESOURCE_OUTFLOW:()=>open_production_resource(null,'Record Outflow'),
            RESOURCE_DISPOSE_QC:()=>open_production_resource(null,'Close Disposed QC'),
            RESOURCE_QC:()=>open_production_resource(null,'Open QC Task'),

            PACK_FINISHED_OUTPUT: open_output_declaration,
            STOCK_ISOLATION: () => { frappe.route_options={cfg_open_stock_isolation:1};frappe.set_route("kanban-logistics"); },
            ISOLATE_STOCK: () => { frappe.route_options={cfg_open_stock_isolation:1,cfg_isolation_action:1};frappe.set_route("kanban-logistics"); },
            RELEASE_STOCK: () => { frappe.route_options={cfg_open_stock_isolation:1,cfg_isolation_action:0};frappe.set_route("kanban-logistics"); },
            ALLOCATE_ROUTE_STOCK: () => { frappe.route_options = {cfg_open_route_delivery:1,cfg_route_action:"stock"}; frappe.set_route("kanban-logistics"); },
            ...Object.fromEntries(["START_ROUTE_COUNT","ROUTE_COUNT_SCAN","ROUTE_COUNT_LOOSE","ROUTE_COUNT_EVALUATE","ROUTE_COUNT_CLOSE"].map(command=>[command,()=>{frappe.route_options={cfg_route_count_cmd:"CFG:CMD:"+command};frappe.set_route("kanban-logistics");}])),
            PLAN_FOLLOW_ON_TRIP: () => {frappe.route_options={cfg_follow_on:true};return frappe.set_route('kanban-trip-handover');},
            PACK_LOOSE_TAG: () => {frappe.route_options={cfg_loose_tag:'CFG:CMD:PACK_LOOSE_TAG'};return frappe.set_route('kanban-logistics');},
            CANCEL_LOOSE_TAG: () => {frappe.route_options={cfg_loose_tag:'CFG:CMD:CANCEL_LOOSE_TAG'};return frappe.set_route('kanban-logistics');},
            HANDOVER_NEXT_STEP: () => frappe.set_route("kanban-trip-handover"),
            TRIP_HANDOVER: () => frappe.set_route("kanban-trip-handover"),
            VIEW_LORRY_ROUTE: () => {frappe.route_options={cfg_lorry_route:"driver"};frappe.set_route("kanban-logistics");},
            DRIVER_ROUTE: () => window.cfg_field_ui ? window.cfg_field_ui.navigate('driver',{employee:state.operator?.employee}) : frappe.set_route('kanban-driver-route'),
            ...Object.fromEntries(['GENEALOGY','GENEALOGY_REFRESH','GENEALOGY_PRINT','GENEALOGY_TAGS','GENEALOGY_SECTIONS','GENEALOGY_NEXT','GENEALOGY_PREVIOUS','GENEALOGY_DETAILS','GENEALOGY_OVERVIEW','GENEALOGY_HISTORY','GENEALOGY_FILTERS','GENEALOGY_SEARCH','GENEALOGY_ALL_DATES','GENEALOGY_TODAY','GENEALOGY_7_DAYS','GENEALOGY_30_DAYS','GENEALOGY_CLEAR_FILTERS','GENEALOGY_INSPECT','GENEALOGY_CONTAINER'].map(name=>[name,()=>{frappe.route_options={cfg_genealogy_command:'CFG:CMD:'+name};return frappe.set_route('material-genealogy');}])),
            LOGISTICS_PANEL: () => frappe.set_route('kanban-logistics'),
            EDIT_ROUTE_SEQUENCE: () => {frappe.route_options={cfg_lorry_route:"editor"};frappe.set_route("kanban-logistics");},
            DIRECT_CUSTOMER_RETURN: () => { frappe.route_options={cfg_direct_customer_return:1};frappe.set_route("kanban-logistics"); },
            START_ROUTE_DELIVERY: () => { frappe.route_options = {cfg_open_route_delivery:1,cfg_route_action:"visit"}; frappe.set_route("kanban-logistics"); },
            PLAN_ROUTE_STOP: () => { frappe.route_options = {cfg_open_route_delivery:1,cfg_route_action:"plan"}; frappe.set_route("kanban-logistics"); },
            APPROVE_ROUTE_ORDER: () => { frappe.route_options = {cfg_open_route_delivery:1,cfg_route_action:"approve"}; frappe.set_route("kanban-logistics"); },
            SKIP_ROUTE_STOP: () => { frappe.route_options = {cfg_open_route_delivery:1,cfg_route_action:"skip"}; frappe.set_route("kanban-logistics"); },
            ...Object.fromEntries(Object.entries({CLOSE_DISPATCH_PLAN:"close",RECOVER_DISPATCH:"recovery",REVIEW_DISPATCH:"begin",FINISH_DISPATCH_REVIEW:"finish",HOLD_DISPATCH_REVIEW:"hold",RESUME_DISPATCH_REVIEW:"resume"}).map(([command,mode])=>[command,()=>{frappe.route_options={cfg_dispatch_review_mode:mode};frappe.set_route("kanban-logistics");}])),
            START_WAREHOUSE_DELIVERY: () => { frappe.route_options = {cfg_open_prepared_delivery:1}; frappe.set_route("kanban-logistics"); },
            ...Object.fromEntries(["VERIFY_DELIVERY_GOODS","CONFIRM_CUSTOMER_ALLOCATION","CREATE_CUSTOMER_DELIVERY_NOTE","CAPTURE_DELIVERY_PROOF","ACKNOWLEDGE_PICKUP"].map(command=>[command,()=>{frappe.route_options={cfg_customer_delivery_action:"CFG:CMD:"+command};frappe.set_route("kanban-logistics");}])),
            START_PREPARED_DELIVERY: () => { frappe.route_options = {cfg_open_prepared_delivery:1}; frappe.set_route("kanban-logistics"); },
            MOVE_CONTAINER_STOCK: () => { frappe.route_options = {cfg_open_container_repack:1}; frappe.set_route("kanban-logistics"); },
            RELEASE_CONTAINER_STOCK: () => { frappe.route_options = {cfg_open_container_repack:1,cfg_release_container_stock:1}; frappe.set_route("kanban-logistics"); },
            REPACK_CAMERA: () => { frappe.route_options = {cfg_open_container_repack:1,cfg_repack_camera:1}; frappe.set_route("kanban-logistics"); },
            RECEIPT_USE_PRINTED_EXPIRY: () => receipt_expiry_command("CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY"),
            RECEIPT_STANDARD_EXPIRY: () => receipt_expiry_command("CFG:CMD:RECEIPT_STANDARD_EXPIRY"),
            RECEIPT_BATCH: () => receipt_expiry_command("CFG:CMD:RECEIPT_BATCH"),
            APPROVE_MATERIAL_FEFO_OVERRIDE: () => open_material_rotation_override(false),
            REVOKE_MATERIAL_FEFO_OVERRIDE: () => open_material_rotation_override(true),
			CANCEL_MATERIAL_RUN: cancel_open_material_run,
			PREPARE_MATERIALS: open_scanner_material_preparation,
			RECORD_WIP_BIN_USE: open_scanner_standard_wip_usage,
			RECORD_LOOSE_WIP_USE: open_scanner_loose_wip_usage,
			PREPARE_LOOSE_WIP_CONSUMPTION: open_scanner_loose_wip_consumption,
			PREPARE_RECEIPT: open_scanner_manufacture_receipt,
			SCAN_MATERIALS: open_scanner_material_trace,
			SUBMIT_MATERIALS: submit_scanner_material_entry,
			START_CERTIFICATE_PROCESS: open_certificate_process_start,
            CERTIFICATE_ITEM_BARCODE: () => {
                const gate = state.active_certificate_dialog?.dialog?.cfg_item_barcode;
                return gate ? gate.arm() : scanner_command_message(__("Open a barcode-enabled Start Certificate Process dialog first."));
            },
            ADD_CERTIFICATE_INPUT: open_certificate_process_start,
            OUTPUT_COMBINE: () => open_output_declaration("CFG:CMD:OUTPUT_COMBINE"),
            OUTPUT_REVIEW: () => open_output_declaration("CFG:CMD:OUTPUT_REVIEW"),
            OUTPUT_PROGRESS: () => open_output_declaration("CFG:CMD:OUTPUT_PROGRESS"),
            OUTPUT_BATCH: () => open_output_declaration("CFG:CMD:OUTPUT_BATCH"),
            REMOVE_CERTIFICATE_INPUT: () => remove_certificate_input(state.active_certificate_dialog?.dialog),
            CERTIFICATE_DATA: () => certificate_data_menu(state.active_certificate_dialog?.dialog),
            RECEIPT_VERIFY_BINDINGS: () => receipt_expiry_command("CFG:CMD:RECEIPT_VERIFY_BINDINGS"),
			COMPLETE_CERTIFICATE_PROCESS: open_certificate_process_completion,
			REPORT_CERTIFICATE_PROGRESS: open_certificate_process_progress,
			CLOSE_CERTIFICATE_PROCESS: close_consolidated_certificate_process,
			CERTIFICATE_SETTLEMENTS: open_certificate_settlements,
            ...Object.fromEntries(["SETTLEMENT_PENDING","SETTLEMENT_HISTORY","SETTLEMENT_SEARCH",
                "SETTLEMENT_FROM_DATE","SETTLEMENT_TO_DATE","SETTLEMENT_APPLY_FILTERS",
                "SETTLEMENT_CLEAR_FILTERS","SETTLEMENT_REFRESH","SETTLEMENT_NEXT","SETTLEMENT_PREVIOUS"]
                .map(command=>[command,()=>certificate_settlement_command("CFG:CMD:"+command)])),
			CERTIFICATE_SETTLEMENT_REASON: () => scanner_command_message(__("Open Certificate Settlements and select a pending Run before scanning a reason.")),
			SUBMIT_CERTIFICATE_PROCESS: submit_certificate_process,
			CANCEL_CERTIFICATE_PROCESS: cancel_certificate_process,
			PPHU_HOPPER_CHANGE: () => open_pphu_event_dialog("PPHU Hopper Boundary"),
			PPHU_BATCH_CHANGE: () => open_pphu_event_dialog("PPHU Material Batch Boundary"),
			PPHU_OUTPUT_SERIAL: () => open_pphu_event_dialog("PPHU Output Serial Start"),
			CREW: () => open_context_crew_control(),
			CREW_OPEN: () => open_context_crew_control("CFG:CMD:CREW_OPEN"),
			CREW_JOIN: () => open_context_crew_control("CFG:CMD:CREW_JOIN"),
			CREW_JOIN_SENIOR: () => open_context_crew_control("CFG:CMD:CREW_JOIN_SENIOR"),
			CREW_JOIN_OVERSIGHT: () => open_context_crew_control("CFG:CMD:CREW_JOIN_OVERSIGHT"),
			CREW_JOIN_TEMP: () => open_context_crew_control("CFG:CMD:CREW_JOIN_TEMP"),
			CREW_BREAK: () => open_context_crew_control("CFG:CMD:CREW_BREAK"),
			CREW_RESUME: () => open_context_crew_control("CFG:CMD:CREW_RESUME"),
			CREW_LEAVE: () => open_context_crew_control("CFG:CMD:CREW_LEAVE"),
			CREW_MAIN: () => open_context_crew_control("CFG:CMD:CREW_MAIN"),
			CREW_CONTEXT: () => open_context_crew_control("CFG:CMD:CREW_CONTEXT"),
			CREW_CLOSE: () => open_context_crew_control("CFG:CMD:CREW_CLOSE"),
			CONFIRM: submit_active_progress,
			CANCEL: cancel_active_dialog,
			DISMISS: dismiss_visible_message,
		};
		if (!commands[command]) {
			set_scanner_message(__("Unknown scanner command: {0}", [command]), "red");
			focus_scanner();
			return true;
		}
		commands[command]();
		return true;
	}

	function run_context_execution_action(action) {
		if (!state.context || !state.context.card) {
			frappe.show_alert({ message: __("Scan a Kanban card first"), indicator: "orange" });
			return focus_scanner();
		}
		const executions = state.context.executions || [];
		let eligible = executions.filter((row) => {
			if (action === "start") {
				return row.status === "Ready" && state.operator.permissions.start;
			}
            if (action === "complete") return row.job_card && row.job_card_target_reached &&
                row.job_card_docstatus === 0 && state.operator.permissions.complete;
			return ["Ready", "In Progress", "Paused"].includes(row.status) &&
				state.operator.permissions.report_progress;
		});
		if (action === "report_progress") {
			const material_run_lanes = eligible.filter((row) => row.material_run?.status === "Open");
			const active_lanes = eligible.filter((row) => ["In Progress", "Paused"].includes(row.status));
			if (material_run_lanes.length) eligible = material_run_lanes;
			else if (active_lanes.length) eligible = active_lanes;
		}
		if (!eligible.length) {
			return scanner_command_message(__("No execution lane is currently eligible for this command."));
		}
		if (eligible.length > 1) return select_scanner_execution_action(action, eligible);
		if (["start", "complete"].includes(action)) return job_action(eligible[0], action);
		return progress_dialog(eligible[0]);
	}

	function select_scanner_execution_action(action, eligible) {
		if (eligible.length > 10) {
			return scanner_command_message(__("More than ten execution lanes are eligible. Scan the exact Process or Station Card first."));
		}
		const values = eligible.map((row) => row.name);
		const options = eligible.map((row, index) =>
			`${index + 1}. ${row.operation || __("Operation")} · ${row.workstation || "-"} · ${row.job_card || "-"}`);
		const dialog = new frappe.ui.Dialog({
			title: action === "start" ? __("Select Operation to Start") : action === "complete" ? __("Select Job Card to Complete") : __("Select Operation for Progress"),
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-info">
					<strong>${__("Scanner selection required")}</strong><br>
					${options.map((row) => frappe.utils.escape_html(row)).join("<br>")}<br>
					${__("Scan CFG:SELECT:n, then scan Confirm. Scan Cancel to leave without action.")}
				</div>` },
				{ fieldname: "execution_name", label: __("Execution Lane"), fieldtype: "Select",
					options: (action === "complete" ? ["", ...values] : values).join("\n"), default: action === "complete" ? "" : values[0] },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data" },
			],
			primary_action_label: action === "start" ? __("Start Operation") : action === "complete" ? __("Complete Job Card") : __("Report Progress"),
			primary_action: (form_values) => {
				const row = eligible.find((candidate) => candidate.name === form_values.execution_name);
				if (!row) {
					frappe.show_alert({ message: __("The selected execution lane is no longer available."), indicator: "orange" });
					return dialog.get_field("scanner_command").set_focus();
				}
				dialog.hide();
				if (["start", "complete"].includes(action)) return job_action(row, action);
				return progress_dialog(row);
			},
		});
		dialog.cfg_require_prefixed_selection = true;
		dialog.show();
		bind_confirmation_scanner(dialog, true, values, "execution_name");
	}

	async function accept_context_job_ownership() {
		const ownership = state.context?.job_ownership;
		if (!ownership?.enabled) {
			return scanner_command_message(__("The scanned Card does not require a Cycle owner."));
		}
		if (ownership.owner) {
			return scanner_command_message(__("This Cycle already has an operator-in-charge."));
		}
		if (!ownership.eligible_to_accept) {
			return scanner_command_message(__("This operator does not carry the required Job Code."));
		}
		const execution = (state.context.executions || []).find((row) =>
			["In Progress", "Ready", "Paused", "Waiting Input"].includes(row.status));
		if (!execution) {
			return scanner_command_message(__("No execution lane is available for ownership acceptance."));
		}
		await frappe.call({
			method: "cfg_kanban.api.operator.accept_job_ownership",
			args: { execution_name: execution.name, operator_session_token: state.session_token },
			freeze: true,
			freeze_message: __("Accepting Cycle ownership..."),
		});
		frappe.show_alert({ message: __("Cycle ownership accepted"), indicator: "green" });
		await load_card(state.context.card.qr_code);
	}

	function go_to_current_work() {
		if (!state.context || !state.current_live_focus) {
			set_scanner_message(__("Scan a Kanban card before navigating to current work"), "orange");
			return focus_scanner();
		}
		scroll_to_live_action(true);
		set_scanner_message(__("Current work displayed"), "green");
	}

	function open_context_correction_request() {
		const execution = crew_execution_context();
		if (!execution) {
			return scanner_command_message(__("Scan an active production Card before reporting a correction."));
		}
		return correction_request_dialog(execution.name);
	}

	function close_context_runtime_cycle() {
		if (!state.context || !state.context.card) {
			return scanner_command_message(__("Scan a Process or Station Kanban card first."));
		}
		if (!state.operator?.permissions?.complete) {
			return scanner_command_message(__("This operator is not authorized to close a Kanban Cycle."));
		}
		const executions = (state.context.executions || []).filter((row) => row.runtime_allocation);
		const eligible = executions.filter((row) =>
			runtime_cycle_has_closable_progress(row) && row.can_close_runtime_cycle);
		if (eligible.length === 1) return close_runtime_cycle(eligible[0]);
		if (eligible.length > 1) {
			return scanner_command_message(__("More than one runtime Cycle is eligible. Open the correct Process or Station Card before closing."));
		}
		const blocked = executions.find((row) =>
			runtime_cycle_has_closable_progress(row) && !row.can_close_runtime_cycle);
		return scanner_command_message(blocked?.close_block_reason ||
			__("No runtime Kanban Cycle is currently eligible for closure."));
	}

	function runtime_cycle_has_closable_progress(row) {
		if (row.completion_rule === "Operator Complete") return Number(row.processed_qty || 0) > 0;
		return Number(row.processed_qty || 0) >= Number(row.target_qty || 0);
	}

	function install_scanner_shortcuts() {
		$(document).off("keydown.cfg_kanban_operator");
		$(document).on("keydown.cfg_kanban_operator", (event) => {
			if (!$(wrapper).is(":visible")) return;
			if (capture_scan_behind_message(event)) return;
			const handlers = {
				F1: show_scanner_help,
				F2: prepare_operator_switch,
				F3: clear_for_next_card,
				F4: scan_kanban_qr,
				F8: confirm_end_operator_session,
			};
			if (!handlers[event.key]) return;
			event.preventDefault();
			handlers[event.key]();
		});
		const $input = scan.$input;
		$input.attr({ autocomplete: "off", inputmode: "none" });
		$input.off("keydown.cfg_scanner").on("keydown.cfg_scanner", (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			process_scan($input.val());
		});
		$(wrapper).off("click.cfg_scanner_focus").on("click.cfg_scanner_focus", (event) => {
			if (!$(event.target).is("input, textarea, select, button, a, .modal *")) focus_scanner();
		});
	}

	function capture_scan_behind_message(event) {
		if (!$('.modal:visible').length) return false;
		if ($(event.target).is("input, textarea, select") &&
			$(event.target).closest(".modal:visible").length) return false;
		const now = Date.now();
		if (now - state.modal_scan_at > 150) state.modal_scan_buffer = "";
		state.modal_scan_at = now;
		if (event.key === "Enter" || event.key === "Tab") {
			if (!state.modal_scan_buffer) return false;
			event.preventDefault();
			const value = state.modal_scan_buffer;
			state.modal_scan_buffer = "";
			if (state.active_reservations) {
                const $top = $(".modal:visible").last();
                if (!$top.is(state.active_reservations.dialog.$wrapper)) {
                    dismiss_visible_message();
                    if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(value.toUpperCase())) return true;
                }
                state.active_reservations.scan(value); return true;
            }
            if (state.active_source_recovery) {state.active_source_recovery.scan(value);return true;}
            if (state.active_short_close) {state.active_short_close.scan(value);return true;}
			if (state.active_output_declaration) { state.active_output_declaration.scan(value);return true; }
			const active_dialog = state.active_command_dialog;
			const $top_modal = $(".modal:visible").last();
			const certificate=state.active_certificate_dialog;
			if (certificate?.mode === "progress" && certificate.dialog.cfg_certificate_coach && $top_modal.is(certificate.dialog.$wrapper)) {
				certificate.dialog.get_field("scanner_command").$input.val(value).trigger("change");return true;
			}
			const progress=state.active_progress_dialog;
			if (progress?.dialog?.$wrapper?.is(":visible") && $top_modal.is(progress.dialog.$wrapper)) {
				progress_scan_input(progress,value);return true;
			}
			if (active_dialog && active_dialog.$wrapper &&
				active_dialog.$wrapper.is(":visible") && $top_modal.is(active_dialog.$wrapper)) {
				const pending = handle_confirmation_scanner_value(active_dialog, value);
				if (active_dialog.cfg_material_run_dialog) pending.catch(() => { active_dialog.cfg_focus_scanner?.(); });
				return true;
			}
			const trace_dialog = state.active_material_trace_dialog?.dialog;
			if (trace_dialog?.$wrapper && trace_dialog.$wrapper.is(":visible") &&
				$top_modal.is(trace_dialog.$wrapper)) {
				run_material_trace_scan(trace_dialog, value);
				return true;
			}
			if (value.toUpperCase() === "CFG:CMD:CONFIRM") {
				confirm_visible_dialog();
				return true;
			}
			if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(value.toUpperCase())) {
				dismiss_visible_message();
				return true;
			}
			dismiss_visible_message();
			window.setTimeout(() => process_scan(value), 100);
			return true;
		}
		if (event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
			state.modal_scan_buffer += event.key;
			event.preventDefault();
			return true;
		}
		return false;
	}

	function dismiss_visible_message() {
		const $modal = $(".modal:visible").last();
		if ($modal.length) {
			$modal.one("hidden.bs.modal.cfg_scanner_restore", () => restore_scanner_focus());
			$modal.modal("hide");
		}
		restore_scanner_focus();
	}

	function restore_scanner_focus(attempt = 0) {
		if (state.active_reservations) return state.active_reservations.focus();
		if (state.active_settlement_browser?.visible) return state.active_settlement_browser.focus();
		if (state.active_source_recovery) return state.active_source_recovery.focus();
		if (state.active_short_close) return state.active_short_close.focus();
		if (state.active_output_declaration) return state.active_output_declaration.focus();
		window.setTimeout(() => {
			const $top_modal = $(".modal:visible").last();
			if ($top_modal.length) {
				const command_dialog = state.active_command_dialog;
				if (command_dialog?.$wrapper && $top_modal.is(command_dialog.$wrapper)) {
					if (command_dialog.cfg_focus_scanner) return command_dialog.cfg_focus_scanner();
					return command_dialog.get_field("scanner_command")?.set_focus();
				}
				const progress_dialog = state.active_progress_dialog?.dialog;
				if (progress_dialog?.$wrapper && $top_modal.is(progress_dialog.$wrapper)) {
					return focus_progress_scanner();
				}
				const trace_dialog = state.active_material_trace_dialog?.dialog;
				if (trace_dialog?.$wrapper && $top_modal.is(trace_dialog.$wrapper)) {
					const trace_field = trace_dialog.get_field("trace_scan");
					if (trace_field) return trace_field.set_focus();
				}
				if (attempt < 8) return restore_scanner_focus(attempt + 1);
				return;
			}
			focus_scanner();
		}, attempt ? 80 : 30);
	}

	function confirm_visible_dialog() {
		const $modal = $(".modal:visible").last();
		const $primary = $modal.find(".modal-footer .btn-primary:visible").last();
		if (!$primary.length || $primary.prop("disabled")) {
			frappe.show_alert({ message: __("This message has no confirm action"), indicator: "orange" });
			return;
		}
		$primary.trigger("click");
	}

	function focus_scanner() {
		if (state.active_source_recovery) return state.active_source_recovery.focus();
		if (state.active_short_close) return state.active_short_close.focus();
		if (state.active_output_declaration) return state.active_output_declaration.focus();
		if ($(".modal:visible").length || document.hidden) return;
		window.setTimeout(() => {
			scan.set_value("");
			const input = scan.$input && scan.$input.get(0);
			if (input) {
				// Keep the fixed scanner armed without pulling the operator away from
				// the active operation, task, or material-control section.
				input.focus({ preventScroll: true });
				return;
			}
			const scroll_container = live_scroll_container();
			const previous_scroll = scroll_container ? scroll_container.scrollTop : 0;
			scan.set_focus();
			if (scroll_container) scroll_container.scrollTop = previous_scroll;
		}, 80);
	}

	function install_live_updates() {
		if (state.live_timer) window.clearInterval(state.live_timer);
		state.live_timer = window.setInterval(check_live_updates, live_poll_ms);
		$(document).off("visibilitychange.cfg_kanban_live").on("visibilitychange.cfg_kanban_live", () => {
			if (!document.hidden) window.setTimeout(check_live_updates, 500);
		});
		$(wrapper).off("wheel.cfg_kanban_live touchstart.cfg_kanban_live pointerdown.cfg_kanban_live")
			.on("wheel.cfg_kanban_live touchstart.cfg_kanban_live pointerdown.cfg_kanban_live", () => {
				if (!state.auto_scrolling) state.last_operator_interaction_at = Date.now();
			});
	}

	async function check_live_updates(force) {
		if (state.live_request || !is_current_panel() || !$(wrapper).is(":visible") ||
			!state.operator || !state.context || !state.context.card ||
			(!force && $(".modal:visible").length)) return;
		state.live_request = true;
		set_live_connection(__("Checking"), "orange");
		try {
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.get_card_live_revision",
				args: { token: state.context.card.qr_code || state.context.card.card_number,
					operator_session_token: state.session_token },
				error: () => {},
			});
			const live = response.message || {};
			state.live_checked_at = live.checked_at;
			if (!state.live_revision) {
				// The first revision may arrive after a supervisor changed the Card while
				// this tab was hidden or a dialog blocked polling. Re-sync the context
				// before accepting that revision as the baseline, otherwise the already
				// changed state is silently treated as current while the screen stays stale.
				await refresh_live_card(live.revision, { initial_sync: true });
				return;
			}
			if (live.revision === state.live_revision) {
				set_live_connection(__("Live"), "green");
				return;
			}
			await refresh_live_card(live.revision);
		} catch (error) {
			set_live_connection(__("Connection interrupted — retrying"), "red");
		} finally {
			state.live_request = false;
		}
	}

	async function refresh_live_card(revision, options = {}) {
		const old_context = state.context;
		const card_token = old_context.card.qr_code || old_context.card.card_number;
		const response = await frappe.call({
			method: "cfg_kanban.api.operator.get_card_context",
			args: { token: card_token, operator_session_token: state.session_token },
			error: () => {},
		});
		if (!state.context || state.context.card.name !== old_context.card.name) return;
		const old_focus = current_live_action(old_context)?.key;
		const scroll_container = live_scroll_container();
		const previous_scroll = scroll_container ? scroll_container.scrollTop : 0;
		const recent_manual_interaction =
			Date.now() - state.last_operator_interaction_at < manual_scroll_guard_ms;
		const refreshed_context = response.message;
		const context_changed = JSON.stringify(old_context) !== JSON.stringify(refreshed_context);
		state.context = refreshed_context;
		state.live_revision = revision;
		const message = describe_live_change(old_context, state.context);
		render();
		const announce_change = !options.initial_sync || context_changed;
		set_live_connection(announce_change ? __("Live — updated") : __("Live"), "green");
		if (announce_change) {
			$root.addClass("cfg-live-update-flash");
			window.setTimeout(() => $root.removeClass("cfg-live-update-flash"), 2200);
			frappe.show_alert({ message, indicator: "blue" }, 7);
		}
		const new_focus = current_live_action(state.context)?.key;
		window.requestAnimationFrame(() => {
			if (recent_manual_interaction && scroll_container) {
				scroll_container.scrollTop = previous_scroll;
			} else if (announce_change && new_focus && (new_focus !== old_focus || message)) {
				scroll_to_live_action(false);
			}
		});
		focus_scanner();
	}

	function set_live_connection(label, colour) {
		const $status = $current_action.find(".cfg-live-connection");
		if (!$status.length) return;
		$status.attr("class", `indicator-pill ${colour || "green"} cfg-live-connection`)
			.text(label);
	}

	function current_live_action(context) {
		if (!context || !context.card) return null;
		const permissions = state.operator?.permissions || {};
		const flow = context.production_material_flow;
		const entries = context.production_stock_entries || [];
		const executions = context.executions || [];
		const process_tasks = context.process_tasks || [];
		const crew_hold = executions.find((row) => row.crew?.compliance_status === "Hold");
		if (crew_hold) return { key: `execution:${crew_hold.name}`, title: __("Crew authorization hold"),
			detail: __("Open Crew Controls for {0} and restore the required active crew", [crew_hold.operation]),
			status: __("Blocked"), colour: "red" };
		if ((flow?.wip_bin_reconciliations || []).length) {
			return { key: "wip-bin-reconciliation", title: __("WIP Bin reconciliation"),
				detail: __("A supervisor must resolve the physical and ERP stock difference"),
				status: __("Blocked"), colour: "red" };
		}
		const blocking_task = process_tasks.find((row) => row.blocking &&
			["Blocked", "Awaiting Verification", "In Progress", "Ready"].includes(row.status));
		if (blocking_task) return { key: `task:${blocking_task.name}`, title: blocking_task.task_name,
			detail: process_task_next_instruction(blocking_task), status: blocking_task.status,
			colour: indicator(blocking_task.status) };
		if (!context.cycle && context.card.current_state === "Available" && permissions.consume) {
			return { key: "active-card", title: __("Activate production card"),
				detail: __("Consume or trigger this Card to create the next production Cycle"),
				status: __("Ready"), colour: "green" };
		}
		if (flow?.has_shortage || flow?.restricted_material_attention) {
			return { key: "production-material", title: __("Production material control"),
				detail: flow.has_shortage ? __("Material shortage requires attention") :
					__("A restricted component needs an authorized material controller"),
				status: __("Action Required"), colour: "orange" };
		}

		const active_execution = executions.find((row) => ["In Progress", "Paused"].includes(row.status));
		const ready_execution = executions.find((row) => row.status === "Ready");
		const next_execution = active_execution || ready_execution;
		const next_job = next_execution
			? (flow?.jobs || []).find((row) => row.name === next_execution.job_card)
			: null;
		const entry_for_job = (purpose) => entries.find((row) => row.docstatus === 0 &&
			(!purpose || row.purpose === purpose) &&
			(!next_execution || !row_effective_job_card(row) ||
				row_effective_job_card(row) === next_execution.job_card));
		const pending_transfer = entry_for_job("Material Transfer for Manufacture");
		if (pending_transfer) return material_entry_live_action(pending_transfer);

		if (next_execution?.status === "Ready") {
			if (next_job?.has_pending_materials && permissions.material_transfer) {
				return { key: `material-job:${next_job.name}`, title: __("Issue operation materials"),
					detail: __("Prepare and confirm materials for {0} before starting", [next_job.operation]),
					status: __("Next Step"), colour: "orange" };
			}
			if (permissions.start) return execution_live_action(next_execution, "start");
		}

		if (active_execution) {
			if (!active_execution.job_card_target_reached && permissions.report_progress) {
				return execution_live_action(active_execution, "report_progress");
			}
			if (next_job?.wip_bin_ready_count && !next_job.wip_bin_consumption_draft &&
				permissions.material_transfer) {
				return { key: `material-job:${next_job.name}`, title: __("Consume Ready WIP Bins"),
					detail: __("Prepare the verified WIP-bin consumption for {0}", [next_job.operation]),
					status: __("Next Step"), colour: "orange" };
			}
			const consumption = entry_for_job("Material Consumption for Manufacture");
			if (consumption && next_job?.wip_bin_ready_count) {
				return { key: `stock-entry:${consumption.name}`,
					title: __("Scan Ready WIP Bins"),
					detail: __("{0} bin(s) still need physical-use confirmation for {1}",
						[next_job.wip_bin_ready_count, next_job.operation]),
					status: __("Scan Required"), colour: "orange" };
			}
			if (consumption && consumption.erp_route_ready !== false) {
				return material_entry_live_action(consumption);
			}
			if (active_execution.job_card_needs_submit && permissions.complete) {
				return execution_live_action(active_execution, "complete");
			}
			if (active_execution.runtime_allocation && runtime_cycle_has_closable_progress(active_execution) &&
				active_execution.can_close_runtime_cycle &&
				permissions.complete) {
				return execution_live_action(active_execution, "close");
			}
			if (permissions.report_progress) return execution_live_action(active_execution, "report_progress");
		}

		const pending_material_entry = entries.find((row) => row.docstatus === 0 && [
			"Material Transfer for Manufacture", "Material Consumption for Manufacture",
		].includes(row.purpose) && (row.purpose !== "Material Consumption for Manufacture" ||
			row.erp_route_ready !== false));
		if (pending_material_entry) return material_entry_live_action(pending_material_entry);
			const ready_material_run_settlement = (flow?.jobs || []).some((job) =>
				job.material_run_job_end_pending_count && job.material_run_job_end_settlement_ready);
			if (ready_material_run_settlement && permissions.material_transfer) {
				return { key: "production-material", title: __("Settle Material Runs"),
					detail: __("Post the completed Job Card source scans to ERPNext"),
					status: __("Next Step"), colour: "orange" };
			}
			if (flow?.has_pending_materials && flow?.mode !== "Skip WIP Transfer" &&
				permissions.material_transfer) {
				return { key: "production-material", title: __("Prepare production materials"),
					detail: __("Issue or consume the next required material quantity"),
					status: __("Next Step"), colour: "orange" };
			}
		const active_task = process_tasks.find((row) => row.status === "In Progress");
		if (active_task) return { key: `task:${active_task.name}`, title: active_task.task_name,
			detail: process_task_next_instruction(active_task), status: active_task.status,
			colour: "blue" };
		const ready_task = process_tasks.find((row) => row.status === "Ready");
		if (ready_task) return { key: `task:${ready_task.name}`, title: ready_task.task_name,
			detail: process_task_next_instruction(ready_task), status: ready_task.status,
			colour: "green" };
			if (flow?.all_job_cards_completed && !flow?.material_run_job_end_pending_count &&
				!(flow?.open_pre_receipt_drafts || []).length &&
				flow?.remaining_output_qty > 0.000001 && !flow?.reject_completion_block_reason &&
			flow?.wip_bin_receipt_ready !== false && permissions.production_receipt) {
			return { key: "production-material", title: __("Receive manufactured product"),
				detail: __("Prepare and confirm the finished-goods Manufacture receipt"),
				status: __("Next Step"), colour: "green" };
		}
		if (flow?.all_job_cards_completed && !flow?.erp_consumption_submission_ready) {
			return { key: "production-material", title: __("ERP operation update pending"),
				detail: flow.erp_consumption_submission_reason,
				status: __("ERP Update Required"), colour: "orange" };
		}
		if (flow?.wip_bin_receipt_ready === false) {
			return { key: "production-material", title: __("Complete WIP-bin consumption"),
				detail: flow.wip_bin_receipt_block_reason,
				status: __("Action Required"), colour: "orange" };
		}
		if (context.work_order_attention?.severity === "warning") {
			return { key: "work-order-attention", title: __("Supervisor ERP attention"),
				detail: context.work_order_attention.message, status: __("Attention"), colour: "orange" };
		}
		return { key: "active-card", title: context.card.card_number,
			detail: context.cycle ? `${__("Cycle")}: ${context.cycle.status}` : __("Waiting for activation"),
			status: context.card.current_state, colour: indicator(context.card.current_state) };
	}

	function row_effective_job_card(row) {
		return row.cfg_kanban_job_card || row.job_card;
	}

	function material_entry_live_action(row) {
		const needs_scan = !["Draft", "Confirmed"].includes(row.trace_status);
		return { key: `stock-entry:${row.name}`,
			title: needs_scan ? __("Scan or verify material") : __("Submit material movement"),
			detail: `${row.purpose} · ${row.name}`,
			status: needs_scan ? __("Scan Required") : __("Ready to Submit"),
			colour: needs_scan ? "orange" : "green" };
	}

	function process_task_next_instruction(task) {
		if (task.status === "Ready") return __("Start this required process task");
		if (task.status === "In Progress") return __("Complete this process task");
		if (task.status === "Awaiting Verification") return __("Supervisor verification is required");
		return __("Resolve this blocking process task");
	}

	function execution_live_action(row, action) {
		const instructions = {
			start: __("Start this operation"),
			report_progress: __("Report the current good and reject quantities"),
			complete: __("Complete the ERPNext Job Card"),
			close: __("Close the completed Kanban Cycle"),
		};
		return { key: `execution:${row.name}`, title: `${row.sequence}.${row.lane_sequence || 1} ${row.operation}`,
			detail: `${instructions[action] || row.workstation || __("Continue operation")} · ${row.good_qty || 0} / ${row.target_qty || row.allocated_qty || 0}`,
			status: __("Next Step"), colour: action === "start" ? "green" : "blue" };
	}

	function render_live_current_action() {
		const action = current_live_action(state.context);
		if (!state.operator || !action) {
			$current_action.hide().empty();
			return;
		}
		state.current_live_focus = action.key;
		const e = frappe.utils.escape_html;
		$current_action.html(`<div class="cfg-live-action-copy">
			<span class="indicator-pill ${action.colour} cfg-live-connection">${state.live_checked_at ? __("Live") : __("Connecting")}</span>
			<div><small>${__("Current action")}</small><strong>${e(action.title)}</strong>
				<span>${e(action.detail || "")}</span></div>
			<span class="indicator-pill ${action.colour}">${e(action.status)}</span></div>
			<div class="cfg-live-action-buttons"><button class="btn btn-primary btn-sm cfg-go-current-work">${__("Go to current work")}</button>
			<button class="btn btn-default btn-sm cfg-refresh-live">${__("Refresh")}</button></div>`).show();
		$current_action.find(".cfg-go-current-work").on("click", () => scroll_to_live_action(true));
		$current_action.find(".cfg-refresh-live").on("click", () => check_live_updates(true));
	}

	function scroll_to_live_action(force) {
		if (!state.current_live_focus || (!force &&
			Date.now() - state.last_operator_interaction_at < manual_scroll_guard_ms)) return;
		const target = $root.find("[data-live-focus]").filter((index, element) =>
			$(element).attr("data-live-focus") === state.current_live_focus).get(0);
		if (!target) return;
		state.auto_scrolling = true;
		target.scrollIntoView({ behavior: "smooth", block: "center" });
		window.setTimeout(() => { state.auto_scrolling = false; focus_scanner(); }, 900);
	}

	function live_scroll_container() {
		return $root.closest(".layout-main-section-wrapper").get(0) || document.scrollingElement;
	}

	function describe_live_change(before, after) {
		if (!before.cycle && after.cycle) return __("Supervisor approval received — production has been released");
		const old_executions = Object.fromEntries((before.executions || []).map((row) => [row.name, row]));
		const changed_execution = (after.executions || []).find((row) =>
			!old_executions[row.name] || old_executions[row.name].status !== row.status);
		if (changed_execution) return __("{0} is now {1}", [changed_execution.operation, changed_execution.status]);
		const old_tasks = Object.fromEntries((before.process_tasks || []).map((row) => [row.name, row]));
		const changed_task = (after.process_tasks || []).find((row) =>
			!old_tasks[row.name] || old_tasks[row.name].status !== row.status);
		if (changed_task) return __("{0} is now {1}", [changed_task.task_name, changed_task.status]);
		if (before.effective_work_order?.status !== after.effective_work_order?.status) {
			return __("Work Order status changed to {0}", [after.effective_work_order?.status || __("Not assigned")]);
		}
		if (before.cycle?.status !== after.cycle?.status) {
			return __("Kanban Cycle status changed to {0}", [after.cycle?.status || __("Completed")]);
		}
		return __("The open Kanban card was updated");
	}

	function set_scanner_message(message, color) {
		state.scanner_message = message;
		const indicator_color = color || "green";
		const operator_camera = (!state.operator || state.awaiting_operator_scan)
			? `<button type="button" class="btn btn-primary btn-sm cfg-operator-camera-header">${__("Scan Operator with Camera")}</button>`
			: "";
		$scanner_status.html(`<div class="cfg-scanner-ready ${indicator_color}">
			<span class="indicator-pill ${indicator_color}">${frappe.utils.escape_html(message)}</span>
			<small>${__("No field selection or deletion is required. Scanner suffix should be Enter.")}</small>
			${operator_camera}
		</div>`);
		$scanner_status.find(".cfg-operator-camera-header").on("click", scan_operator_qr);
	}

	function show_scanner_help() {
		const dialog = new frappe.ui.Dialog({
			title: __("Hands-free Scanner Controls"),
			size: "large",
			primary_action_label: __("Close"),
			primary_action: () => dialog.hide(),
		});
		dialog.$body.html(`<div class="cfg-scanner-help">
			<p>${__("Lorry routes: CFG:CMD:VIEW_LORRY_ROUTE shows customer names and addresses without a Site QR. EDIT_ROUTE_SEQUENCE opens Supervisor planning. Scan a lorry card or Plan; select an exact numbered trip/Plan if several apply. ROUTE_TEMPLATE selects a preset; ROUTE_ADD_STOP and ROUTE_ASSIGN_PLAN capture customer/source choices. ROUTE_MOVE_UP / ROUTE_MOVE_DOWN provide scanner and touch alternatives to dragging. ROUTE_SAVE_DRAFT / ROUTE_APPROVE_SEQUENCE choose the action, then Confirm. Drivers select the assigned Stop and scan Customer Site QR when the Supervisor policy requires it, then Confirm. ROUTE_SHEET_CAMERA / ROUTE_SHEET_REFRESH and standard numbered choice paging work throughout. ROUTE_SHEET_REASON arms the reason for ROUTE_CANCEL_SHEET / ROUTE_CLOSE_SHEET / ROUTE_VOID_PENDING. Cancel preserves pending requests. All action names use CFG:CMD:.")}</p>
			<p>${__("Direct Customer Return: scan CFG:CMD:DIRECT_CUSTOMER_RETURN to select Company, Customer and inspection custody without a Customer Site QR. Numbered inputs take exact values; RETURN_ITEMS / RETURN_ADD_ITEM and numbered columns enter physical Items and Material Qty. RETURN_NEXT_ITEM / RETURN_PREVIOUS_ITEM change rows; RETURN_INPUTS returns to headers. RETURN_REASON arms the reason and RETURN_CAMERA opens camera. Confirm reviews stock UOM quantities; Confirm again issues the temporary QC custody note. RETURN_EDIT corrects before submission. RETURN_RECONCILE reads a pending result; RETURN_VOID_REASON, a reason and RETURN_VOID_PENDING void only an unrecorded intake. Cancel retains pending details. All action commands use CFG:CMD:; print them using Scanner Command Labels.")}</p>
			<p>${__("Keep this page open in full-screen or kiosk mode. Scan cards directly; the previous number is cleared automatically.")}</p>
			<table class="table table-bordered"><thead><tr><th>${__("Function key")}</th><th>${__("Barcode / QR payload")}</th><th>${__("Action")}</th></tr></thead><tbody>
			<tr><td>F1</td><td><code>CFG:CMD:HELP</code></td><td>${__("Show this guide")}</td></tr>
			<tr><td>F2</td><td><code>CFG:CMD:SWITCH_OPERATOR</code></td><td>${__("Next scan identifies the new operator")}</td></tr>
			<tr><td>F3</td><td><code>CFG:CMD:NEXT_CARD</code></td><td>${__("Clear the display and accept the next card")}</td></tr>
			<tr><td>F4</td><td><code>CFG:CMD:CAMERA_CARD</code></td><td>${__("Open camera scanner")}</td></tr>
			<tr><td>F8</td><td><code>CFG:CMD:END_SESSION</code></td><td>${__("End operator session after confirmation")}</td></tr>
			</tbody></table>
			<p><strong>${__("Card and operation commands")}</strong>: <code>CFG:CMD:ACTIVATE</code>, <code>CFG:CMD:ACCEPT_OWNER</code>, <code>CFG:CMD:TRANSFER_OWNER</code>, <code>CFG:CMD:START</code>, <code>CFG:CMD:REPORT_PROGRESS</code>, <code>CFG:CMD:GO_TO_CURRENT_WORK</code>, <code>CFG:CMD:CLOSE_CYCLE</code>.</p>
			<p><strong>${__("Production material commands")}</strong>: <code>CFG:CMD:START_MATERIAL_RUN</code>, <code>CFG:CMD:CANCEL_MATERIAL_RUN</code>, <code>CFG:CMD:PREPARE_MATERIALS</code>, <code>CFG:CMD:RECORD_WIP_BIN_USE</code>, <code>CFG:CMD:RECORD_LOOSE_WIP_USE</code>, <code>CFG:CMD:PREPARE_LOOSE_WIP_CONSUMPTION</code>, <code>CFG:SELECT:1</code>, <code>CFG:QTY:MATERIAL:10</code>, <code>CFG:CMD:SCAN_MATERIALS</code>, <code>CFG:CMD:NO_SOURCE</code>, <code>CFG:CMD:FULL_BIN</code>, <code>CFG:CMD:SUBMIT_MATERIALS</code>, <code>CFG:CMD:PREPARE_RECEIPT</code>.</p>
            <p>${__("Material tables: Table Columns / CFG:CMD:MATERIAL_TABLE_COLUMNS opens personal column choices. Select CFG:SELECT:1 through CFG:SELECT:6; COLUMN_SHOW_HIDE, COLUMN_UP, COLUMN_DOWN and COLUMN_RESET use the CFG:CMD: prefix. Confirm applies the layout; Cancel keeps it unchanged. Item and Actual Qty always stay visible. Preferences belong to this ERP login and Kanban employee on this browser. Manufacture Receipt: select a displayed editable material with CFG:SELECT:n, then CFG:QTY:MATERIAL:n (or +n). NEXT_MATERIALS / PREVIOUS_MATERIALS page ten choices at a time. Recorded Material Run quantities remain controlled by Correct Material Use.")}</p>
            <p>${__("Reservations / Consume Pending: CFG:CMD:RESERVATIONS. Inspect the current Card's exact Work Order or scan a tag/bin in this dialog. RESERVATION_CONSUME_PENDING filters recorded physical use; RESERVATION_ALL restores all owners. Select 1–10, RESERVATION_RELEASE reviews every affected unused/Draft quantity, RESERVATION_REASON arms a reason, then Confirm. Only an authorized Supervisor may release. Used quantity remains for settlement or controlled correction. RESERVATION_OPEN_WORK opens an owning Card only while its original Cycle is still active. RESERVATION_SOURCE / REFRESH / NEXT / PREVIOUS and RESERVATION_RETRY use the CFG:CMD: prefix; Cancel closes safely and retains unconfirmed release details. No Stock Entry is submitted or deleted here.")}</p>
            <p>${__("Certificate Settlements opens Pending Settlements. Completed/cancelled Runs are in History. Scan CFG:CMD:SETTLEMENT_PENDING or SETTLEMENT_HISTORY to switch views; all SETTLEMENT_* commands use the CFG:CMD: prefix. SETTLEMENT_SEARCH arms the next Run, Cycle, Repack or visible output-tag ID. SETTLEMENT_FROM_DATE / SETTLEMENT_TO_DATE arm YYYY-MM-DD physical finish dates; both dates are inclusive. SETTLEMENT_APPLY_FILTERS loads results; SETTLEMENT_CLEAR_FILTERS clears search/dates; SETTLEMENT_REFRESH reloads from page one. SETTLEMENT_NEXT / SETTLEMENT_PREVIOUS fetch server pages. Numbered choices remain Select 1–10, including displayed page choices. Confirm reviews only an explicitly selected Run; Cancel closes safely. History remains read-only. Operational retry/cancellation uses the existing Supervisor review and reason. All audit records are retained.")}</p>
			<p>${__("An unacknowledged Certificate Progress report is saved in this browser. Reopen and scan Confirm to retry the same micro-lot unchanged; Cancel and refresh retain it. Corrections are enabled only after the server confirms rejection. Do not clear browser storage or repeat the micro-lot in another browser.")}</p>
			<p>${__("Start Material Run enforces warehouse-local FEFO and rejects expired tags. An unrestricted supervisor can scan CFG:CMD:APPROVE_MATERIAL_FEFO_OVERRIDE, select the Work Order context with CFG:SELECT:n, scan a reason, then Confirm. The approval covers the entire Work Order and all later micro-runs/cards; CFG:CMD:REVOKE_MATERIAL_FEFO_OVERRIDE revokes it. Expired material is never allowed. Cancel safely closes either dialog.")}</p>
            <p>${__("Number Input labels: Scanner Help → Print Command Labels → Number Input Values creates Plain Numbers and Add Numbers QR codes. In Start Material Run, 100 sets New Output Boundary; +5 changes 100 to 105 (blank starts at zero). These raw numbers do not change Material Quantity; use CFG:QTY:MATERIAL:n for that. Numeric physical source IDs keep their server lookup priority. Scan CFG:CMD:MATERIAL_RUN_BOUNDARY first to explicitly use a conflicting number as the boundary. Addition to text is refused; existing numbered selection and other pages retain their own rules.")}</p>
            <p>${__("Card → Material Run Scan Commands: Normal Flow preserves existing scanning. Normal and CMD also accepts the same compound bag QR as Certification, using the approved Certificate Type identifiers and configured boundary/expiry fields. CMD: data fills reviewed fields; scans without CMD: follow normal source, quantity, hopper and boundary rules. Scan CFG:CMD:MATERIAL_RUN_DATA for guidance, MATERIAL_RUN_DATA_CAMERA for the camera, or MATERIAL_RUN_DATA_CLEAR to remove a mistaken label. All actions use CFG:CMD:. A data QR never replaces the physical source tag or changes its certificate. Confirm records the run; Cancel restores focus.")}</p>
			<p>${__("Start Material Run shows an ordered Ready to confirm checklist: new output boundary when required, destination Hopper if configured, previous-operation Hopper input, then each configured material quantity and physical source. Red rows show missing/invalid evidence; green rows show checked quantities and sources. Recognized physical sources may be scanned out of order and map by Item. A source-first scan waits for quantity. CFG:SELECT:n selects a material; NEXT_MATERIALS/PREVIOUS_MATERIALS page choices. CFG:CMD:MATERIAL_RUN_BOUNDARY explicitly captures the new output boundary next; incoming source boundaries never replace it. Touch uses Apply Quantity and Read Scan. Confirm rechecks stock, FEFO and input certificates; Cancel returns scanner focus.")}</p>
			<p>${__("Start Material Run keeps Next action, Latest validation result and the scanner dock visible. All details stay expanded below; scan CFG:CMD:SCROLL_DOWN, CFG:CMD:SCROLL_UP, CFG:CMD:SCROLL_TOP or CFG:CMD:SCROLL_BOTTOM to scroll only those details. These view commands retain quantities, material selection, CMD/boundary capture and the latest result; they never post or confirm. Green means captured/checked for final revalidation, amber means checking and red means rejected or missing input. Full error text remains in the details.")}</p>
			<p>${__("Report Certificate Progress keeps this micro-lot's Good/Reject totals, Latest validation result, Next action and scanner visible. All certificate fields, source/output balances, receiving-tag choices and full diagnostics stay expanded below; the same SCROLL_UP/DOWN/TOP/BOTTOM labels scroll only details. Reuse Certificate Output Tag, Certificate Data, numbered field selection, Good/Reject quantities, configured CMD bag labels, Confirm and Cancel. A receiving-tag warning requires an explicit choice. If acknowledgement is lost, Confirm retries the original saved micro-lot unchanged; Cancel/reopen and refresh retain it. Corrections unlock only after confirmed rejection. Physical progress does not release certified stock; exact source Manufacture and submitted Repack remain authoritative.")}</p>
			<p>${__("Production and Process Card Report Progress keeps Good/Reject totals, Latest validation result, Next action and the scanner dock visible. Other fields stay expanded below; the same SCROLL_UP/DOWN/TOP/BOTTOM labels scroll details without changing the report. Existing Good/Reject and Material Quantity labels retain their meaning. CFG:CMD:PROGRESS_CHECKS lists editable, visible operation checks; scan Select 1–10 and the value, or PROGRESS_YES / PROGRESS_NO for a selected checkbox. Next/Previous Material Choices page checks or Select values while choosing a check. CFG:CMD:PROGRESS_MATERIALS returns to actual material selection (0 keeps BOM use). Conditional, required and read-only rules still apply. Confirm submits once after required checks; server rejection stays inline with full text below. If the report outcome is unknown, Cancel, refresh the Card and check recorded progress before reporting again.")}</p>
            <p>${__("Supervisor short close: scan the exact Production Card, then CFG:CMD:PRODUCTION_SHORT_CLOSE. Select a numbered action, scan CFG:QTY:GOOD:n and a reason, then Confirm. Approve, Replan and Finalize have separate command labels. Finalize requires normal ERP Manufacture, material settlement and QC. Cancel retains an unacknowledged request; Confirm checks the same request. The original WO target is kept; missing output is never reported as loss.")}</p>
			<p>${__("Work Order yield/quantity exceptions: scan CFG:CMD:APPROVE_WO_YIELD or CFG:CMD:REVOKE_WO_YIELD, choose context, scan reason and Confirm. Corrections: CFG:CMD:CORRECT_MATERIAL_USE, choose operation then allocation with CFG:SELECT:n, scan CFG:QTY:MATERIAL:n and a reason, then Confirm. Cancel is safe. Submitted ERP records require controlled recovery. For certificate-controlled material, prepare Start Material Run with Quantity, source tag and Confirm while Ready, then Start Operation. Both input gate stages are checked before each run and again at progress. Progress actual material quantities use each component stock UOM. Lists use ten numbered choices per page; CFG:CMD:NEXT_MATERIALS and CFG:CMD:PREVIOUS_MATERIALS change pages.")}</p>
			<p>${__("Compound certificate data QR")}: <code>CMD:DATE:2027-06-30CMD:BOUNDARY:001234</code> (${__("or use && between segments; identifiers follow the released certificate schema")}). <code>CFG:CMD:CERTIFICATE_DATA</code> ${__("opens numbered configured fields; Camera Scan Certificate Data uses the same validator. Invalid scans keep previous values. Scan Confirm to record, Cancel to close.")} <code>CFG:CMD:RECEIPT_VERIFY_BINDINGS</code> ${__("reviews and confirms certified input mappings before manufacture; required Automatic bindings cannot be bypassed.")}</p>
			<p><strong>${__("Certificate Process commands")}</strong>: <code>CFG:CMD:START_CERTIFICATE_PROCESS</code>, <code>CFG:CMD:COMPLETE_CERTIFICATE_PROCESS</code>, <code>CFG:CMD:REPORT_CERTIFICATE_PROGRESS</code>, <code>CFG:CMD:CLOSE_CERTIFICATE_PROCESS</code>, <code>CFG:CMD:SUBMIT_CERTIFICATE_PROCESS</code>, <code>CFG:CMD:CANCEL_CERTIFICATE_PROCESS</code>. Unified Material Inputs also use <code>CFG:CMD:ADD_CERTIFICATE_INPUT</code>, <code>CFG:CMD:REMOVE_CERTIFICATE_INPUT</code>, numbered <code>CFG:SELECT:1</code>–<code>CFG:SELECT:10</code> and Next/Previous Material Choices. Field-arm commands are <code>CFG:CMD:CERTIFICATE_OUTPUT_TAG</code>, <code>CFG:CMD:CERTIFICATE_BATCH</code>, <code>CFG:CMD:CERTIFICATE_EXPIRY</code>, <code>CFG:CMD:CERTIFICATE_SERIAL_START</code>, and <code>CFG:CMD:CERTIFICATE_SERIAL_END</code>. Scan the field command and then its physical/value barcode.</p>
			<p>${__("Finish Once: enable the Master setting for shared certification. CLOSE_CERTIFICATE_PROCESS finishes physical work and frees the Card while exact-source settlement continues. CFG:CMD:CERTIFICATE_SETTLEMENTS opens the same Card’s finished Runs; use numbered choices, including the displayed next/previous page choices. A Supervisor can scan CFG:CMD:CERTIFICATE_SETTLEMENT_REASON, a detailed reason, then Confirm to retry a failed settlement. In that review only, CFG:CMD:CANCEL_CERTIFICATE_PROCESS cancels the selected pending Run after physical reconciliation. CFG:CMD:CANCEL closes the dialog without changing stock. Draft Review still needs authorized office submission; certified additions remain blocked until Repack submits. Compatible cycles from the same production Work Order can scan the same pending output tag after the earlier cycle is physically finished. Each keeps separate reports and source claims; settlement follows physical increment order. The entire shared tag remains blocked until every pending increment settles. Batch, certificate revision, shared fields and expiry must match. Reconcile later increments before cancelling an earlier one.")}</p>
            <p>${__("Printed Item Barcode gate: when enabled on the released Certificate Process, scan START_CERTIFICATE_PROCESS, the printed ERPNext Item Barcode, the exact Stock Tag/bin and Material Quantity, then Confirm. Each new source lot needs its own printed barcode. CFG:CMD:CERTIFICATE_ITEM_BARCODE re-arms the printed barcode step. Select a numbered input before editing its quantity; that same lot keeps its verification. Use ADD_CERTIFICATE_INPUT to arm another lot after editing. Changed Batch or bin contents requires a new scan. Cancel is safe and restores scanner focus. Item identity barcodes are not command labels.")}</p>
            <p>${__("Before starting shared Certification, select sources and quantities, then scan CFG:CMD:CERTIFICATE_OUTPUT_TAG and the intended receiving tag. A different source Work Order warns on the first active-tag top-up. Select 1 = Use Separate Tag (inputs are kept), or 2 = Continue With Standalone Top-Up only when offered; Confirm applies the choice, then Confirm starts. Unverified genealogy requires a separate tag. Changed destinations/genealogy are reviewed again when reporting output. Cancel is safe throughout and scanner focus is restored.")}</p>
			<p><strong>${__("Work Order Process Certificates")}</strong>: ${__("Use the normal Start Operation, Start Material Run, Material Quantity, physical source-tag, Report Progress, Scan Material Tags, Submit Material Entry, Confirm, Cancel, and numbered Select labels. Certificate gates run automatically for the configured Operation; do not scan the same material again from the main Production Card after a Process/Station Card recorded it against the shared Job Card.")}</p>
			<p><small>${__("Material Run Control is optional per operation. When enabled, scan Start Material Run, select the operation if requested, scan the first output serial/boundary when required, then scan Material Quantity and the physical source Stock Tag for each tracked component. Confirm opens the run. Prepare Receipt uses finalized Material Run actuals; unused BOM balances stay in stock. Printed expiry stays consistent within each Process Card cycle. At receipt, scan CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY or CFG:CMD:RECEIPT_STANDARD_EXPIRY; CFG:CMD:RECEIPT_BATCH arms the next Finished Batch ID scan. Automatic expiry copying requires one matching consumed printed date. Save an older Manufacture Draft and reopen Scan Material Tags to refresh its inputs. Ordinary operations and No Run Tracking components retain normal material confirmation.")}</small></p>
			<p><small>${__("Bundle / Tag Finished Output: scan PACK_FINISHED_OUTPUT, the Workstation Queue Card, select the exact Work Order with CFG:SELECT:1–10, set CFG:QTY:GOOD:n, scan an unused main tag, a compatible Active main tag for an in-place top-up, or an empty Production Output Container, then Confirm. Existing tags accept several reported increments for the same Work Order; their posted quantity stays unchanged and the tag is held until Manufacture submits. Use the exact existing Batch. Active-tag top-ups cannot use a new bin or early certification; separate new tags keep their existing early-handoff policy. OUTPUT_TAG / OUTPUT_BIN / OUTPUT_STATION re-arm identities; OUTPUT_REASON arms notes. Handoff/inherited-data bundles can combine compatible tranches with OUTPUT_COMBINE. Enter only the quantity that fits; the remaining tranche quantity stays available. First Confirm or OUTPUT_REVIEW shows the exact source allocation, then Confirm records it. OUTPUT_PROGRESS selects one exact report instead. Multiple expiry/shared-value groups require an explicit numbered group. OUTPUT_BATCH sets the planned Batch. Pending unbound, unclaimed bins accept more same-WO output; compatible ERP-backed bins retain their current fill and are held until Manufacture posts. NEXT_MATERIALS / PREVIOUS_MATERIALS page choices. CANCEL_OUTPUT_DECLARATION selects a declaration for reason-bound cancellation; PACK_FINISHED_OUTPUT returns to bundling. Cancel exits. Pending confirmations retain their original payload across reopen/refresh. These are reported-good reservations; supervisor receipt submission activates stock.")}</small></p>
			<p><small>${__("FEFO / FIFO Isolation: STOCK_ISOLATION opens Logistics; scan tag/bin, select the exact numbered target, ISOLATE_STOCK or RELEASE_STOCK, reason and Confirm. ISOLATION_SOURCE arms a new source; Next/Previous Material Choices page targets; Cancel exits. Bin rules cover current/future loads until released; tag rules follow stock splits/replacements. Batch rules remain independent. An unrestricted Supervisor with Override permission is required. Explicit scans still enforce normal validity.")}</small></p>
			<p><small>${__("Production rejects: recorded Good plus verified Reject/loss can reach the unchanged Job Card target. Use CFG:CMD:COMPLETE_JOB_CARD, settle materials, then CFG:CMD:PREPARE_RECEIPT for accepted good stock only. The receipt shows ERP gross and process loss separately. Unproduced work still uses Supervisor Short Close.")}</small></p>
			<p><small>${__("Read-only genealogy: CFG:CMD:GENEALOGY opens live contents and five latest quantity/movement activities. GENEALOGY_HISTORY / GENEALOGY_DETAILS opens one 20-row History section; GENEALOGY_OVERVIEW returns to current facts. GENEALOGY_FILTERS chooses a numbered filter; scan its exact value, then CONFIRM / GENEALOGY_SEARCH. Exact-reference search covers all dates unless you deliberately set dates. GENEALOGY_ALL_DATES / TODAY / 7_DAYS / 30_DAYS selects dates; GENEALOGY_CLEAR_FILTERS resets. GENEALOGY_INSPECT selects a fill/trace/Run for bounded detail; GENEALOGY_CONTAINER returns to fill episodes. A valid reading session revalidates the displayed page in the background without resetting scroll or extending operator inactivity. GENEALOGY_TAGS / GENEALOGY_SECTIONS then Select 1–10 choose tags or views. GENEALOGY_NEXT / PREVIOUS page current contents or the selected history page. GENEALOGY_PRINT freshly authorizes and prints the selected view; GENEALOGY_REFRESH retries current facts. SCROLL_UP / DOWN / TOP / BOTTOM scroll while the scanner stays ready. CANCEL clears the investigation; LOGISTICS_PANEL returns. All suffixes use CFG:CMD:.")}</small></p>
			<p><small>${__("Open Route: CFG:CMD:START_ROUTE_DELIVERY opens Plan/Site visit selection. PLAN_ROUTE_STOP, APPROVE_ROUTE_ORDER and SKIP_ROUTE_STOP are Supervisor actions. In the active route Session use ALLOCATE_ROUTE_STOCK, scan source or ERP Item/Batch, select prepared/unassigned stock, Material Qty and Confirm. ROUTE_CAMERA, numbered choices, paging and Cancel are supported. Trip Handover: CFG:CMD:TRIP_HANDOVER opens the full-page trip/Plan summary and per-item decisions. HANDOVER_NEXT_STEP follows the closure guide: open all Reviews, complete all movements, count the lorry once, then reuse that current count for each Plan. Its Scanner Help covers items, destinations, quantities, reasons, approval, unused cancellation and all destination movements. Old collected returns retain their QC receipt workflow. Guided leftovers: CFG:CMD:RECOVER_DISPATCH opens the active Review recovery. Select a route, RECOVERY_REASON, reason and Confirm. Scan sources; numbered loose row, Material Qty and Confirm. RECOVERY_PREPARE / POST each use Confirm. RECOVERY_CANCEL needs a new reason; Refresh/Camera/Source commands and paging are supported. Post, close a fresh D3 count and Finish Review. Close Route checks submitted delivery/proof and Plan stock without a whole-lorry count. CFG:CMD:CLOSE_DISPATCH_PLAN opens standalone Open Route Stock closure; choose the completed return Manifest, or CLOSE_PLAN_RETURN then scan it, DISPATCH_REVIEW_REASON and reason, Confirm. Use E5 for unresolved evidence. Dispatch reconciliation: CFG:CMD:REVIEW_DISPATCH opens the Plan review. FINISH_DISPATCH_REVIEW selects the closing choice; HOLD_DISPATCH_REVIEW and RESUME_DISPATCH_REVIEW need a reason. Scan a closed D3 KREC count, numbered choice and Confirm. DISPATCH_REVIEW_MOVEMENT arms submitted transfer evidence; CAMERA/COUNT/REASON/REFRESH commands are available. Close-trip stock-stays releases commitments; Continue Same Plan Overnight retains them until Resume. Panel navigation: CFG:CMD:DRIVER_ROUTE / LOGISTICS_PANEL switches the field panel, retaining the current Trip per operator. Customer product checks: VERIFY_DELIVERY_GOODS opens the current Session checklist; scan allocated Stock Tags / box or loaded bin QRs. Untagged stock: numbered Item/Batch, CFG:QTY:MATERIAL:&lt;count&gt;, CONFIRM. Green means the exact check was saved; DN submission and proof remain mandatory. Warehouse delivery/pickup: CFG:CMD:START_WAREHOUSE_DELIVERY opens prepared Plan/Site selection without a lorry. CONFIRM_CUSTOMER_ALLOCATION, CREATE_CUSTOMER_DELIVERY_NOTE and ACKNOWLEDGE_PICKUP operate on the current Customer Session. DELIVERY_RECIPIENT arms a recipient name. Numbered fields, Confirm/Cancel and DELIVERY_CAMERA are supported. Signature/photo tools use the existing private proof controls. Prepared Customer Delivery: CFG:CMD:START_PREPARED_DELIVERY opens Logistics. Scan the loaded Plan and exact Customer Site; use numbered choices and Confirm. Camera is available with PREPARED_DELIVERY_CAMERA; CANCEL exits. Continue with the existing Delivery Note/proof workflow. Release Stock Tag: CFG:CMD:RELEASE_CONTAINER_STOCK opens Logistics. Scan the source container or contained tag, select the exact numbered fill, Material Qty, an unused Main tag for internal/partial stock, reason and Confirm. A full physical-tag release can keep its existing tag. No destination bin, ERP consumption or warehouse movement is created. Intermediate Hopper WIP remains in Recover Hopper. Move / Repack received stock: CFG:CMD:MOVE_CONTAINER_STOCK opens Logistics. Tablets have Scan with Camera and source/destination/new-tag camera buttons; CFG:CMD:REPACK_CAMERA opens the general camera. Destination means an existing reusable container; unused range tags belong in Optional New Preprinted Main Tag after an empty bin is selected. Scan source, Material Qty, destination, reason and Confirm. Existing compatible destination stock keeps its tag and combines quantities. REPACK_SOURCE / REPACK_DESTINATION / REPACK_NEW_TAG / REPACK_REASON arm fields; numbered choices and Next/Previous Material Choices select fills. Cancel preserves any unacknowledged move for its original operator to retry. Operation Hopper WIP uses Recover Hopper.")}</small></p>
			<p><small>${__("Operation Hoppers: configure Fill Hopper on Rinse and Consume Hopper on Packing with the same Hopper Warehouse. In Start Material Run, scan the boundary, the physical Hopper, then each Material Quantity/source tag and Confirm. Rinse progress loads good output; Packing progress consumes the selected fill. Loaded and available quantities use the finished Item stock UOM. A Hopper may still contain WIP after this Operation Card allocation is complete: Cancel, Close Operation Cycle, then allocate the next cycle against remaining Job Card demand. The main Production Card shows the larger Work Order scope. Close Operation Cycle releases unused raw-material reservations; used quantities remain pending ERP settlement. PPHU Hopper Change records trace context only and does not load stock.")}</small></p>
            <p>${__("Permanent resources: scan CFG:RESOURCE:... or CFG:CMD:RESOURCE_CONTROL. Empty/Clean/Discrepancy/Hold/Reconcile/Outflow/Disposed QC use CFG:CMD:RESOURCE_EMPTY, RESOURCE_CLEAN, RESOURCE_DISCREPANCY, RESOURCE_HOLD, RESOURCE_RECONCILE, RESOURCE_OUTFLOW, RESOURCE_DISPOSE_QC with the CFG:CMD: prefix. Choose CFG:SELECT:n, scan physical count/quantity with CFG:QTY:MATERIAL:n (CFG:QTY:MATERIAL:0 for empty), reason, then Confirm. RESOURCE_QC opens the exact occupancy's Process Task; it does not start or approve QC. Cancel always returns scanner focus.")}</p>
			<p>${__("Closed-Work-Order Hopper recovery: CFG:CMD:RECOVER_HOPPER or Recover Hopper. Scan the source Hopper, select 1 Transfer remaining / 2 Confirm physically empty / 3 Discard remaining / 4 Carry into Work Order. Carry scans the new Work Order and selects its Rinse Job Card; it credits inherited WIP without another raw withdrawal. Scan destination for Transfer, CFG:QTY:MATERIAL:n (zero for Empty), reason, then Confirm. Cancel returns scanner focus. Reservations must be returned first; ERP-posted stock requires ERP recovery.")}</p>
			<p>${__("Supervisor recovery: CFG:CMD:RECOVER_MATERIAL_RUN. Select or scan the exact Material Run, then choose Release unused or Reconstruct hopper. Reconstruction scans the physical Hopper, CFG:QTY:MATERIAL:n for its confirmed quantity, and a reason. Release returns unused reservations only. Confirm/Cancel retain scanner focus; old packing use or mismatched quantities require separate reconciliation.")}</p>
			<p><strong>${__("PPHU trace commands")}</strong>: <code>CFG:CMD:PPHU_HOPPER_CHANGE</code>, <code>CFG:CMD:PPHU_BATCH_CHANGE</code>, <code>CFG:CMD:PPHU_OUTPUT_SERIAL</code>. Select an operation with <code>CFG:SELECT:n</code>, scan the physical Hopper/material tag when requested, scan the first affected output serial, then scan <code>CFG:CMD:CONFIRM</code>.</p>
			<p><strong>${__("Crew commands")}</strong>: <code>CFG:CMD:CREW</code>, <code>CFG:CMD:CREW_OPEN</code>, <code>CFG:CMD:CREW_JOIN</code>, <code>CFG:CMD:CREW_JOIN_SENIOR</code>, <code>CFG:CMD:CREW_JOIN_OVERSIGHT</code>, <code>CFG:CMD:CREW_JOIN_TEMP</code>, <code>CFG:CMD:CREW_BREAK</code>, <code>CFG:CMD:CREW_RESUME</code>, <code>CFG:CMD:CREW_LEAVE</code>, <code>CFG:CMD:CREW_MAIN</code>, <code>CFG:CMD:CREW_CONTEXT</code>, <code>CFG:CMD:CREW_CLOSE</code>.</p>
			<p><small>${__("Material source recovery: scan a Supervisor and exact Production Card, then CFG:CMD:MATERIAL_SOURCE_RECOVERY. Select the numbered draw group, scan SOURCE_RECOVERY_REVIEW, inspect tag and submitted receipt evidence, enter a reason and Confirm. Approval does not post stock. Normal Settle Material Runs and submitted ERP trace remain required. Mismatched current tag location must be reconciled first.")}</small></p>
			<p><small>${__("On an Available Process/Station Card, choose the exact numbered Job Card before Crew Controls when several targets are eligible. On a Workstation Queue Card, Crew Controls uses the selected Active/Ready work row.")}</small></p>
			<p><strong>${__("Progress dialog commands")}</strong>: <code>CFG:QTY:GOOD:+1</code>, <code>CFG:QTY:REJECT:+1</code>, <code>CFG:CMD:CONFIRM</code>, <code>CFG:CMD:CANCEL</code>.</p>
			<p><strong>${__("Message control")}</strong>: scan the next card to close an error and continue, or scan <code>CFG:CMD:DISMISS</code> to close it.</p>
			<div class="alert alert-warning">${__("A web page cannot receive scanner keys while the browser address bar is selected. Use full-screen/kiosk mode and configure the scanner to append Enter.")}</div>
		</div>`);
		dialog.onhide = focus_scanner;
		dialog.show();
		const $print = $(`<button class="btn btn-default mr-2">${__("Print Command Labels")}</button>`);
		$print.on("click", configure_scanner_command_sheet);
		dialog.get_primary_btn().before($print);
	}

	async function configure_scanner_command_sheet() {
		let catalog = [];
		let catalog_quantity_signature = "";
        let catalog_number_signature = "", catalog_request = 0, catalog_ready = false;
        let saved_quantity_steps = "1, 5, 10, 50, 100", saved_number_steps = "0, 1, 5, 10, 50, 100";
		let selected = new Set();
		let custom_labels = {};
		try {
			const saved = JSON.parse(localStorage.getItem(command_print_key) || "{}");
            if (typeof saved.quantity_steps === "string") saved_quantity_steps = saved.quantity_steps;
            if (typeof saved.number_steps === "string") saved_number_steps = saved.number_steps;
			selected = new Set(Array.isArray(saved.selected) ? saved.selected : []);
			custom_labels = saved.custom_labels && typeof saved.custom_labels === "object" ?
				saved.custom_labels : {};
		} catch (error) {
			localStorage.removeItem(command_print_key);
		}

		const dialog = new frappe.ui.Dialog({
			title: __("Configure Command Labels"),
			size: "extra-large",
			fields: [
				{ fieldname: "quantity_steps", label: __("Routine Good / Material Quantity Values"),
					fieldtype: "Data", reqd: 1, default: saved_quantity_steps,
					description: __("Creates Good +quantity plus absolute and additive Material Quantity commands. Change this list, then leave the field to refresh the catalogue.") },
                { fieldname: "number_steps", label: __("Number Input Values"), fieldtype: "Data",
                    default: saved_number_steps,
                    description: __("Creates raw plain-number and +number QR labels. Plain numbers set a value; +numbers add in supported numeric inputs. Up to 24 values, including zero. Blank omits these labels.") },
				{ fieldname: "command_selector", fieldtype: "HTML" },
			],
			primary_action_label: __("Print Selected"),
			primary_action: () => generate_sheet(false),
		});

		function quantity_steps() {
			return String(dialog.get_value("quantity_steps") || "")
				.split(",").map((value) => value.trim()).filter(Boolean);
		}

        function number_steps() {
            return String(dialog.get_value("number_steps") || "")
                .split(",").map(value => value.trim()).filter(Boolean);
        }

		function capture_editor() {
            if (!catalog_ready) return;
			const $body = dialog.get_field("command_selector").$wrapper;
			selected = new Set();
			custom_labels = {};
			$body.find(".cfg-command-print-row").each(function () {
				const index = Number($(this).data("index"));
				const row = catalog[index];
				if (!row) return;
				if ($(this).find(".cfg-command-select").prop("checked")) selected.add(row.payload);
				const custom = String($(this).find(".cfg-command-custom-label").val() || "").trim();
				if (custom) custom_labels[row.payload] = custom;
			});
		}

		function render_catalog() {
			const e = frappe.utils.escape_html;
			const grouped = {};
			catalog.forEach((row, index) => {
				(grouped[row.category] ||= []).push({ row, index });
			});
			const groups = Object.entries(grouped).map(([category, rows]) => `
				<section class="cfg-command-print-group mb-4">
					<h4>${e(category)}</h4>
					${rows.map(({ row, index }) => `<div class="cfg-command-print-row" data-index="${index}" style="display:grid;grid-template-columns:28px minmax(210px,1fr) minmax(220px,1fr);gap:10px;align-items:center;padding:8px;border-bottom:1px solid var(--border-color);">
						<input class="cfg-command-select" type="checkbox" ${selected.has(row.payload) ? "checked" : ""} aria-label="${e(__("Select {0}", [row.label]))}">
						<div><strong>${e(row.label)}</strong><small class="d-block text-muted"><code>${e(row.payload)}</code>${row.key ? ` · ${e(row.key)}` : ""}</small></div>
						<input class="form-control cfg-command-custom-label" maxlength="100" value="${e(custom_labels[row.payload] || "")}" placeholder="${e(__("Optional custom / translated label"))}">
					</div>`).join("")}
				</section>`).join("");
			const $wrapper = dialog.get_field("command_selector").$wrapper;
			$wrapper.html(`<div class="cfg-command-print-tools mb-3">
				<button class="btn btn-sm btn-default cfg-command-select-all">${__("Select All")}</button>
				<button class="btn btn-sm btn-default cfg-command-clear-all">${__("Clear All")}</button>
				<span class="text-muted ml-2">${__("Custom text changes only the printed title. The original command name and QR payload remain visible.")}</span>
			</div>${groups || `<div class="text-muted">${__("No printable commands are available.")}</div>`}`);
			$wrapper.find(".cfg-command-select-all").on("click", () => {
				$wrapper.find(".cfg-command-select").prop("checked", true);
			});
			$wrapper.find(".cfg-command-clear-all").on("click", () => {
				$wrapper.find(".cfg-command-select").prop("checked", false);
			});
		}

		async function load_catalog(preserve_editor = false) {
			if (preserve_editor) capture_editor();
            const ticket = ++catalog_request, quantities = quantity_steps(), numbers = number_steps();
            catalog_ready = false;
			const $wrapper = dialog.get_field("command_selector").$wrapper;
			$wrapper.html(`<div class="text-muted p-3">${__("Loading registered scanner commands...")}</div>`);
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.get_scanner_command_catalog",
				args: { quantity_steps: quantities, number_steps: numbers },
			});
            if (ticket !== catalog_request || !dialog.$wrapper.is(":visible")) return;
			catalog = response.message || [];
			catalog_quantity_signature = quantities.join(",");
            catalog_number_signature = numbers.join(",");
			const available = new Set(catalog.map((row) => row.payload));
			selected = new Set([...selected].filter((payload) => available.has(payload)));
			custom_labels = Object.fromEntries(
				Object.entries(custom_labels).filter(([payload]) => available.has(payload))
			);
			render_catalog();
            catalog_ready = true;
		}

		function save_editor() {
			localStorage.setItem(command_print_key, JSON.stringify({
				selected: [...selected], custom_labels,
                quantity_steps: String(dialog.get_value("quantity_steps") || ""),
                number_steps: String(dialog.get_value("number_steps") || ""),
			}));
		}

		async function generate_sheet(print_all) {
			capture_editor();
			if (!catalog_ready || catalog_quantity_signature !== quantity_steps().join(",") || catalog_number_signature !== number_steps().join(",")) {
				await load_catalog();
			}
            if (!catalog_ready) return frappe.msgprint(__("Wait for the current label choices to finish loading."));
			if (!print_all && !selected.size) {
				return frappe.msgprint(__("Select at least one command label to print."));
			}
			save_editor();
			print_scanner_command_sheet(
				quantity_steps(), [...selected], custom_labels, print_all, number_steps()
			);
		}

		dialog.show();
		const $print_all = $(`<button class="btn btn-default mr-2">${__("Print All")}</button>`);
		$print_all.on("click", () => generate_sheet(true));
		dialog.get_primary_btn().before($print_all);
		dialog.get_field("quantity_steps").$input.on("change", () => load_catalog(true));
        dialog.get_field("number_steps").$input.on("change", () => load_catalog(true));
		await load_catalog();
	}

	async function print_scanner_command_sheet(quantity_steps, selected_payloads, custom_labels, print_all, number_steps) {
		const popup = window.open("", "_blank", "width=1000,height=800");
		if (!popup) {
			frappe.msgprint(__("Allow pop-ups for this site to print scanner command labels."));
			return;
		}
		popup.document.write(`<p style="font-family:Arial;padding:20px">${__("Preparing command labels...")}</p>`);
		try {
			const response = await frappe.call({ method: "cfg_kanban.api.operator.get_scanner_command_sheet",
				args: { quantity_steps, selected_payloads, custom_labels, print_all: print_all ? 1 : 0, number_steps } });
			const labels = (response.message || []).map((row) => `<div class="command-label">
				<div class="command-title">${frappe.utils.escape_html(row.custom_label || row.label)}</div>
				${row.custom_label ? `<div class="command-standard">${__("Standard")}: ${frappe.utils.escape_html(row.label)}</div>` : ""}
				${row.key ? `<div class="command-key">${frappe.utils.escape_html(row.key)}</div>` : ""}
				<img src="${row.qr_svg}" alt="${frappe.utils.escape_html(row.label)}">
				<div class="command-payload">${frappe.utils.escape_html(row.payload)}</div>
			</div>`).join("");
			popup.document.open();
			popup.document.write(`<html><head><meta charset="utf-8"><title>${__("Kanban Scanner Command Labels")}</title>
				<style>@page{size:A4 portrait;margin:8mm}*{box-sizing:border-box}body{font-family:Arial,sans-serif;margin:0;color:#111}.heading{text-align:center;margin-bottom:3mm}.heading h2{margin:0}.sheet{display:grid;grid-template-columns:repeat(2,1fr);gap:3mm}.command-label{height:45mm;border:1.2mm solid #111;border-radius:2mm;padding:2.5mm;display:grid;grid-template-columns:1fr 27mm;grid-template-rows:auto auto 1fr auto;gap:1mm;break-inside:avoid}.command-title{font-size:4.5mm;font-weight:800}.command-standard{grid-column:1;font-size:2.8mm;font-weight:600;color:#444}.command-key{grid-column:1;font-size:7mm;font-weight:900;align-self:center}.command-label img{grid-column:2;grid-row:1/5;width:26mm;height:26mm;align-self:center}.command-payload{grid-column:1;font-family:monospace;font-size:2.6mm;font-weight:700;align-self:end;word-break:break-all}.note{text-align:center;font-size:2.8mm;margin-top:3mm}@media print{.no-print{display:none}}</style>
				</head><body><div class="heading"><h2>CFG KANBAN — SCANNER CONTROLS</h2></div><div class="sheet">${labels}</div>
				<div class="note">${__("Configure the fixed scanner to append Enter. Use full-screen or kiosk mode.")}</div>
				<script>window.onload=()=>window.print();<\/script></body></html>`);
			popup.document.close();
		} catch (error) {
			popup.close();
			throw error;
		}
	}

	function page_material_choices(value) {
		const active = state.active_progress_dialog;
		if (active?.dialog?.$wrapper?.is(":visible")) return handle_progress_material_quantity(active, value);
		const dialog = state.active_command_dialog;
		if (dialog?.$wrapper?.is(":visible") && dialog.cfg_material_page_handler) return dialog.cfg_material_page_handler(value);
		return scanner_command_message(__("Open Progress or Correct Material Use before paging material choices."));
	}

	function refresh_progress_material_guide(active) {
		const rows = active.dialog.get_value("actual_materials") || [];
		const page = active.material_page || 0;
		const guide = active.dialog.get_field("material_choices_guide");
		if (guide) guide.$wrapper.html(`<div class="alert alert-info">${__("Select a material on this page with CFG:SELECT:n, then scan Material Quantity in its stock UOM. NEXT_MATERIALS / PREVIOUS_MATERIALS change pages.")} (${page+1}/${Math.max(1,Math.ceil(rows.length/10))})<br>${rows.slice(page*10,page*10+10).map((item,index) => `${index+1}. ${frappe.utils.escape_html(item.item_code)} (${frappe.utils.escape_html(item.stock_uom)})`).join("<br>")}</div>`);
		active.refresh?.();
	}

	function handle_progress_material_quantity(active, value) {
		const rows = active.dialog.get_value("actual_materials") || [];
		const page_command = /^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.exec(value);
		if (page_command) {
			active.scan_mode="materials";
			active.material_page = Math.max(0,Math.min(Math.max(0,Math.ceil(rows.length/10)-1),(active.material_page || 0)+(page_command[1].toUpperCase() === "NEXT" ? 1 : -1)));
			active.material_index = null;
			refresh_progress_material_guide(active);
			return focus_progress_scanner();
		}
		const selected = /^CFG:SELECT:([1-9]|10)$/i.exec(value);
		if (selected) {
			const index = (active.material_page || 0)*10 + Number(selected[1])-1;
			if (!rows[index]) return active.set_feedback ? active.set_feedback("error",__("Material not selected"),__("That material number is not available.")) : frappe.msgprint(__("That material number is not available."));
			active.material_index = index;
			active.scan_mode="materials";
			active.set_feedback?.("info",__("Material selected"),`${rows[index].item_code} · ${rows[index].stock_uom}`);
		} else {
			const quantity = /^CFG:QTY:MATERIAL:([+]?\d+(?:\.\d+)?)$/i.exec(value);
			const row = active.material_index === null ? null : rows[active.material_index];
			if (!quantity || !row) return active.set_feedback ? active.set_feedback("error",__("Material not selected"),__("Select the exact material with CFG:SELECT:n before scanning Material Quantity.")) : frappe.msgprint(__("Select the exact material with CFG:SELECT:n before scanning Material Quantity."));
			const next = quantity[1].startsWith("+") ? Number(row.qty || 0)+Number(quantity[1]) : Number(quantity[1]);
			if (!Number.isFinite(next)) return active.set_feedback ? active.set_feedback("error",__("Invalid material quantity"),__("Scan a finite quantity.")) : frappe.msgprint(__("Scan a finite quantity."));
			row.qty = next;
			active.dialog.get_field("actual_materials").grid.refresh();
			active.scan_mode="normal";
			active.set_feedback?.("success",__("Material quantity captured"),`${row.item_code} · ${row.qty} ${row.stock_uom}`);
		}
		focus_progress_scanner();
	}

	async function apply_scanned_quantity(value) {
		const active = state.active_progress_dialog;
		if (!active || !active.dialog || !active.dialog.$wrapper.is(":visible")) {
			set_scanner_message(__("Quantity command ignored: open Report Progress first"), "orange");
			focus_scanner();
			return;
		}
		if ((active.same_owner && !active.same_owner()) || active.submitting || active.uncertain) return;
		const match = /^CFG:QTY:(GOOD|REJECT):([+-]?\d+(?:\.\d+)?)$/i.exec(value);
		if (!match) {
			frappe.show_alert({ message: __("Invalid quantity scan"), indicator: "red" });
			active.set_feedback?.("error",__("Invalid quantity scan"),value);
			return focus_progress_scanner();
		}
		const fieldname = match[1].toUpperCase() === "GOOD" ? "good_qty" : "reject_qty";
		const field = active.dialog.get_field(fieldname);
		if (!field || field.df.read_only) {
			frappe.show_alert({ message: __("You are not authorized to change this quantity"), indicator: "red" });
			active.set_feedback?.("error",__("Quantity not changed"),__("You are not authorized to change this quantity"));
			return focus_progress_scanner();
		}
		const instruction = match[2];
		const current = Number(active.dialog.get_value(fieldname) || 0);
		const next = instruction.startsWith("+") || instruction.startsWith("-")
			? current + Number(instruction)
			: Number(instruction);
		if (!Number.isFinite(next)) {active.set_feedback?.("error",__("Invalid quantity scan"),__("Scan a finite quantity."));return focus_progress_scanner();}
		await active.dialog.set_value(fieldname, Math.max(0, next));
		active.quantity_touched=true;
		active.set_feedback?.("success",__("Quantity captured"),`${match[1]} · ${Math.max(0,next)}`);
		frappe.show_alert({ message: __("{0} quantity: {1}", [match[1], Math.max(0, next)]), indicator: "green" });
		focus_progress_scanner();
	}

	function submit_active_progress() {
		const active = state.active_progress_dialog;
		if (!active || !active.dialog || !active.dialog.$wrapper.is(":visible")) {
			set_scanner_message(__("Nothing is ready to submit"), "orange");
			return focus_scanner();
		}
		if ((active.same_owner && !active.same_owner()) || active.submitting || active.uncertain) return active.submit_promise;
		if (active.definitions) {
			const issues=progress_check_issues(active);
			const good=active.dialog.get_value("good_qty"), reject=active.dialog.get_value("reject_qty");
			if (good === null || good === undefined || good === "" || !Number.isFinite(Number(good)) || Number(good)<0 || !Number.isFinite(Number(reject || 0)) || Number(reject || 0)<0) {
				progress_feedback(active,"error",__("Check progress quantity"),__("Enter finite, non-negative Good and Reject quantities."));return focus_progress_scanner();
			}
			if (issues.length) {progress_feedback(active,"error",__("Complete operation checks"),issues[0].message);return focus_progress_scanner();}
		}
		active.dialog.get_primary_btn().trigger("click");
		return active.submit_promise;
	}

	function cancel_active_dialog() {
		const active = state.active_progress_dialog;
		if (active && active.dialog && active.dialog.$wrapper.is(":visible")) active.dialog.hide();
		else focus_scanner();
	}

	function focus_progress_scanner() {
		const active = state.active_progress_dialog;
		if (!active || !active.dialog) return;
		window.setTimeout(() => {
			if (state.active_progress_dialog !== active || !active.dialog.$wrapper.is(":visible") || (active.same_owner && !active.same_owner())) return;
			if (active.coach) return active.coach.focus();
			const field=active.dialog.get_field("scanner_command"), input=field.$input?.[0];
			if (input) input.focus({preventScroll:true});else field.set_focus();
		}, 50);
	}

	async function load_card(token) {
		if (!token) return;
		if (!state.operator) return show_operator_login(false);
		try {
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.get_card_context",
				args: { token, operator_session_token: state.session_token },
				freeze: true,
				freeze_message: __("Loading Kanban card..."),
			});
			state.context = response.message;
			state.live_revision = null;
			state.live_checked_at = null;
			set_scanner_message(__("Card loaded. Scan another card at any time."), "green");
			render();
            await show_resource_availability();
			window.setTimeout(check_live_updates, 500);
		} finally {
			focus_scanner();
		}
	}

	function render() {
		$root.empty();
		set_scanner_message(state.awaiting_operator_scan
			? __("Scan the NEXT OPERATOR credential now")
			: (state.operator ? __("Scanner ready for Kanban card") : __("Scanner ready for operator credential")),
			state.awaiting_operator_scan ? "orange" : "green");
		$card_camera.toggle(Boolean(state.operator));
		if (!state.operator) {
			$current_action.hide().empty();
			$operator_identity.html(`<div class="cfg-production-identity-empty">
				<strong>${__("No active operator")}</strong><small>${__("Scan an operator credential to begin.")}</small></div>
				<button class="btn btn-default btn-sm refresh-shared-session">${__("Refresh Session")}</button>`);
			$operator_identity.find(".refresh-shared-session").on("click", refresh_console);
			const setup = state.access && state.access.can_manage_operators
				? `<p><a class="btn btn-default" href="/app/cfg-kanban-operator-profile">${__("Manage Operator Profiles")}</a></p>` : "";
			const development_proxy = state.access && state.access.can_use_development_proxy
				? `<p><button class="btn btn-warning cfg-development-proxy">${__("Use Development Employee Proxy")}</button></p>` : "";
			$root.html(`<div class="frappe-card text-center p-5"><h4>${__("Operator identification required")}</h4>
				<p class="text-muted">${__("Scan your personal operator QR. The terminal remains signed in to ERPNext.")}</p>
				<button class="btn btn-primary cfg-operator-camera">${__("Scan Operator QR with Camera")}</button>
				<button class="btn btn-default cfg-operator-login">${__("Enter Credential / PIN")}</button>
				${development_proxy}${setup}<small class="text-muted">${__("ERP terminal user")}: ${frappe.utils.escape_html((state.access && state.access.terminal_user) || "")}</small></div>`);
			$root.find(".cfg-operator-camera").on("click", scan_operator_qr);
			$root.find(".cfg-operator-login").on("click", () => show_operator_login(false));
			$root.find(".cfg-development-proxy").on("click", show_development_proxy_login);
			focus_scanner();
			return;
		}
		const e = frappe.utils.escape_html;
		$operator_identity.html(`<div class="cfg-production-operator-details"><small>${__("Active operator")}</small>
			<strong class="cfg-production-operator-name">${e(state.operator.employee_name)}</strong>
			<span class="cfg-production-operator-meta">${e(state.operator.employee)} · ${e(state.operator.kanban_role || "")}</span>
			${globalThis.cfg_field_ui?.mirrorBadge?.(state.operator) || ""}
			${state.operator.development_proxy ? `<span class="indicator-pill orange ml-2">${__("Administrator Proxy")}</span>` : ""}</div>
			<div class="cfg-production-station"><small>${__("Station")}</small><strong>${e(state.operator.station || "-")}</strong></div>
			<button class="btn btn-default btn-sm refresh-shared-session" title="${__("Refresh operator session")}" aria-label="${__("Refresh operator session")}">${__("Refresh")}</button>`);
		$operator_identity.find(".refresh-shared-session").on("click", refresh_console);
		if (state.access && state.access.can_use_development_proxy) {
			$("<button class='btn btn-warning btn-sm mb-3'>" + __("Change Development Proxy Employee") + "</button>")
				.appendTo($root).on("click", show_development_proxy_login);
		}
		if (!state.context) {
			$current_action.hide().empty();
			$root.append(`<div class="cfg-work-section-heading"><div><h3>${__("Active Work")}</h3>
				<small>${__("The scanned production card and its current execution appear here.")}</small></div>
				<span class="indicator-pill grey">0 ${__("Active")}</span></div>
				<div class="frappe-card empty-state text-muted text-center p-5">
				${__("No production card is selected. Scan a Kanban card to load the current work.")}</div>`);
			focus_scanner();
			return;
		}
		const { card, master, cycle, effective_work_order, work_order_attention, selected_job_card,
			executions, operation_summaries, production_progress, production_stock_entries, production_material_flow,
			process_tasks, service_tasks, pphu_events, certificate_process,
			service_identity_card, workstation_queue_card, workstation_queue,
			work_orders, route_warnings, production_reconciliation } = state.context;
		if (workstation_queue_card) {
			render_workstation_queue(card, workstation_queue || {});
			render_live_current_action();
			return;
		}
		const cycle_label = cycle ? `${document_link("cfg-kanban-cycle", cycle.name)}${status_line(cycle.status)}` : __("No active cycle");
		const work_order_label = master.control_type === "Certificate Process"
			? `<span class="text-muted">${__("Not used — no-BOM Certificate Process")}</span>`
			: effective_work_order
				? `${document_link("work-order", effective_work_order.name)}${status_line(effective_work_order.status, effective_work_order.docstatus)}`
				: document_link("work-order", null);
		const purchase_equivalent = master.control_type === "Purchase Replenishment" && master.purchase_uom
			? `<div class="text-muted"><small>${__("Planned supplier order")}: ${e(master.purchase_replenishment_qty || 0)} ${e(master.purchase_uom)} · ${__("1 {0} = {1} {2}", [master.purchase_uom, master.purchase_uom_conversion_factor || 1, master.stock_uom || ""])}</small></div>`
			: "";
		const overall_progress = production_progress ? `<div class="cfg-production-route-progress mt-3">
			<div class="d-flex justify-content-between"><strong>${__("Overall route progress")}</strong>
				<strong>${e(Number(production_progress.route_percent || 0).toFixed(1))}%</strong></div>
			<div class="progress mt-1 mb-1"><div class="progress-bar" role="progressbar"
				style="width:${Math.max(0, Math.min(100, Number(production_progress.route_percent || 0)))}%"></div></div>
			<small>${__("Cumulative operations")}: ${e(production_progress.route_good_qty || 0)} / ${e(production_progress.route_target_qty || 0)} ·
				${__("Completed operations")}: ${e(production_progress.completed_operations || 0)} / ${e(production_progress.operation_count || 0)} ·
				${e(production_progress.final_operation || "-")}: ${e(production_progress.final_good_qty || 0)} / ${e(production_progress.final_target_qty || 0)}</small>
		</div>` : "";
		$root.append(`<div class="cfg-work-section-heading"><div><h3>${__("Active Work")}</h3>
			<small>${__("Current scanned production card, ERP status, tasks and execution lanes.")}</small></div>
			<span class="indicator-pill blue">1 ${__("Selected")}</span></div>
			<div class="frappe-card p-4 mb-4 cfg-active-production-card" data-live-focus="active-card">
			<div class="d-flex justify-content-between align-items-start flex-wrap">
				<div><div class="d-flex align-items-center flex-wrap"><h3 class="mr-3 mb-1">${e(card.card_number)}</h3>
					<span class="indicator-pill blue mb-1">${e(card.card_type || __("Unspecified Card Type"))}</span></div>
					<div><strong>${e(card.item_code || master.item_code || card.asset || card.location_reference || card.task_schedule || "")}</strong>${card.kanban_qty ? ` · ${e(card.kanban_qty)} ${e(card.stock_uom || master.stock_uom || "")}` : ""}</div>${purchase_equivalent}
					<div class="text-muted">${e(master.control_type || card.card_behavior || "")} ${master.card_representation ? "· " + e(master.card_representation) : ""}${card.operation ? " · " + e(card.operation) : ""}</div></div>
				<div class="text-right"><small>${__("Card Status")}</small><br><span class="indicator-pill ${indicator(card.current_state)}">${e(card.current_state)}</span></div>
			</div><hr>
			<div class="row">
				<div class="col-sm-2"><small>${__("Master")}</small><div>${e(master.kanban_name || __("Service identity"))}</div></div>
				<div class="col-sm-2"><small>${__("Quantity")}</small><div>${e(card.kanban_qty)} ${e(card.stock_uom || master.stock_uom || "")}</div></div>
				<div class="col-sm-2"><small>${__("Automation")}</small><div>${e(master.automation_level)}</div>
					<small class="text-muted">${e(master.automation_policy_source || __("Master Override"))}</small></div>
				<div class="col-sm-3"><small>${__("Cycle")}</small><div>${cycle_label}</div></div>
				<div class="col-sm-3"><small>${__("Effective Work Order")}</small><div>${work_order_label}</div></div>
			</div>${overall_progress}<div class="cfg-card-actions mt-4"></div>
		</div>`);
        // Floor work comes directly after the main Card. Only presentation order
        // changes; lane order, controls, scanner commands and focus keys are kept.
        const prioritize_operations = master.control_type === "Production" && !service_identity_card;
        if (prioritize_operations) render_executions(executions || []);

        if (master.control_type === "Purchase Replenishment" && cycle) {
            $root.append(`<div class="alert ${cycle.purchase_status === "Purchase Attention Required" ? "alert-warning" : "alert-info"}" data-live-focus="purchase-result">
                <strong>${e(__("Purchase status"))}: ${e(cycle.purchase_status || cycle.status)}</strong><br>
                ${e(__("Material Request"))}: ${e(cycle.material_request || "—")} · ${e(__("Purchase Order"))}: ${e(cycle.purchase_order || "—")}
                ${cycle.purchase_status === "Purchase Attention Required" ? `<br>${e(__("Purchasing must review the existing Cycle and Retry Purchase Automation; do not activate another Card."))}` : ""}
            </div>`);
        }
		(route_warnings || []).forEach((warning) => $root.append(
			`<div class="alert alert-warning">${e(warning)}</div>`));
		if (production_reconciliation?.completed) {
			const related_closed = production_reconciliation.related_operation_cycles?.closed?.length || 0;
			$root.append(`<div class="alert alert-success"><strong>${__("Production cycle completed")}</strong><br>
				${__("ERPNext completion was verified and this reusable Card is Available for its next production cycle.")}
				${related_closed ? `<br>${__("Related operation Cards automatically closed and released")}: <strong>${e(related_closed)}</strong>` : ""}</div>`);
		} else if (production_reconciliation?.reason &&
			cycle && (["Production Complete", "Waiting FG Receipt"].includes(cycle.status) ||
				effective_work_order?.status === "Completed")) {
			$root.append(`<div class="alert alert-warning"><strong>${__("Production card is waiting to recycle")}</strong><br>
				${e(production_reconciliation.reason)}</div>`);
		}
		if (work_order_attention) {
			const attention_class = work_order_attention.severity === "info" ? "alert-info" : "alert-warning";
			const button_class = work_order_attention.severity === "info" ? "btn-info" : "btn-warning";
			$root.append(`<div class="alert ${attention_class} d-flex justify-content-between align-items-center flex-wrap" data-live-focus="work-order-attention">
				<div><strong>${__("ERP Work Order attention required")}</strong><br>${e(work_order_attention.message)}</div>
				<a class="btn ${button_class} btn-sm mt-2" href="/app/work-order/${encodeURIComponent(work_order_attention.work_order)}">${__("Open Work Order")}</a>
			</div>`);
		}
		if ((work_orders || []).length > 1) {
			$root.append(`<div class="frappe-card p-3 mb-3"><strong>${__("Work Orders claiming this Cycle")}</strong><div>${work_orders.map((row) =>
				`${document_link("work-order", row.name)} · ${e(row.status)}`).join("<br>")}</div></div>`);
		}
		const $actions = $root.find(".cfg-card-actions");
        add_action($actions, __("Reservations / Consume Pending"), "btn-default", () => open_reservations());
		if (master.control_type === "Certificate Process") {
			if (!cycle && card.current_state === "Available" && state.operator.permissions.consume) {
				add_action($actions, __("Consume / Trigger"), "btn-primary", () => consume_card(false));
			}
			render_certificate_process(certificate_process, $actions, cycle);
			render_live_current_action();
			return;
		}
		if (service_identity_card) {
			$actions.append(`<a class="btn btn-primary mr-2" href="/app/kanban-tasks">${__("Open Service Tasks")}</a>`);
			if (card.card_type === "Task Card" && state.operator.permissions.task_start) {
				add_action($actions, __("Request Task"), "btn-warning", async () => {
					await frappe.call({ method: "cfg_kanban.api.task.request_task", args: {
						schedule_name: card.task_schedule, request_source: `Task Card ${card.card_number}`,
						event_token: frappe.utils.get_random(16), operator_session_token: state.session_token,
					}, freeze: true });
					await load_card(card.qr_code);
				});
			}
			render_service_tasks(service_tasks || []);
			render_live_current_action();
			return;
		}
		if (!cycle && card.current_state === "Available") {
			if (state.operator.permissions.consume) {
				$("<button class='btn btn-primary mr-2'>" + __("Consume / Trigger") + "</button>")
					.appendTo($actions).on("click", consume_card);
			}
			if (["Process Kanban", "Station Kanban"].includes(card.card_type)) {
				$("<button class='btn btn-default mr-2'>" + __("Set Workstation Crew") + "</button>")
					.appendTo($actions).on("click", () => propose_runtime_selection(card, false, true));
			}
		}
		if (cycle) {
			if (cycle.runtime_allocation) {
				$root.append(`<div class="alert ${cycle.short_cycle ? "alert-warning" : "alert-info"}">
					<strong>${__("Runtime allocation")}: ${e(cycle.effective_cycle_qty || cycle.planned_qty)} / ${e(cycle.nominal_card_qty || card.kanban_qty)} ${e(card.stock_uom || "")}</strong><br>
					${__("Selected Job Card")}: ${document_link("job-card", cycle.selected_job_card)}
					${selected_job_card ? status_line(selected_job_card.status, selected_job_card.docstatus) : ""}
					${selected_job_card ? `<small>${__("ERP completed")}: ${e(selected_job_card.total_completed_qty || 0)} / ${e(selected_job_card.for_quantity || 0)}</small>` : ""}
					${cycle.short_cycle_reason ? `<br>${__("Short-cycle reason")}: ${e(cycle.short_cycle_reason)}` : ""}</div>`);
			}
			$("<button class='btn btn-default mr-2'>" + __("View Timeline") + "</button>")
				.appendTo($actions).on("click", () => show_timeline(cycle.name));
			if (state.operator.permissions.report_progress) {
				$("<button class='btn btn-default mr-2'>" + __("Set / Change Hopper") + "</button>")
					.appendTo($actions).on("click", () => open_pphu_event_dialog("PPHU Hopper Boundary"));
				$("<button class='btn btn-default mr-2'>" + __("Material Batch Change") + "</button>")
					.appendTo($actions).on("click", () => open_pphu_event_dialog("PPHU Material Batch Boundary"));
			}
		}
		render_pphu_events(pphu_events || []);
		render_production_material_flow(production_material_flow);
		render_production_stock_entries(production_stock_entries || [], effective_work_order,
			production_material_flow);
		render_process_tasks(process_tasks || []);
		render_job_role_coverage(state.context?.job_role_compliance);
		render_summaries(operation_summaries || []);
		if (!prioritize_operations) render_executions(executions || []);
		render_live_current_action();
	}

	function render_service_tasks(tasks) {
		const e = frappe.utils.escape_html;
		const $section = $(`<div><h4>${__("Open Service Tasks for this Card")}</h4></div>`).appendTo($root);
		if (!tasks.length) return $section.append(`<div class="text-muted p-3">${__("No open tasks match this identity.")}</div>`);
		tasks.forEach((task) => $section.append(`<div class="frappe-card p-3 mb-2"><strong>${e(task.task_name)}</strong>
			<span class="indicator-pill ${indicator(task.status)} ml-2">${e(task.status)}</span><br>
			<small>${__("Priority")}: ${e(task.priority)} · ${__("Due")}: ${e(task.due_on || "-")}</small></div>`));
	}

	async function open_output_declaration(initialCommand) {
		if (state.active_output_declaration || state.opening_output_declaration) return state.active_output_declaration?.focus();
		if (!state.operator || !state.session_token) return scanner_command_message(__("Identify the operator first."));
		state.opening_output_declaration=true;
		try {
			await frappe.require("/assets/cfg_kanban/js/output_declarations.js");
			const stationScan=state.context?.workstation_queue_card ? (state.context.card.qr_code || state.context.card.card_number) : null;
			state.active_output_declaration=await window.cfg_output_declarations.open({frappe,stationScan,
				token:()=>state.session_token,owner:()=>state.operator?.employee,nonce:()=>frappe.utils.get_random(24),
				errorMessage:(error,fallback)=>{try{return JSON.parse(error._server_messages || error.responseJSON?._server_messages || "[]").map(message=>JSON.parse(message).message).join(" · ") || error.message || fallback;}catch(_){return error.message || fallback;}},
				onClose:()=>{state.active_output_declaration=null;restore_scanner_focus();},
				success:async()=>{frappe.show_alert({message:__("Output declaration recorded. Stock remains pending ERP submission."),indicator:"green"});if(state.context?.card)await load_card(state.context.card.qr_code || state.context.card.card_number);}
			});
            if (typeof initialCommand === "string" && state.active_output_declaration) await state.active_output_declaration.scan(initialCommand);
		} catch(error){scanner_command_message(error.message || __("Output declaration could not open."));}
		finally{state.opening_output_declaration=false;}
	}

	function render_workstation_queue(card, queue) {
		const e = frappe.utils.escape_html;
		const active = queue.active || [];
		const paused = queue.paused || [];
		const waiting = queue.queue || [];
		$root.append(`<div class="cfg-work-section-heading"><div><h3>${__("Workstation Queue")}</h3>
			<button class="btn btn-primary pack-finished-output">${__("Bundle / Tag Finished Output")}</button>
			<small>${__("Permanent station view. Scan another production card at any time.")}</small></div>
			<span class="indicator-pill blue">${e(queue.total || 0)} ${__("Open")}</span></div>
			<div class="frappe-card p-4 mb-4 cfg-active-production-card" data-live-focus="active-card">
				<div class="d-flex justify-content-between align-items-start flex-wrap"><div>
					<div class="d-flex align-items-center flex-wrap"><h3 class="mr-3 mb-1">${e(queue.workstation || card.current_station)}</h3>
					<span class="indicator-pill blue mb-1">${__("Workstation Queue Card")}</span></div>
					<strong>${e(queue.company || card.queue_company || "-")}</strong><br>
					<small class="text-muted">${e(card.card_number)} · ${__("View the station queue and bundle reported finished output. Production progress remains controlled by its own card and Cycle.")}</small>
				</div><button class="btn btn-default refresh-station-queue">${__("Refresh Queue")}</button></div>
			</div>`);
		$root.find(".pack-finished-output").on("click",open_output_declaration);
		$root.find(".refresh-station-queue").on("click", () => load_card(card.qr_code));
		render_workstation_queue_group(__("Active Work"), active, "blue", true);
		render_workstation_queue_group(__("Paused Work"), paused, "orange", true);
		render_workstation_queue_group(__("Ready and Upcoming Queue"), waiting, "green", false);
	}

	function render_workstation_queue_group(title, rows, colour, active) {
		const e = frappe.utils.escape_html;
		const $section = $(`<div class="cfg-station-queue-group mb-4"><div class="cfg-work-section-heading">
			<div><h4>${e(title)}</h4></div><span class="indicator-pill ${colour}">${rows.length}</span></div></div>`).appendTo($root);
		if (!rows.length) {
			$section.append(`<div class="frappe-card p-3 text-muted">${active ? __("No work in this state.") : __("The station queue is empty.")}</div>`);
			return;
		}
		rows.forEach((row, index) => {
			const can_open = Boolean(row.card_qr_code || row.card_number);
			const position = active ? "" : `<strong class="cfg-queue-position">#${index + 1}</strong>`;
			const $row = $(`<div class="frappe-card p-3 mb-2 cfg-station-queue-row">
				<div class="row align-items-center"><div class="col-md-1">${position}</div>
				<div class="col-md-3"><strong>${e(row.item_code || "-")}</strong><br><small>${e(row.operation || "-")}</small></div>
				<div class="col-md-2"><span class="indicator-pill ${indicator(row.dispatch_status)}">${e(row.dispatch_status)}</span><br><small>${e(row.readiness || "")}</small></div>
				<div class="col-md-2"><small>${__("Good / Target")}</small><div>${e(row.good_qty || 0)} / ${e(row.target_qty || 0)}</div><small>${__("Reject")}: ${e(row.reject_qty || 0)}</small></div>
				<div class="col-md-2"><small>${__("Work Order")}</small><div>${document_link("work-order", row.work_order)}</div><small>${__("Job Card")}: ${document_link("job-card", row.job_card)}</small></div>
				<div class="col-md-2 text-right">
					${row.process_execution ? `<button class="btn btn-default btn-sm mb-1 open-queued-crew">${__("Crew Controls")}</button><br>` : ""}
					${can_open ? `<button class="btn btn-primary btn-sm open-queued-work" data-token="${e(row.card_qr_code || row.card_number)}">${__("Open")}</button>` : `<small class="text-muted">${__("No card")}</small>`}
				</div>
				</div><div class="mt-2"><small>${__("Priority")}: ${e(row.priority || "Normal")} · ${__("Cycle")}: ${e(row.kanban_cycle || "-")} · ${__("Queue source")}: ${e(row.sequence_source || "-")}</small></div>
			</div>`).appendTo($section);
			$row.find(".open-queued-work").on("click", function () { load_card($(this).data("token")); });
			$row.find(".open-queued-crew").on("click", () => open_crew_control({ name: row.process_execution }));
		});
	}

	function render_production_material_flow(flow) {
		if (!flow) return;
		const e = frappe.utils.escape_html;
		const shortage_count = (flow.materials || []).filter((row) => row.shortage_qty > 0.000001).length;
		const restricted_attention = Boolean(flow.restricted_material_attention);
		const $section = $(`<div class="cfg-production-material-section" data-live-focus="production-material"><div class="d-flex justify-content-between align-items-center flex-wrap">
			<h4>${__("Production Material Control")}</h4>
			<span class="indicator-pill ${shortage_count || restricted_attention ? "red" : "green"}">${shortage_count ? __("{0} Visible Shortage(s)", [shortage_count]) : restricted_attention ? __("Restricted Material Attention") : __("Stock Checked")}</span>
		</div><div class="frappe-card p-3 mb-3">
			<div class="row"><div class="col-md-4"><small>${__("Material mode")}</small><br><strong>${e(flow.mode)}</strong></div>
			<div class="col-md-3"><small>${__("WIP Warehouse")}</small><br>${e(flow.wip_warehouse || __("Skipped"))}</div>
			<div class="col-md-3"><small>${__("Output Warehouse")}</small><br>${e(flow.output_warehouse || "-")}</div>
			<div class="col-md-2 text-right cfg-production-material-actions"></div></div>
			<div class="table-responsive mt-3">${production_material_table(flow.materials || [])}</div>
		</div></div>`).appendTo($root);
		if (flow.operation_card_scope) {
			$section.prepend(`<div class="alert alert-info"><strong>${__("Operation material control")}</strong><br>
				${__("This operation Card controls material movement or consumption only for Job Card {0}. The main production Cycle remains the ERP material owner.", [document_link("job-card", flow.selected_job_card)])}</div>`);
		}
		if (flow.restricted_materials_present) {
			$section.append(`<div class="alert ${restricted_attention ? "alert-warning" : "alert-info"}">${restricted_attention
				? __("A restricted production component needs attention. Contact an authorized material controller; its identity is intentionally hidden.")
				: __("Restricted BOM component(s) are included automatically by ERPNext and are intentionally hidden from this operator view.")}</div>`);
		}
        if (flow.reject_completion_block_reason) $section.append(`<div class="alert alert-warning">${e(flow.reject_completion_block_reason)}</div>`);
		render_wip_bin_reconciliations($section, flow);
		const $actions = $section.find(".cfg-production-material-actions");
        if (state.operator?.permissions?.override && flow.short_close_enabled) {
            add_action($actions, __("Supervisor Short Close"), "btn-warning", () => open_production_short_close());
        if (state.operator.permissions.override && flow.mode === "Skip WIP Transfer")
            add_action($actions, __("Review Material Source Recovery"), "btn-warning", () => open_material_source_recovery());
        }
		if (flow.work_order_docstatus !== 1) {
			$section.append(`<div class="alert alert-warning">${__("Submit the effective ERPNext Work Order before preparing material transfers or Manufacture receipt.")}</div>`);
			return;
		}
		if (state.operator.permissions.material_transfer &&
			flow.mode === "Transfer to WIP by Work Order" &&
			flow.has_pending_materials) {
			add_action($actions, __("Prepare WIP Transfer"), "btn-primary", () =>
				production_material_dialog(flow, null, flow.materials));
		}
		if (state.operator.permissions.material_transfer && flow.mode === "Transfer to WIP by Job Card") {
			(flow.jobs || []).forEach((job) => {
				if (!job.has_pending_materials && !job.wip_bin_ready_count && !job.has_loose_wip &&
					!job.wip_bin_pending_erp_count && !job.wip_bin_consumption_draft) return;
				const $job = $(`<div class="frappe-card p-3 mb-2" data-live-focus="material-job:${e(job.name)}"><div class="row align-items-center">
					<div class="col-md-4"><strong>${e(job.operation)}</strong><br><small>${document_link("job-card", job.name)} · ${e(job.workstation || "-")}</small></div>
					<div class="col-md-5">${production_material_table(job.materials || [])}</div>
					<div class="col-md-3 text-right cfg-job-material-action"></div></div></div>`).appendTo($section);
				const $job_actions = $job.find(".cfg-job-material-action");
				if (job.has_pending_materials) {
					add_action($job_actions, __("Prepare Operation Materials"),
						job.has_shortage ? "btn-warning" : "btn-primary", () =>
						production_material_dialog(flow, job, job.materials));
				}
				if (job.wip_bin_ready_count && !job.wip_bin_consumption_draft) {
					add_action($job_actions, __("Record WIP Bin Use"), "btn-success", () =>
						record_wip_bin_consumption_dialog(flow, job));
					$job.append(`<div class="mt-2 alert alert-success py-2"><small>${__("{0} Ready bin(s), {1} total quantity await Job Card consumption", [job.wip_bin_ready_count, job.wip_bin_ready_qty])}</small></div>`);
				}
				if (job.has_loose_wip && (job.loose_wip_active_bins || []).length &&
					!job.wip_bin_consumption_draft) {
					const defer_use_to_job_end = flow.operation_card_scope &&
						job.loose_wip_job_end_use && !job.loose_wip_cycle_use_required;
					if (!defer_use_to_job_end) {
						add_action($job_actions, __("Record Loose WIP Use"), "btn-success", () =>
							record_loose_wip_usage_dialog(flow, job));
					} else {
						$job.append(`<div class="mt-2 alert alert-info py-2"><small><strong>${__("Loose WIP use is recorded at Job Card End")}</strong><br>${__("This high-frequency operation Cycle closes from its ERP-linked progress. The bin stays assigned to this Job Card until consolidated actual use and ERP consumption are posted.")}</small></div>`);
					}
					const usage_rows = (job.loose_wip_usage_rows || []).filter((row) => row.status === "Recorded");
					const usage_html = usage_rows.map((usage) =>
						`<div class="d-flex justify-content-between align-items-center mt-1"><span>${e(usage.visible_bin_code || usage.reusable_bin)} · ${e(usage.item_code)}${usage.batch_no ? ` · ${e(usage.batch_no)}` : ""} · ${e(usage.qty)} ${e(usage.stock_uom)}</span>
						<button type="button" class="btn btn-xs btn-danger cancel-loose-wip-use" data-usage="${e(usage.name)}">${__("Undo")}</button></div>`).join("");
					$job.append(`<div class="mt-2 alert alert-info py-2"><small><strong>${__("Loose WIP accumulation")}</strong><br>
						${__("Loaded: {0}. Recorded use awaiting this Job Card's ERP consumption: {1}.", [job.loose_wip_loaded_qty || 0, job.loose_wip_recorded_qty || 0])}</small>${usage_html}</div>`);
					$job.find(".cancel-loose-wip-use").on("click", function () {
						frappe.prompt([{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 }], async (values) => {
							await frappe.call({ method: "cfg_kanban.services.production_material_flow.cancel_recorded_loose_wip_usage", args: {
								usage_name: $(this).data("usage"), reason: values.reason,
								operator_session_token: state.session_token,
							}, freeze: true, freeze_message: __("Reversing unposted Loose WIP use...") });
							await load_card(state.context.card.qr_code || state.context.card.card_number);
						}, __("Reverse Loose WIP Use"), __("Reverse"));
					});
				}
				if (job.loose_wip_recorded_count && job.erp_consumption_submission_ready &&
					!job.wip_bin_consumption_draft) {
					add_action($job_actions, __("Prepare Loose WIP ERP Consumption"), "btn-primary", () =>
						prepare_consolidated_loose_wip_consumption_dialog(flow, job));
				}
				if (job.wip_bin_pending_erp_count && !job.wip_bin_consumption_draft) {
					if (job.erp_consumption_submission_ready) {
						add_action($job_actions, __("Prepare ERP Consumption"), "btn-primary", () =>
							prepare_wip_bin_consumption_dialog(flow, job));
					}
					const pending_rows = (job.wip_bin_pending_erp_loads || []).map((load) =>
						`<div class="d-flex justify-content-between align-items-center mt-1"><span>${e(load.reusable_bin)} · ${e(load.item_code)} · ${e(load.consumed_qty)} ${e(load.stock_uom)}</span>
						<button type="button" class="btn btn-xs btn-danger cancel-pending-wip-use" data-load="${e(load.name)}">${__("Undo Use")}</button></div>`).join("");
					$job.append(`<div class="mt-2 alert alert-warning py-2"><small><strong>${__("Physical use recorded · ERP posting pending")}</strong><br>
						${job.erp_consumption_submission_ready ? __("The owning Job Card is complete. Prepare this operation's native ERP consumption entry.") : e(job.erp_consumption_submission_reason || __("Complete this operation's Job Card first."))}</small>${pending_rows}</div>`);
					$job.find(".cancel-pending-wip-use").on("click", async function () {
						await frappe.call({ method: "cfg_kanban.services.production_material_flow.cancel_recorded_wip_bin_consumption", args: {
							load_name: $(this).data("load"), operator_session_token: state.session_token,
						}, freeze: true, freeze_message: __("Restoring WIP Bin to Ready...") });
						await load_card(state.context.card.qr_code || state.context.card.card_number);
					});
				}
				if (job.wip_bin_consumption_draft) {
					const message = job.erp_consumption_submission_ready
						? __("WIP-bin consumption Draft {0} is fully scanned and ready for ERP submission.", [document_link("stock-entry", job.wip_bin_consumption_draft)])
						: __("WIP-bin consumption Draft {0} belongs only to this operation. Complete its Job Card before ERP submission: {1}", [document_link("stock-entry", job.wip_bin_consumption_draft), e(job.erp_consumption_submission_reason || __("Owning operation is incomplete"))]);
					$job.append(`<div class="mt-2 alert alert-warning py-2"><small>${message}</small></div>`);
				}
				if (job.restricted_materials_present) {
					$job.append(`<div class="mt-2 text-muted"><small>${__("Restricted operation material is included server-side and is not displayed.")}</small></div>`);
				}
			});
		}
		if (state.operator.permissions.material_transfer && flow.mode === "Skip WIP Transfer") {
			if (flow.transfer_material_against === "Job Card") {
				(flow.jobs || []).forEach((job) => {
					if (!job.material_run_job_end_pending_count) return;
					const $job = $(`<div class="frappe-card p-3 mb-2" data-live-focus="material-job:${e(job.name)}"><div class="row align-items-center">
						<div class="col-md-4"><strong>${e(job.operation)}</strong><br><small>${document_link("job-card", job.name)} · ${e(job.workstation || "-")}</small></div>
						<div class="col-md-5"><small>${__("Material Run use awaiting ERP settlement")}: <strong>${e(job.material_run_job_end_pending_qty)}</strong></small></div>
						<div class="col-md-3 text-right cfg-job-material-action"></div></div></div>`).appendTo($section);
					if (job.material_run_job_end_settlement_ready) {
						add_action($job.find(".cfg-job-material-action"), __("Settle Material Runs"),
							job.has_shortage ? "btn-warning" : "btn-primary", () =>
								production_consumption_dialog(flow, job, job.material_run_job_end_lines || []));
					} else {
						$job.find(".cfg-job-material-action").html(`<small class="text-muted">${__("Complete the ERP Job Card first")}</small>`);
					}
					if (job.restricted_materials_present) {
						$job.append(`<div class="mt-2 text-muted"><small>${__("Restricted operation material is included server-side and is not displayed.")}</small></div>`);
					}
				});
			}
			$section.append(`<div class="alert alert-info">${__("Skip-WIP normally consumes remaining inputs in the final ERPNext Manufacture entry. A separate Material Consumption entry is created only for Material Runs configured for At Job Card End settlement; their earlier source-tag scans are reused automatically.")}</div>`);
		}
		const pending_material_run_jobs = (flow.jobs || []).filter((job) =>
			job.material_run_job_end_pending_count);
		const ready_material_run_jobs = pending_material_run_jobs.filter((job) =>
			job.material_run_job_end_settlement_ready);
		if (ready_material_run_jobs.length && state.operator.permissions.material_transfer) {
			add_action($actions, __("Settle Material Runs"), "btn-warning", () =>
				open_scanner_material_preparation());
		}
		if (state.operator.permissions.production_receipt &&
			flow.all_job_cards_completed && flow.remaining_output_qty > 0.000001 &&
			flow.wip_bin_receipt_ready !== false && !flow.material_run_job_end_pending_count &&
			!(flow.open_pre_receipt_drafts || []).length) {
			add_action($actions, __("Prepare Manufacture Receipt"), "btn-success", () =>
				manufacture_receipt_dialog(flow));
		} else if (flow.material_run_job_end_pending_count &&
			!state.operator.permissions.material_transfer) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("Material Run settlement requires an authorized operator")}</strong><br>
				${__("The active operator profile does not have Start permission. Scan an authorized operator, then use Settle Material Runs or CFG:CMD:PREPARE_MATERIALS.")}</div>`);
		} else if (flow.material_run_job_end_pending_count && !ready_material_run_jobs.length) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("Material Run settlement is waiting for submitted ERP Job Cards")}</strong><br>
				${pending_material_run_jobs.map((job) => `${e(job.name)} · ${e(job.operation || "-")} · ${e(job.status || "-")}`).join("<br>")}</div>`);
		} else if (flow.material_run_job_end_pending_count) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("Manufacture receipt is waiting for Material Run settlement")}</strong><br>
				${__("Use the Settle Material Runs button or scan CFG:CMD:PREPARE_MATERIALS.")}</div>`);
		} else if ((flow.open_pre_receipt_drafts || []).length) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("Manufacture receipt is waiting for the earlier ERP Draft")}</strong><br>
				${(flow.open_pre_receipt_drafts || []).map((name) => document_link("stock-entry", name)).join(", ")}</div>`);
		} else if (flow.all_job_cards_completed && !flow.erp_consumption_submission_ready) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("ERP Work Order operation update required")}</strong><br>
				${e(flow.erp_consumption_submission_reason || "")}</div>`);
		} else if (flow.wip_bin_receipt_ready === false) {
			$section.append(`<div class="alert alert-warning" data-live-focus="production-material">
				<strong>${__("Manufacture receipt is waiting for WIP-bin consumption")}</strong><br>
				${e(flow.wip_bin_receipt_block_reason || "")}</div>`);
		} else if (flow.incomplete_job_cards && flow.incomplete_job_cards.length) {
			$section.append(`<div class="alert alert-info">${__("Manufacture receipt becomes available after these Job Cards are completed")}: ${flow.incomplete_job_cards.map((name) => document_link("job-card", name)).join(", ")}</div>`);
		}
		if (state.operator.permissions.material_transfer && flow.all_job_cards_completed &&
			flow.loose_wip_recorded_count && !flow.loose_wip_consumption_draft) {
			add_action($actions, __("Prepare Consolidated Loose WIP Consumption"), "btn-primary", () =>
				prepare_consolidated_loose_wip_consumption_dialog(flow));
		}
		if (flow.loose_wip_consumption_draft) {
			$section.append(`<div class="alert alert-warning"><strong>${__("Consolidated Loose WIP consumption Draft")}</strong><br>
				${document_link("stock-entry", flow.loose_wip_consumption_draft)} · ${__("Review and submit this ERP entry, then submit any generated unused-material returns before Manufacture receipt.")}</div>`);
		}
	}

	function render_wip_bin_reconciliations($section, flow) {
		const rows = flow.wip_bin_reconciliations || [];
		if (!rows.length) return;
		const e = frappe.utils.escape_html;
		const $block = $(`<div class="alert alert-danger mb-3" data-live-focus="wip-bin-reconciliation">
			<div class="d-flex justify-content-between align-items-start flex-wrap"><div>
				<strong>${__("WIP Bin supervisor reconciliation required")}</strong><br>
				<small>${__("A submitted WIP transfer or consumption was cancelled. The affected bin is blocked until its exact physical material state agrees with ERPNext.")}</small>
			</div><span class="indicator-pill red">${rows.length} ${__("Open")}</span></div>
		</div>`).appendTo($section);
		rows.forEach((row) => {
			const $row = $(`<div class="frappe-card p-3 mt-2">
				<div class="row align-items-center"><div class="col-md-4">
					<strong>${e(row.reusable_bin)}</strong><br><small>${e(row.reversal_context)} · ${e(row.item_code)}${row.batch_no ? ` · ${__("Batch")} ${e(row.batch_no)}` : ""}</small>
				</div><div class="col-md-3">${e(row.qty)} ${e(row.stock_uom)}<br><small>${document_link("job-card", row.job_card)}</small></div>
				<div class="col-md-3"><small>${__("Cancelled Stock Entry")}</small><br>${document_link("stock-entry", row.cancelled_stock_entry)}</div>
				<div class="col-md-2 text-right cfg-wip-reconciliation-action"></div></div>
			</div>`).appendTo($block);
			if (flow.can_reconcile_wip_bins) {
				add_action($row.find(".cfg-wip-reconciliation-action"), __("Reconcile"), "btn-danger", () =>
					wip_bin_reconciliation_dialog(row));
			} else {
				$row.find(".cfg-wip-reconciliation-action").html(
					`<small class="text-danger">${__("Scan a Supervisor QR with Override permission")}</small>`
				);
			}
		});
	}

	function wip_bin_reconciliation_dialog(row) {
		const e = frappe.utils.escape_html;
		const transfer_cancellation = row.reversal_context === "Transfer Cancellation";
		const decision_options = transfer_cancellation
			? "\nMaterial Returned to Source\nMaterial Remains in WIP after ERP Correction"
			: "\nMaterial Restored to Bin\nBin Empty after ERP Correction";
		let dialog;
		dialog = new frappe.ui.Dialog({
			title: __("Reconcile WIP Bin: {0}", [row.reusable_bin]),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML", options:
					`<div class="alert alert-danger"><strong>${e(row.item_code)} · ${e(row.qty)} ${e(row.stock_uom)}</strong><br>
					${e(row.reversal_context)}: ${document_link("stock-entry", row.cancelled_stock_entry)}<br>
					${transfer_cancellation
						? __("ERPNext returned this quantity to the source Warehouse. Inspect the WIP bin and original source before choosing an outcome.")
						: __("ERPNext returned this quantity to WIP. Inspect the physical bin before choosing an outcome.")}</div>` },
				{ fieldname: "decision", label: __("Verified Physical Outcome"), fieldtype: "Select",
					options: decision_options, reqd: 1,
					description: transfer_cancellation
						? __("Returned releases the source safety hold. Remains in WIP requires an exact new submitted transfer before a Ready load is recovered.")
						: __("Restored creates a new Ready load. Empty requires an exact submitted ERPNext correction that removed this quantity from WIP.") },
				{ fieldname: "reusable_bin_scan", label: __("Scan Affected WIP Bin"),
					fieldtype: "Data", reqd: 1, description: __("Scan the permanent physical identity printed on this exact bin.") },
				{ fieldname: "source_handling_unit_scan", label: __("Scan Original Source Stock Tag"),
					fieldtype: "Data",
					depends_on: "eval:doc.decision=='Material Returned to Source'",
					mandatory_depends_on: transfer_cancellation && row.source_handling_unit
						? "eval:doc.decision=='Material Returned to Source'" : "",
					description: row.source_handling_unit
						? __("After physically returning the material, scan the original source tag {0}.", [row.source_handling_unit])
						: __("This transfer used ERP-only source stock; no source tag scan is required.") },
				{ fieldname: "correction_stock_entry", label: __("Submitted ERPNext Correction"),
					fieldtype: "Link", options: "Stock Entry",
					depends_on: "eval:doc.decision=='Bin Empty after ERP Correction' || doc.decision=='Material Remains in WIP after ERP Correction'",
					mandatory_depends_on: "eval:doc.decision=='Bin Empty after ERP Correction' || doc.decision=='Material Remains in WIP after ERP Correction'",
					description: transfer_cancellation
						? __("Must move one exact row from the original source Warehouse to WIP after this hold was raised.")
						: __("Must remove the exact Item, Batch, UOM and quantity from the WIP Warehouse after this hold was raised.") },
				{ fieldname: "reason", label: __("Supervisor Verification / Reason"),
					fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "reconciliation_scan", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Select 1 or Select 2, the affected bin, any required source tag, then Confirm / Submit.") },
			],
			primary_action_label: __("Resolve Controlled Hold"),
			primary_action: async (values) => {
				if (["Bin Empty after ERP Correction", "Material Remains in WIP after ERP Correction"].includes(values.decision) && !values.correction_stock_entry) {
					frappe.throw(__("Select the exact submitted ERPNext correction required by this outcome."));
				}
				if (values.decision === "Material Returned to Source" && row.source_handling_unit && !values.source_handling_unit_scan) {
					frappe.throw(__("Scan the original source Stock Tag after physically returning the material."));
				}
				await frappe.call({
					method: "cfg_kanban.services.wip_bin_loads.resolve_wip_bin_reconciliation",
					args: {
						reconciliation_name: row.name, decision: values.decision,
						reusable_bin_scan: values.reusable_bin_scan, reason: values.reason,
						source_handling_unit_scan: values.source_handling_unit_scan,
						correction_stock_entry: values.correction_stock_entry,
						operator_session_token: state.session_token,
						kanban_card: state.context.card.name,
						event_token: frappe.utils.get_random(24),
					},
					freeze: true, freeze_message: __("Reconciling physical WIP Bin and ERPNext evidence..."),
				});
				dialog.hide();
				frappe.show_alert({ message: __("WIP Bin reconciliation resolved and audited."), indicator: "green" });
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			},
		});
		const scanner = dialog.get_field("reconciliation_scan").$input;
		scanner.attr({ autocomplete: "off", inputmode: "none" });
		scanner.on("keydown.cfg_wip_reconcile", async (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			const value = String(scanner.val() || "").trim();
			await dialog.set_value("reconciliation_scan", "");
			const command = value.toUpperCase();
			if (command === "CFG:SELECT:1") await dialog.set_value("decision", transfer_cancellation ? "Material Returned to Source" : "Material Restored to Bin");
			else if (command === "CFG:SELECT:2") await dialog.set_value("decision", transfer_cancellation ? "Material Remains in WIP after ERP Correction" : "Bin Empty after ERP Correction");
			else if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(command)) return dialog.hide();
			else if (["CFG:CMD:CONFIRM", "CFG:CMD:SUBMIT_MATERIALS"].includes(command)) return dialog.get_primary_btn().trigger("click");
			else if (value && !dialog.get_value("reusable_bin_scan")) await dialog.set_value("reusable_bin_scan", value);
			else if (value && dialog.get_value("decision") === "Material Returned to Source" && row.source_handling_unit) await dialog.set_value("source_handling_unit_scan", value);
			else if (value && ["Bin Empty after ERP Correction", "Material Remains in WIP after ERP Correction"].includes(dialog.get_value("decision"))) await dialog.set_value("correction_stock_entry", value);
			else if (value) await dialog.set_value("reusable_bin_scan", value);
			window.setTimeout(() => scanner.trigger("focus"), 80);
		});
		dialog.show();
		window.setTimeout(() => scanner.trigger("focus"), 120);
	}

	function production_material_table(rows) {
		const e = frappe.utils.escape_html;
		if (!rows.length) return `<small class="text-muted">${__("No operation-specific materials")}</small>`;
		return `<table class="table table-bordered table-sm mb-0"><thead><tr><th>${__("Item")}</th><th>${__("Operation")}</th>
			<th>${__("Source")}</th><th>${__("Required / Pending")}</th><th>${__("Available")}</th></tr></thead><tbody>${rows.map((row) =>
			`<tr class="${row.shortage_qty > 0.000001 ? "text-danger" : ""}"><td>${e(row.item_code)}</td><td>${e(row.operation || "-")}</td>
			<td>${e(row.source_warehouse || "-")}</td><td>${e(row.required_qty)} / ${e(row.pending_qty)} ${e(row.stock_uom || "")}</td>
			<td>${e(row.available_qty)}${row.wip_available_qty !== undefined ? `<br><small>${__("WIP")}: ${e(row.wip_available_qty)}</small>` : ""}${row.shortage_qty > 0.000001 ? `<br><strong>${__("Short")}: ${e(row.shortage_qty)}</strong>` : ""}</td></tr>`).join("")}</tbody></table>`;
	}

	function prepare_wip_bin_consumption_dialog(flow, job, scanner_mode = false) {
		let dialog;
		dialog = new frappe.ui.Dialog({
			title: __("Consume Ready WIP Bins: {0}", [job.operation || job.name]),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML", options:
					`<div class="alert alert-info"><strong>${frappe.utils.escape_html(job.name)}</strong><br>${__("{0} recorded WIP-bin use(s), {1} total consumed quantity. This posting belongs only to the completed {2} operation; downstream operations are not checked.", [job.wip_bin_pending_erp_count, job.wip_bin_pending_erp_qty, job.operation || job.name])}</div>` },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"),
					fieldtype: "Small Text", reqd: 1,
					default: __("Operator confirmed the Ready WIP bins for this Job Card") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Confirm / Submit or Cancel. After creation, scan the physical Ready bins in Material Trace.") },
			],
			primary_action_label: __("Create ERP Consumption Draft"),
			primary_action: async (values) => {
				const response = await frappe.call({
					method: "cfg_kanban.services.production_material_flow.prepare_wip_bin_consumption",
					args: {
						cycle_name: flow.cycle, job_card: job.name,
						confirmation: values.confirmation,
						requesting_cycle: flow.requesting_cycle || null,
						event_token: frappe.utils.get_random(24),
						operator_session_token: state.session_token,
					},
					freeze: true, freeze_message: __("Preparing WIP-bin consumption Draft..."),
				});
				dialog.hide();
				await operator_material_trace_dialog(response.message.stock_entry);
			},
		});
		dialog.show();
		bind_confirmation_scanner(dialog, true);
		return dialog;
	}

	function record_wip_bin_consumption_dialog(flow, job) {
		let dialog;
		const update_summary = (remaining) => dialog.get_field("summary").$wrapper.html(
			`<div class="alert alert-info"><strong>${frappe.utils.escape_html(job.name)}</strong><br>
			${__("Scan each Ready WIP Bin now. This records physical operation use without creating an ERP Stock Entry. Remaining Ready bins: {0}.", [remaining])}</div>`);
		const record_scan = async (raw_value) => {
			const scan_value = String(raw_value || "").trim();
			if (!scan_value) return;
			const response = await frappe.call({
				method: "cfg_kanban.services.production_material_flow.record_wip_bin_consumption",
				args: {
					cycle_name: flow.cycle, job_card: job.name,
					reusable_bin_scan: scan_value,
					actual_qty: dialog.get_value("actual_qty") || 0,
					consumption_reason: dialog.get_value("consumption_reason"),
					confirmation: dialog.get_value("confirmation"),
					requesting_cycle: flow.requesting_cycle || null,
					event_token: frappe.utils.get_random(24),
					operator_session_token: state.session_token,
				},
				freeze: true, freeze_message: __("Recording physical WIP Bin use..."),
			});
			const result = response.message || {};
			frappe.show_alert({ message: __("{0}: consumed {1}; unused return {2} {3}. ERP posting is deferred.",
				[result.reusable_bin, result.consumed_qty, result.return_qty, result.stock_uom]), indicator: "green" });
			await dialog.set_value("actual_qty", 0);
			await dialog.set_value("consumption_reason", "");
			update_summary(result.ready_remaining || 0);
			if (!result.ready_remaining) {
				dialog.hide();
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			}
		};
		dialog = new frappe.ui.Dialog({
			title: __("Record WIP Bin Use: {0}", [job.operation || job.name]),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML" },
				{ fieldname: "actual_qty", label: __("Actual Quantity Consumed (0 = full bin)"), fieldtype: "Float", default: 0,
					description: __("Optional: scan a Material Quantity command before the bin.") },
				{ fieldname: "consumption_reason", label: __("Adjustment Reason"), fieldtype: "Small Text",
					description: __("Required when actual use is lower than the prepared quantity.") },
				{ fieldname: "camera_scan", label: __("Camera Scan Ready WIP Bin"), fieldtype: "Button",
					click: () => open_camera_scanner(record_scan) },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator physically verified the WIP Bin and actual use") },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data",
					description: __("Scan the Ready WIP Bin directly. Cancel closes this window without reversing already recorded bins.") },
			],
			primary_action_label: __("Close"),
			primary_action: () => dialog.hide(),
		});
		dialog.cfg_raw_scanner_handler = record_scan;
		dialog.cfg_quantity_handler = async (qty, additive = false) => {
			const next_qty = additive ? Number(dialog.get_value("actual_qty") || 0) + qty : qty;
			await dialog.set_value("actual_qty", next_qty);
			frappe.show_alert({ message: next_qty
				? __("Actual consumption armed: {0}. Scan the Ready WIP Bin.", [next_qty])
				: __("Full-bin consumption armed. Scan the Ready WIP Bin."), indicator: "blue" });
		};
		dialog.show();
		update_summary(job.wip_bin_ready_count || 0);
		bind_confirmation_scanner(dialog, true);
		return dialog;
	}

	function record_loose_wip_usage_dialog(flow, job) {
		let dialog;
		let balance = null;
		const option_for = (row, index) => `${index + 1}. ${row.item_code}${row.batch_no ? ` · ${row.batch_no}` : ""} · ${row.available_qty} ${row.stock_uom}`;
		const refresh_summary = () => {
			const e = frappe.utils.escape_html;
			const items = (balance?.items || []).map((row, index) =>
				`<div><strong>${index + 1}. ${e(row.item_code)}</strong>${row.batch_no ? ` · ${e(row.batch_no)}` : ""} · ${e(row.available_qty)} ${e(row.stock_uom)} ${__("available")}</div>`).join("");
			dialog.get_field("summary").$wrapper.html(balance
				? `<div class="alert alert-info"><strong>${e(balance.handling_unit_id)}</strong> · ${e(job.name)}<br>${items || __("No available material remains in this bin.")}</div>`
				: `<div class="alert alert-info">${__("Scan the permanent Loose WIP Bin first. If it contains multiple Items or Batches, scan Select 1, Select 2, and so on. Then scan a Material Quantity and Confirm.")}</div>`);
		};
		const load_bin = async (scan_value) => {
			const response = await frappe.call({
				method: "cfg_kanban.services.production_material_flow.get_loose_wip_bin_balance",
				args: { cycle_name: flow.cycle, job_card: job.name,
					reusable_bin_scan: scan_value,
					requesting_cycle: flow.requesting_cycle || null,
					operator_session_token: state.session_token },
				freeze: true, freeze_message: __("Loading Loose WIP Bin contents..."),
			});
			balance = response.message || {};
			await dialog.set_value("reusable_bin_scan", balance.handling_unit_id || scan_value);
			const options = (balance.items || []).map(option_for);
			dialog.set_df_property("material_choice", "options", options.join("\n"));
			await dialog.set_value("material_choice", options.length === 1 ? options[0] : "");
			refresh_summary();
		};
		const submit_usage = async () => {
			if (!balance) frappe.throw(__("Scan the Loose WIP Bin first."));
			const option = dialog.get_value("material_choice");
			const index = Math.max(parseInt(String(option || "").split(".")[0], 10) - 1, 0);
			const material = (balance.items || [])[index];
			if (!material) frappe.throw(__("Select the material being used."));
			const qty = Number(dialog.get_value("qty") || 0);
			if (!(qty > 0) || qty > Number(material.available_qty) + 0.000001) {
				frappe.throw(__("Enter a quantity above zero and no more than {0} {1}.", [material.available_qty, material.stock_uom]));
			}
			await frappe.call({
				method: "cfg_kanban.services.production_material_flow.record_loose_wip_usage",
				args: { cycle_name: flow.cycle, job_card: job.name,
					reusable_bin_scan: balance.handling_unit_id, qty,
					item_code: material.item_code, batch_no: material.batch_no,
					confirmation: dialog.get_value("confirmation"),
					requesting_cycle: flow.requesting_cycle || null,
					event_token: frappe.utils.get_random(24),
					operator_session_token: state.session_token },
				freeze: true, freeze_message: __("Recording cumulative Loose WIP use..."),
			});
			frappe.show_alert({ message: __("Loose WIP use recorded for this Job Card's ERP consumption."), indicator: "green" });
			await dialog.set_value("qty", 0);
			await load_bin(balance.handling_unit_id);
			if (!(balance.items || []).length) {
				dialog.hide();
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			}
		};
		dialog = new frappe.ui.Dialog({
			title: __("Record Loose WIP Use: {0}", [job.operation || job.name]),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML" },
				{ fieldname: "reusable_bin_scan", label: __("Loose WIP Bin"), fieldtype: "Data" },
				{ fieldname: "camera_scan", label: __("Camera Scan Loose WIP Bin"), fieldtype: "Button",
					click: () => open_camera_scanner(load_bin) },
				{ fieldname: "material_choice", label: __("Material in Bin"), fieldtype: "Select", reqd: 1 },
				{ fieldname: "qty", label: __("Actual Quantity Used"), fieldtype: "Float", reqd: 1 },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator verified the Item, bin, and actual quantity used") },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data",
					description: __("Scan the bin, Select number, Material Quantity, and Confirm / Submit. Cancel closes this window.") },
			],
			primary_action_label: __("Record Use"),
			primary_action: submit_usage,
		});
		dialog.cfg_raw_scanner_handler = async (raw_value) => {
			const value = String(raw_value || "").trim();
			const command = value.toUpperCase();
			const select = command.match(/^(?:CFG:SELECT:)?(\d+)$/);
			const quantity = command.match(/^CFG:QTY:MATERIAL:([+]?(?:\d+\.?\d*|\.\d+))$/);
			if (["CFG:CMD:CONFIRM", "CFG:CMD:SUBMIT_MATERIALS"].includes(command)) return submit_usage();
			if (select && balance) {
				const index = Number(select[1]) - 1;
				const row = (balance.items || [])[index];
				if (!row) frappe.throw(__("That Loose WIP material number is not available."));
				return dialog.set_value("material_choice", option_for(row, index));
			}
			if (quantity) {
				const instruction = quantity[1];
				const next_qty = instruction.startsWith("+")
					? Number(dialog.get_value("qty") || 0) + Number(instruction)
					: Number(instruction);
				return dialog.set_value("qty", next_qty);
			}
			return load_bin(value);
		};
		dialog.cfg_quantity_handler = (qty, additive = false) => dialog.set_value(
			"qty", additive ? Number(dialog.get_value("qty") || 0) + qty : qty
		);
		dialog.show();
		refresh_summary();
		bind_confirmation_scanner(dialog, true);
		return dialog;
	}

	function prepare_consolidated_loose_wip_consumption_dialog(flow, job = null) {
		const e = frappe.utils.escape_html;
		const dialog = new frappe.ui.Dialog({
			title: job ? __("Prepare Job Card Loose WIP Consumption") : __("Prepare Consolidated Loose WIP Consumption"),
			fields: [
				{ fieldtype: "HTML", options: job
					? `<div class="alert alert-warning"><strong>${__("Completed Job Card posting")}</strong><br>${__("All unposted Loose WIP use recorded by operation-card cycles for Job Card {0} will be consolidated into one native ERPNext consumption Draft. Unused transferred balance from this Job Card will receive a controlled WIP-to-source return Draft.", [e(job.name)])}</div>`
					: `<div class="alert alert-warning"><strong>${__("Legacy final Work Order posting")}</strong><br>${__("All unposted Loose WIP use will be consolidated into one native ERPNext consumption Draft.")}</div>` },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: job
						? __("All operation-cycle usage was reviewed before Job Card consumption")
						: __("All operation usage was reviewed before final Work Order consumption") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data" },
			],
			primary_action_label: __("Create Consolidated ERP Draft"),
			primary_action: async (values) => {
				const response = await frappe.call({
					method: "cfg_kanban.services.production_material_flow.prepare_consolidated_loose_wip_consumption",
					args: { cycle_name: flow.cycle, confirmation: values.confirmation,
						job_card: job?.name,
						event_token: frappe.utils.get_random(24),
						operator_session_token: state.session_token },
					freeze: true, freeze_message: __("Preparing consolidated Loose WIP consumption..."),
				});
				dialog.hide();
				await operator_material_trace_dialog(response.message.stock_entry);
			},
		});
		dialog.show();
		bind_confirmation_scanner(dialog, true);
		return dialog;
	}

	function material_run_candidates() {
		return (state.context?.executions || []).filter((row) =>
			["Optional", "Required Before Progress"].includes(row.material_run_control) &&
			["Ready", "In Progress", "Paused"].includes(row.status));
	}

	function open_material_rotation_override(revoke = false) {
		if (!state.operator?.permissions?.override) {
			return scanner_command_message(__("Supervisor Override authority is required."));
		}
		const eligible = material_run_candidates().filter(row => !revoke || row.material_run_context?.material_rotation_override);
		const choices = [...new Map(eligible.filter(row => row.job_card).map(row =>
			[row.material_run_context?.work_order || row.effective_work_order || row.work_order || row.job_card, row])).values()];
		if (!choices.length || choices.length > 10) {
			return scanner_command_message(__("Scan the exact active Work Order's Process or Station Card before changing its FEFO approval."));
		}
		const names = choices.map(row => row.name);
		const event_token = frappe.utils.get_random(24);
		let submitting = false;
		const dialog = new frappe.ui.Dialog({
			title: revoke ? __("Revoke Work Order FEFO Override") : __("Approve Work Order FEFO Override"),
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-warning">${__("This applies to the full Work Order, all its operation cards and subsequent Material Runs. Expired material remains prohibited. An unrestricted supervisor must scan a reason, then Confirm.")}<br>${choices.map((row, index) => `${index + 1}. ${frappe.utils.escape_html(row.material_run_context?.work_order || row.job_card)} · ${frappe.utils.escape_html(row.operation)}`).join("<br>")}</div>` },
				{ fieldname: "execution_name", label: __("Work Order Context"), fieldtype: "Select", options: (names.length === 1 ? names : ["", ...names]).join("\n"), default: names.length === 1 ? names[0] : "", read_only: names.length === 1, reqd: 1 },
				{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: revoke ? __("Revoke") : __("Approve for Full Work Order"),
			primary_action: async values => {
				if (submitting) return;
				const selected = choices.find(row => row.name === values.execution_name);
				if (!selected) return scanner_command_message(__("Select the exact Work Order context using CFG:SELECT:n before confirming."));
				submitting = true;
				try {
					await frappe.call({ method: `cfg_kanban.services.material_rotation.${revoke ? "revoke" : "approve"}_work_order_material_rotation`,
						args: { ...values, event_token, operator_session_token: state.session_token,
							...(revoke ? { approval_name: selected.material_run_context.material_rotation_override.name } : {}) }, freeze: true });
					dialog.hide();
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} finally {
					submitting = false;
					if (dialog.$wrapper.is(":visible")) window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
				}
			},
		});
		dialog.cfg_require_prefixed_selection = true;
		dialog.cfg_raw_scanner_handler = value => dialog.set_value("reason", value);
		dialog.show();
		bind_confirmation_scanner(dialog, true, names, "execution_name");
	}


    async function open_material_source_recovery(initialCommand) {
        if (state.active_source_recovery) return state.active_source_recovery.focus();
        if (state.opening_source_recovery) return;
        if (!state.operator?.permissions?.override || !state.context?.cycle?.name)
            return scanner_command_message(__("Scan a Supervisor and the exact Production Card first."));
        state.opening_source_recovery = true;
        try {
            await frappe.require('/assets/cfg_kanban/js/material_source_recovery.js');
            state.active_source_recovery = await window.cfg_material_source_recovery.open({frappe,cycle:state.context.cycle.name,
                owner:()=>state.operator?`${state.operator.employee}:${state.operator.started_on}`:null,
                token:()=>state.session_token,error:error=>material_run_error_message(error)||error.message,
                onClose:()=>{state.active_source_recovery=null;restore_scanner_focus();}});
            if (typeof initialCommand === 'string' && initialCommand !== 'CFG:CMD:MATERIAL_SOURCE_RECOVERY')
                await state.active_source_recovery.scan(initialCommand);
        } catch(error) {scanner_command_message(material_run_error_message(error)||error.message);}
        finally {state.opening_source_recovery=false;}
    }

    async function open_production_short_close(initialCommand) {
        if (state.active_source_recovery) return state.active_source_recovery.focus();
		if (state.active_short_close) return state.active_short_close.focus();
        if (state.opening_short_close) return;
        if (!state.operator?.permissions?.override || !state.context?.cycle?.name)
            return scanner_command_message(__("Scan a Supervisor and the exact active Production Card first."));
        const cycle = state.context.cycle.name;
        state.opening_short_close = true;
        try {
            await frappe.require('/assets/cfg_kanban/js/production_short_close.js');
            state.active_short_close = await window.cfg_production_short_close.open({frappe, cycle,
                owner: () => state.operator ? `${state.operator.employee}:${state.operator.started_on}` : null, token: () => state.session_token,
                error: error => material_run_error_message(error) || error.message || __('Short close was not completed.'),
                success: async () => {},
                onClose: () => {state.active_short_close=null;restore_scanner_focus();}
            });
            if (initialCommand && initialCommand !== 'CFG:CMD:PRODUCTION_SHORT_CLOSE') await state.active_short_close.scan(initialCommand);
        } catch(error) {scanner_command_message(material_run_error_message(error));}
        finally {state.opening_short_close=false;}
    }

	function open_work_order_yield_override(revoke = false) {
		if (!state.operator?.permissions?.override) {
			return scanner_command_message(__("Supervisor Override authority is required."));
		}
		const eligible = (state.context?.executions || []).filter(row => row.job_card && !["Cancelled"].includes(row.status)).filter(row => !revoke || row.material_run_context?.yield_override);
		const choices = [...new Map(eligible.filter(row => row.job_card).map(row =>
			[row.material_run_context?.work_order || row.effective_work_order || row.work_order || row.job_card, row])).values()];
		if (!choices.length || choices.length > 10) {
			return scanner_command_message(__("Scan the exact active Work Order's Process or Station Card before changing its Yield / Quantity approval."));
		}
		const names = choices.map(row => row.name);
		const event_token = frappe.utils.get_random(24);
		let submitting = false;
		const dialog = new frappe.ui.Dialog({
			title: revoke ? __("Revoke Work Order Yield / Quantity Override") : __("Approve Work Order Yield / Quantity Override"),
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-warning">${__("This applies to the full Work Order, all its operation cards and subsequent Material Runs. Native ERP and customer production limits remain enforced. An unrestricted supervisor must scan a reason, then Confirm.")}<br>${choices.map((row, index) => `${index + 1}. ${frappe.utils.escape_html(row.material_run_context?.work_order || row.job_card)} · ${frappe.utils.escape_html(row.operation)}`).join("<br>")}</div>` },
				{ fieldname: "execution_name", label: __("Work Order Context"), fieldtype: "Select", options: (names.length === 1 ? names : ["", ...names]).join("\n"), default: names.length === 1 ? names[0] : "", read_only: names.length === 1, reqd: 1 },
				{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: revoke ? __("Revoke") : __("Approve for Full Work Order"),
			primary_action: async values => {
				if (submitting) return;
				const selected = choices.find(row => row.name === values.execution_name);
				if (!selected) return scanner_command_message(__("Select the exact Work Order context using CFG:SELECT:n before confirming."));
				submitting = true;
				try {
					await frappe.call({ method: `cfg_kanban.services.material_quantity_control.${revoke ? "revoke" : "approve"}_work_order_yield`,
						args: { ...values, event_token, operator_session_token: state.session_token,
							...(revoke ? { approval_name: selected.material_run_context.yield_override.name } : {}) }, freeze: true });
					dialog.hide();
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} finally {
					submitting = false;
					if (dialog.$wrapper.is(":visible")) window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
				}
			},
		});
		dialog.cfg_require_prefixed_selection = true;
		dialog.cfg_raw_scanner_handler = value => dialog.set_value("reason", value);
		dialog.show();
		bind_confirmation_scanner(dialog, true, names, "execution_name");
	}


	async function open_material_use_correction() {
		if (!state.operator?.permissions?.override) return scanner_command_message(__("Supervisor Override permission is required."));
		const rows = (state.context?.executions || []).filter(row => row.job_card && row.status !== "Cancelled");
		if (!rows.length || rows.length > 10) return scanner_command_message(__("Scan the exact operation Card first; up to ten Job Card contexts can be selected."));
		const names = rows.map(row => row.name);
		let context = null, busy = false, choice_page = 0;
		const token = frappe.utils.get_random(24);
		const dialog = new frappe.ui.Dialog({ title: __("Correct Actual Material Use"), fields: [
			{ fieldtype: "HTML", options: `<div class="alert alert-warning">${__("Correction changes actual material evidence and an unsubmitted ERP draft only. Posted entries require controlled ERP recovery. Select operation, then allocation; scan Material Quantity and a reason before Confirm.")}<br>${rows.map((row,index) => `${index+1}. ${frappe.utils.escape_html(row.job_card)} · ${frappe.utils.escape_html(row.operation)}`).join("<br>")}</div>` },
			{ fieldname: "execution_name", fieldtype: "Select", label: __("Operation Context"), options: (names.length === 1 ? names : ["",...names]).join("\n"), default: names.length === 1 ? names[0] : "", reqd: 1 },
			{ fieldname: "target", fieldtype: "Select", label: __("Recorded Allocation"), options: "", reqd: 1 },
			{ fieldname: "choices_guide", fieldtype: "HTML" },
			{ fieldname: "actual_qty", fieldtype: "Float", label: __("Correct Actual Used Quantity"), reqd: 1 },
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Correction Reason"), reqd: 1 },
			{ fieldname: "scanner_command", fieldtype: "Data", label: __("Scanner Input") },
		], primary_action_label: __("Record Controlled Correction"), primary_action: async values => {
			if (busy) return;
			if (!context?.choices.some(choice => choice.value === values.target)) return frappe.throw(__("Select the exact recorded allocation first."));
			busy = true;
			try {
				await frappe.call({ method: "cfg_kanban.services.material_quantity_control.correct_material_use",
					args: { ...values, event_token: token, operator_session_token: state.session_token,
						kanban_card: state.context.card.name }, freeze: true });
				dialog.hide();
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			} finally {
				busy = false;
				if (dialog.$wrapper.is(":visible")) window.setTimeout(() => dialog.get_field("scanner_command").set_focus(),80);
			}
		} });
		const show_choices = async () => {
			await dialog.set_value("target", "");
			await dialog.set_value("actual_qty", null);
			const choices = (context?.choices || []).slice(choice_page*10,choice_page*10+10);
			dialog.set_df_property("target", "options", ["",...choices.map(choice => choice.value)].join("\n"));
			dialog.get_field("choices_guide").$wrapper.html(`${__("Material choices")} (${choice_page+1}/${Math.max(1,Math.ceil((context?.choices.length || 0)/10))}) · CFG:CMD:NEXT_MATERIALS / CFG:CMD:PREVIOUS_MATERIALS<br>`+choices.map((choice,index) => `${index+1}. ${frappe.utils.escape_html(choice.label)}`).join("<br>"));
			dialog.cfg_scanner_selection_values = choices.map(choice => choice.value);
			dialog.cfg_scanner_selection_field = "target";
		};
		dialog.cfg_material_page_handler = async value => {
			if (!context) return;
			choice_page = Math.max(0,Math.min(Math.max(0,Math.ceil(context.choices.length/10)-1),choice_page+(value.toUpperCase().includes(":NEXT_") ? 1 : -1)));
			await show_choices();
			window.setTimeout(() => dialog.get_field("scanner_command").set_focus(),80);
		};
		const load = async name => {
			context = null;
			await dialog.set_value("target", "");
			const response = await frappe.call({ method: "cfg_kanban.services.material_quantity_control.material_correction_context",
				args: { execution_name: name, operator_session_token: state.session_token } });
			if (dialog.get_value("execution_name") !== name) return;
			context = response.message;
			if (!context.choices.length) {
				context.choices = [];
				return frappe.msgprint(__("No selectable correction. Cancel and review the exact operation context. Posted ERP and adopted Material Runs require their controlled recovery path."));
			}
			choice_page = 0;
			await show_choices();
		};
		dialog.cfg_selection_changed = async value => {
			if (names.includes(value)) return load(value);
			const choice = context?.choices.find(choice => choice.value === value);
			if (choice) await dialog.set_value("actual_qty", choice.qty);
		};
		dialog.cfg_quantity_handler = (qty, additive) => dialog.set_value("actual_qty", additive ? Number(dialog.get_value("actual_qty") || 0) + qty : qty);
		dialog.cfg_raw_scanner_handler = value => /^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.test(value) ? dialog.cfg_material_page_handler(value) : dialog.set_value("reason", value);
		dialog.cfg_require_prefixed_selection = true;
		dialog.show();
		bind_confirmation_scanner(dialog, true, names, "execution_name");
		dialog.get_field("execution_name").$input.on("change.cfg-actual-use", () => load(dialog.get_value("execution_name")));
		if (names.length === 1) await load(names[0]);
	}



    async function open_hopper_recovery() {
        if (!state.operator?.permissions?.override) return scanner_command_message(__("Supervisor Override authority is required."));
        const actions = ["Transfer remaining", "Confirm physically empty", "Discard remaining", "Carry into Work Order"];
        let context = null, busy = false, request = null, target_context = null, target_page = 0;
        const token = frappe.utils.get_random(24);
        const dialog = new frappe.ui.Dialog({title:__("Recover Hopper"),fields:[
            {fieldname:"guide",fieldtype:"HTML",options:__("Scan the physical Hopper. Closed Work Orders are supported. Return open reservations through Recover Material Run first. This action handles intermediate WIP only.")},
            {fieldname:"hopper_scan",label:__("Source Hopper"),fieldtype:"Data",reqd:1},
            {fieldname:"action",label:__("Recovery Action"),fieldtype:"Select",options:["",...actions].join("\n"),reqd:1},
            {fieldname:"destination_scan",label:__("Empty Destination Hopper"),fieldtype:"Data",depends_on:"eval:doc.action=='Transfer remaining'"},
            {fieldname:"target_work_order",label:__("New Active Work Order"),fieldtype:"Data",depends_on:"eval:doc.action=='Carry into Work Order'"},
            {fieldname:"target_job_card",label:__("Receiving Rinse Job Card"),fieldtype:"Select",options:"",depends_on:"eval:doc.action=='Carry into Work Order'"},
            {fieldname:"target_guide",fieldtype:"HTML",depends_on:"eval:doc.action=='Carry into Work Order'"},
            {fieldname:"physical_qty",label:__("Confirmed Physical Quantity (zero for Confirm Empty)"),fieldtype:"Data",default:"",reqd:1},
            {fieldname:"reason",label:__("Recovery Reason"),fieldtype:"Small Text",reqd:1},
            {fieldname:"scanner_command",label:__("Scanner Input"),fieldtype:"Data"},
        ],primary_action_label:__("Confirm Recovery"),primary_action:async values=>{
            if(busy)return;
            if(!context || context.hopper_scan!==values.hopper_scan) return frappe.throw(__("Load the source Hopper first."));
            if(values.physical_qty===null || values.physical_qty===undefined || String(values.physical_qty).trim()==="" || !Number.isFinite(Number(values.physical_qty))) return frappe.throw(__("Scan or enter the confirmed physical quantity, including zero for Empty."));
            if(values.action==="Carry into Work Order" && (!target_context || target_context.work_order!==values.target_work_order || !target_context.choices.some(row=>row.name===values.target_job_card))) return frappe.throw(__("Load the new Work Order and select its exact Rinse Job Card first."));
            const args={hopper_fill:context.hopper_fill,hopper_scan:values.hopper_scan,action:values.action,
                destination_scan:values.action==="Transfer remaining"?values.destination_scan:null,
                target_work_order:values.action==="Carry into Work Order"?values.target_work_order:null,
                target_job_card:values.action==="Carry into Work Order"?values.target_job_card:null,
                physical_qty:Number(values.physical_qty || 0),reason:values.reason,event_token:token,operator_session_token:state.session_token};
            if(request && JSON.stringify(request)!==JSON.stringify(args)) return frappe.throw(__("Retry the original recovery data or cancel and reload the Hopper to reconcile its current state."));
            request=args;busy=true;
            try {
                await frappe.call({method:"cfg_kanban.services.hopper_recovery.recover_hopper",args:request,freeze:true});
                dialog.hide();
                frappe.show_alert({message:__("Hopper recovery recorded"),indicator:"green"});
                if(state.context?.card) await load_card(state.context.card.qr_code || state.context.card.card_number);
            } finally {
                busy=false;
                if(dialog.$wrapper.is(":visible"))window.setTimeout(()=>dialog.get_field("scanner_command").set_focus(),80);
            }
        }});
        const load=async value=>{
            context=null;
            try {
                const response=await frappe.call({method:"cfg_kanban.services.hopper_recovery.recovery_context",args:{hopper_scan:value,operator_session_token:state.session_token}});
                if(dialog.get_value("hopper_scan")!==value)return;
                context={...response.message,hopper_scan:value};
                dialog.set_df_property("hopper_scan","read_only",1);
                dialog.get_field("guide").$wrapper.html(`${frappe.utils.escape_html(context.item_code || "")} · ${frappe.utils.escape_html(context.work_order)} (${frappe.utils.escape_html(context.work_order_status)})<br>${__("Remaining")}: ${context.remaining_qty} ${frappe.utils.escape_html(context.stock_uom)} · ${__("Reserved")}: ${context.reserved_qty}<br>${actions.map((action,i)=>`${i+1}. ${__(action)}`).join("<br>")}<br>${__("Transfer/Discard/Carry: confirm the full remaining quantity. Carry credits inherited Rinse output on the new Work Order, with no new raw draw or processing time. Confirm Empty: physically check the Hopper and scan quantity zero. Scan a reason, then Confirm.")}`);
                dialog.cfg_scanner_selection_values=actions;dialog.cfg_scanner_selection_field="action";
            } finally {
                if(dialog.$wrapper.is(":visible"))window.setTimeout(()=>dialog.get_field("scanner_command").set_focus(),80);
            }
        };
        const show_targets=()=>{
            const rows=(target_context?.choices || []).slice(target_page*10,target_page*10+10);
            dialog.cfg_scanner_selection_values=rows.map(row=>row.name);dialog.cfg_scanner_selection_field="target_job_card";
            dialog.set_df_property("target_job_card","options",["",...(target_context?.choices || []).map(row=>row.name)].join("\n"));
            dialog.get_field("target_guide").$wrapper.html(__("Select receiving Rinse Job Card; only additional inputs will be consumed. NEXT_MATERIALS/PREVIOUS_MATERIALS change pages.")+"<br>"+rows.map((row,i)=>`${i+1}. ${frappe.utils.escape_html(row.label)}`).join("<br>"));
        };
        const load_target=async value=>{
            target_context=null;await dialog.set_value("target_job_card","");
            try {
                const response=await frappe.call({method:"cfg_kanban.services.hopper_carry_in.carry_in_targets",args:{hopper_fill:context.hopper_fill,target_work_order:value,operator_session_token:state.session_token}});
                if(dialog.get_value("target_work_order")!==value)return;
                target_context=response.message;target_page=0;show_targets();
                if(!target_context.choices.length)frappe.msgprint(__("No eligible receiving Rinse Job Card. Cancel and review the target Work Order."));
            } finally {
                if(dialog.$wrapper.is(":visible"))window.setTimeout(()=>dialog.get_field("scanner_command").set_focus(),80);
            }
        };
        dialog.cfg_require_prefixed_selection=true;
        dialog.cfg_selection_changed=async value=>{
            if(!actions.includes(value))return;
            target_context=null;await dialog.set_value("target_work_order","");await dialog.set_value("target_job_card","");
            dialog.cfg_scanner_selection_values=actions;dialog.cfg_scanner_selection_field="action";
            await dialog.set_value("destination_scan","");await dialog.set_value("physical_qty",null);
        };
        dialog.cfg_quantity_handler=(qty,additive)=>dialog.set_value("physical_qty",String(additive?Number(dialog.get_value("physical_qty") || 0)+qty:qty));
        dialog.cfg_raw_scanner_handler=async value=>{
            if(!context){await dialog.set_value("hopper_scan",value);return load(value);}
            if(dialog.get_value("action")==="Carry into Work Order"){
                if(/^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.test(value) && target_context){
                    target_page=Math.max(0,Math.min(Math.max(0,Math.ceil(target_context.choices.length/10)-1),target_page+(value.toUpperCase().includes(":NEXT_")?1:-1)));return show_targets();
                }
                if(!target_context){await dialog.set_value("target_work_order",value);return load_target(value);}
            }
            if(dialog.get_value("action")==="Transfer remaining" && !dialog.get_value("destination_scan"))return dialog.set_value("destination_scan",value);
            return dialog.set_value("reason",value);
        };
        dialog.cfg_material_page_handler=value=>dialog.cfg_raw_scanner_handler(value);
        dialog.show();bind_confirmation_scanner(dialog,true,[],"action");
        dialog.get_field("target_work_order").$input.on("change.cfg-hopper-target",()=>{if(context && dialog.get_value("target_work_order"))load_target(dialog.get_value("target_work_order"));});
        dialog.get_field("action").$input.on("change.cfg-hopper-action",()=>dialog.cfg_selection_changed(dialog.get_value("action")));
        dialog.get_field("hopper_scan").$input.on("change.cfg-hopper-recovery",()=>{if(!context && dialog.get_value("hopper_scan"))load(dialog.get_value("hopper_scan"));});
    }

    async function open_reservations(command = null) {
        if (state.active_reservations) return typeof command === 'string' ? state.active_reservations.scan(command) : state.active_reservations.focus();
        if (state.opening_reservations) return;
        if (!state.operator || !state.session_token) return scanner_command_message(__("Scan your operator QR first."));
        if (state.active_command_dialog?.$wrapper?.is(":visible") || state.active_material_trace_dialog?.dialog?.$wrapper?.is(":visible") || state.active_certificate_dialog?.dialog?.$wrapper?.is(":visible")) return restore_scanner_focus();
        const requestedToken = state.session_token, requestedEmployee = state.operator.employee;
        state.opening_reservations = true;
        try {
            await frappe.require('/assets/cfg_kanban/js/reservation_inspection.js');
            if (state.session_token !== requestedToken || state.operator?.employee !== requestedEmployee) return;
            state.active_reservations = window.cfg_reservations.open({frappe,
                token:()=>state.session_token, employee:()=>state.operator?.employee,
                initialScan:state.context?.card?.name || '', translate:__,
                notify:message=>frappe.show_alert({message:frappe.utils.escape_html(message),indicator:'orange'}),
                nonce:()=>frappe.utils.get_random(32),
                onOpenWork:scan=>load_card(scan),
                onClose:()=>{state.active_reservations=null;restore_scanner_focus();}});
            await state.active_reservations?.ready;
            if (typeof command === 'string') await state.active_reservations?.scan(command);
        } catch (_) {scanner_command_message(__("Reservations could not open. Refresh the browser and try again."));}
        finally {state.opening_reservations = false;}
    }

    async function open_material_run_recovery() {
        if (!state.operator?.permissions?.override) return scanner_command_message(__("Supervisor Override authority is required."));
        const actions = ["Release unused", "Reconstruct hopper"];
        let context = null, busy = false, choices = [], page_index = 0;
        const token = frappe.utils.get_random(24);
        const dialog = new frappe.ui.Dialog({title:__("Recover Material Run"),fields:[
            {fieldname:"guide",fieldtype:"HTML"},
            {fieldname:"material_run",label:__("Exact Material Run"),fieldtype:"Data",reqd:1},
            {fieldname:"action",label:__("Recovery Action"),fieldtype:"Select",options:["",...actions].join("\n"),reqd:1},
            {fieldname:"hopper_scan",label:__("Physical Hopper"),fieldtype:"Data",depends_on:"eval:doc.action=='Reconstruct hopper'"},
            {fieldname:"physical_qty",label:__("Confirmed Physical Quantity"),fieldtype:"Float",depends_on:"eval:doc.action=='Reconstruct hopper'"},
            {fieldname:"reason",label:__("Recovery Reason"),fieldtype:"Small Text",reqd:1},
            {fieldname:"scanner_command",label:__("Scanner Input"),fieldtype:"Data"},
        ],primary_action_label:__("Confirm Recovery"),primary_action:async values=>{
            if(busy)return;
            if(!context || context.material_run!==values.material_run) return frappe.throw(__("Load the exact Material Run first."));
            busy=true;
            try {
                await frappe.call({method:"cfg_kanban.services.material_run_recovery.recover_material_run",
                    args:{...values,hopper_scan:values.action==="Reconstruct hopper"?values.hopper_scan:null,physical_qty:values.action==="Reconstruct hopper"?values.physical_qty:0,event_token:token,operator_session_token:state.session_token},freeze:true});
                dialog.hide();
                if(state.context?.card) await load_card(state.context.card.qr_code || state.context.card.card_number);
            } finally {
                busy=false;
                if(dialog.$wrapper.is(":visible"))window.setTimeout(()=>dialog.get_field("scanner_command").set_focus(),80);
            }
        }});
        const show_page=()=>{
            const rows=choices.slice(page_index*10,page_index*10+10);
            dialog.cfg_scanner_selection_values=rows.map(row=>row.name);
            dialog.cfg_scanner_selection_field="material_run";
            dialog.get_field("guide").$wrapper.html(__("Select a Material Run with CFG:SELECT:n; NEXT_MATERIALS/PREVIOUS_MATERIALS change pages. You may also scan or enter an exact historical Material Run ID.")+"<br>"+rows.map((row,i)=>`${i+1}. ${frappe.utils.escape_html(row.name)}`).join("<br>"));
        };
        const load=async name=>{
            context=null;
            const response=await frappe.call({method:"cfg_kanban.services.material_run_recovery.recovery_context",args:{material_run:name,operator_session_token:state.session_token}});
            if(dialog.get_value("material_run")!==name)return;
            context=response.message;
            dialog.set_df_property("material_run","read_only",1);
            dialog.get_field("guide").$wrapper.html(`${frappe.utils.escape_html(context.work_order)} · ${frappe.utils.escape_html(context.operation)}<br>${__("Unused components")}: ${context.unused_qty} · ${__("Hopper reserved")}: ${context.hopper_reserved_qty} · ${__("Recorded good output")}: ${context.good_qty}<br>1. ${__("Release unused")}<br>2. ${__("Reconstruct hopper")}<br>${__("Release preserves used quantities and ERP stock. Reconstruction requires untouched output; confirm physical quantity and a reason.")}`);
            dialog.cfg_scanner_selection_values=actions;
            dialog.cfg_scanner_selection_field="action";
        };
        dialog.cfg_require_prefixed_selection=true;
        dialog.cfg_selection_changed=async value=>{
            if(choices.some(row=>row.name===value))return load(value);
            if(actions.includes(value)){
                await dialog.set_value("hopper_scan","");await dialog.set_value("physical_qty",0);
                dialog.cfg_scanner_selection_values=actions;dialog.cfg_scanner_selection_field="action";
            }
        };
        dialog.cfg_quantity_handler=(qty,additive)=>dialog.set_value("physical_qty",additive?Number(dialog.get_value("physical_qty")||0)+qty:qty);
        dialog.cfg_raw_scanner_handler=async value=>{
            if(/^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.test(value) && !context){
                page_index=Math.max(0,Math.min(Math.ceil(choices.length/10)-1,page_index+(value.toUpperCase().includes(":NEXT_")?1:-1)));return show_page();
            }
            if(!context){await dialog.set_value("material_run",value);return load(value);}
            if(dialog.get_value("action")==="Reconstruct hopper" && !dialog.get_value("hopper_scan"))return dialog.set_value("hopper_scan",value);
            return dialog.set_value("reason",value);
        };
        dialog.show();bind_confirmation_scanner(dialog,true,[],"material_run");
        dialog.get_field("material_run").$input.on("change.cfg-recovery",()=>{if(!context && dialog.get_value("material_run"))load(dialog.get_value("material_run"));});
        const executions=(state.context?.executions||[]).filter(row=>row.job_card);
        const ids=[...new Set(executions.map(row=>row.name))];
        const responses=await Promise.all(ids.map(execution_name=>frappe.call({method:"cfg_kanban.services.material_run_recovery.recovery_runs",args:{execution_name,operator_session_token:state.session_token}})));
        choices=[...new Map(responses.flatMap(response=>response.message||[]).map(row=>[row.name,row])).values()];
        if(!context)show_page();
    }

    const resourceCommands={RESOURCE_EMPTY:'Confirm Empty',RESOURCE_CLEAN:'Confirm Cleaning',RESOURCE_DISCREPANCY:'Report Discrepancy',RESOURCE_HOLD:'Maintenance Hold',RESOURCE_RECONCILE:'Clear Operational Hold',RESOURCE_OUTFLOW:'Record Outflow',RESOURCE_DISPOSE_QC:'Close Disposed QC'};
    async function show_resource_availability(){
        if(!state.context?.master?.resource_control)return;
        const candidates=material_run_candidates().filter(r=>r.material_run_hopper_mode&&r.material_run_hopper_mode!=='None');
        const box=$('<div class="frappe-card p-3 mb-3 cfg-resource-availability"></div>').prependTo($root);
        $('<strong></strong>').text(__('Permanent production resources')).appendTo(box);
        if(candidates.length!==1){$('<p></p>').text(__('Scan Start Material Run and choose the exact operation to see its eligible resources.')).appendTo(box);return;}
        const card=state.context.card.name,execution=candidates[0];
        try{
            const response=await frappe.call({method:'cfg_kanban.services.production_resources.eligible_resources',args:{execution_name:execution.name,operator_session_token:state.session_token}});
            if(state.context?.card?.name!==card)return;
            if(!response.message?.length)$('<p></p>').text(__('No eligible resource. Review QC, holds and empty/cleaning gates.')).appendTo(box);
            for(const resource of response.message||[])$('<button type="button" class="btn btn-default m-1"></button>').text(resource.resource_name+' · '+resource.status).appendTo(box).on('click',()=>open_material_run_dialog(execution.name,resource.qr_payload));
            $('<small class="d-block"></small>').text(__('Selection prepares a dialog only; Confirm reserves the resource. Start Operation is still manual.')).appendTo(box);
        }catch(error){$('<p class="text-danger"></p>').text(__('Resource readiness could not be refreshed; use Start Material Run to recheck.')).appendTo(box);}
    }

    async function open_production_resource(initialScan=null,preferredAction=null){
        if(!state.operator)return show_operator_login(false);
        let current=null,busy=false,pendingRequest=null,requestToken=frappe.utils.get_random(24),physicalConfirmed=false;
        const rpc=async(method,args)=>(await frappe.call({method:'cfg_kanban.services.production_resources.'+method,args:{...args,operator_session_token:state.session_token},freeze:true})).message;
        const focus=()=>{if(dialog.$wrapper.is(':visible'))window.setTimeout(()=>dialog.get_field('scanner_command').set_focus(),80);};
        const outflows=['Sample','Loss','Reject','Residual'];
        const dialog=new frappe.ui.Dialog({title:__('Production Resource Control'),fields:[
            {fieldname:'guide',fieldtype:'HTML'},
            {fieldname:'resource_scan',label:__('Permanent Resource QR'),fieldtype:'Data',reqd:1},
            {fieldname:'read_resource',label:__('Read Resource QR'),fieldtype:'Button',click:()=>load(dialog.get_value('resource_scan'))},
            {fieldname:'action',label:__('Controlled Action'),fieldtype:'Select',options:'\n',change:()=>choose(dialog.get_value('action'))},
            {fieldname:'physical_qty',label:__('Verified physical count in balance UOM (including zero)'),fieldtype:'Float'},
            {fieldname:'quantity',label:__('Approved outflow quantity in balance UOM'),fieldtype:'Float'},
            {fieldname:'outflow_kind',label:__('Outflow kind'),fieldtype:'Select',options:'\n'+outflows.join('\n')},
            {fieldname:'reason',label:__('Floor-visible reason / cleaning confirmation'),fieldtype:'Small Text'},
            {fieldname:'scanner_command',label:__('Scan choice, quantity, reason, Confirm or Cancel'),fieldtype:'Data'},
        ],primary_action_label:__('Confirm Resource Action'),primary_action:async()=>{
            if(busy)return;
            const action=dialog.get_value('action');
            if(!current||!current.actions.includes(action))return frappe.throw(__('Read the current resource and choose an authorised action.'));
            const reason=String(dialog.get_value('reason')||'').trim();if(!reason)return frappe.throw(__('Scan or enter a floor-visible reason.'));
            if(['Confirm Empty','Clear Operational Hold'].includes(action)&&!physicalConfirmed)return frappe.throw(__('Scan or enter the verified physical count, including zero.'));
            const args={resource_name:current.resource,resource_scan:current.qr_payload,expected_basis:current.basis,action,reason,event_token:requestToken,physical_qty:physicalConfirmed?Number(dialog.get_value('physical_qty')):null,quantity:action==='Record Outflow'?Number(dialog.get_value('quantity')):null,quantity_uom:current.stock_uom,outflow_kind:dialog.get_value('outflow_kind')||null};
            if(pendingRequest&&JSON.stringify(pendingRequest)!==JSON.stringify(args))return frappe.throw(__('Retry the original request or Cancel and rescan before changing data.'));
            pendingRequest=args;busy=true;
            try{await rpc('act',args);dialog.hide();frappe.show_alert({message:__('Resource action recorded; no operation was started.'),indicator:'green'});if(state.context?.card)await load_card(state.context.card.qr_code||state.context.card.card_number);}
            catch(error){if(error?.exc_type||error?.responseJSON?.exc_type)pendingRequest=null;throw error;}
            finally{busy=false;focus();}
        }});
        function paint(){
            const e=frappe.utils.escape_html;
            dialog.get_field('guide').$wrapper.html(current?`<div class="alert alert-info"><b>${e(current.resource_name)} · ${e(current.resource_cycle||__('No active contents'))}</b><br>${e(current.status)} · ${e(current.remaining_qty==null?'—':String(current.remaining_qty))} ${e(current.stock_uom)}<br>${e(current.blocking_reason||'')}<br>${current.actions.map((a,i)=>`${i+1}. ${e(a)}`).join(' · ')}<br><small>${__('Select action with CFG:SELECT:n or its RESOURCE command. Outflow then selects 1 Sample / 2 Loss / 3 Reject / 4 Residual. Scan quantity/count, reason and Confirm. Cancel records nothing.')}</small></div>`:`<div class="alert alert-info">${__('Scan the permanent CFG:RESOURCE QR. Current contents and gates will be resolved on the server.')}</div>`);
            dialog.set_df_property('physical_qty','hidden',!['Confirm Empty','Clear Operational Hold'].includes(dialog.get_value('action')));
            for(const name of ['quantity','outflow_kind'])dialog.set_df_property(name,'hidden',dialog.get_value('action')!=='Record Outflow');
            const host=dialog.get_field('guide').$wrapper;
            if(current?.qc_task)$('<button type="button" class="btn btn-primary mt-2"></button>').text(__('Open current occupancy QC · CFG:CMD:RESOURCE_QC')).appendTo(host).on('click',openQC);
        }
        async function choose(action){
            if(busy||pendingRequest)return;
            physicalConfirmed=false;requestToken=frappe.utils.get_random(24);await dialog.set_value('physical_qty',null);await dialog.set_value('quantity',null);await dialog.set_value('outflow_kind','');paint();focus();
        }
        async function load(value){
            if(busy||pendingRequest)return frappe.throw(__('Finish the current request or Cancel before changing resource.'));
            const next=await rpc('context',{resource_scan:value});
            current=next;await dialog.set_value('resource_scan',next.qr_payload);dialog.set_df_property('action','options','\n'+next.actions.join('\n'));await dialog.set_value('action','');physicalConfirmed=false;requestToken=frappe.utils.get_random(24);
            if(preferredAction==='Open QC Task'){preferredAction=null;return openQC();}
            if(preferredAction&&next.actions.includes(preferredAction)){await dialog.set_value('action',preferredAction);preferredAction=null;}
            paint();focus();
        }
        async function openQC(){if(!current?.qc_task)return frappe.throw(__('No current, authorised resource QC task is available.'));if(busy||pendingRequest)return;const task=current.qc_task;dialog.hide();await load_process_task_scan('CFG:PROCESS_TASK:'+task);}
        dialog.cfg_require_prefixed_selection=true;
        dialog.cfg_numbered_selection_handler=async index=>{
            if(!current||index<0||index>9||busy||pendingRequest)return;
            if(dialog.get_value('action')==='Record Outflow'&&!dialog.get_value('outflow_kind')){if(outflows[index])await dialog.set_value('outflow_kind',outflows[index]);}
            else if(current.actions[index])await dialog.set_value('action',current.actions[index]);
            paint();
        };
        dialog.cfg_quantity_handler=async(qty,additive)=>{if(busy||pendingRequest)return;const field=dialog.get_value('action')==='Record Outflow'?'quantity':'physical_qty';await dialog.set_value(field,(additive?Number(dialog.get_value(field)||0):0)+qty);if(field==='physical_qty')physicalConfirmed=true;};
        dialog.cfg_raw_scanner_handler=async value=>{
            const command=String(value||'').trim();
            if(/^CFG:RESOURCE:/i.test(command))return load(command);
            if(command==='CFG:CMD:RESOURCE_QC')return openQC();
            const action=resourceCommands[command.replace(/^CFG:CMD:/,'')];if(action){if(!current)return frappe.throw(__('Scan the permanent resource first.'));if(!current.actions.includes(action))return frappe.throw(__('This resource action is not authorised.'));return dialog.set_value('action',action);}
            if(!current)return frappe.throw(__('Scan the permanent Resource QR first.'));
            if(busy||pendingRequest)return;return dialog.set_value('reason',command);
        };
        dialog.show();bind_confirmation_scanner(dialog,true);
        dialog.get_field('physical_qty').$input.on('input.cfg-resource',()=>{physicalConfirmed=true;});
        paint();if(initialScan)await load(initialScan);focus();
    }

	async function open_material_run_dialog(preferred_execution = null, selectedResource = null) {
		if (!state.context?.cycle || !state.context?.card) return scanner_command_message(__("Scan an active production or Process Card first."));
		if (!state.operator?.permissions?.report_progress) return scanner_command_message(__("This operator cannot open a Material Run."));
		const candidates = material_run_candidates().filter(row => !preferred_execution || row.name === preferred_execution);
		if (!candidates.length) return scanner_command_message(__("No Ready or started operation on this Card has Material Run Control enabled."));
		if (candidates.length > 10) return scanner_command_message(__("More than ten operations are eligible. Open the exact Process or Station Card first."));
        if (!window.CFGNumberInput) await frappe.require("/assets/cfg_kanban/js/number_input.js");
        if (!window.CFGNumberInput) return frappe.throw(__("Number input is unavailable. Reload the Operator Panel."));
		const values = candidates.map(row => row.name);
		const options = candidates.map((row, i) => `${i + 1}. ${row.operation} · ${row.workstation || "-"} · ${row.job_card || "-"}`);
		const contexts = Object.fromEntries(candidates.map(row => [row.name, {
			execution: row.name, operation: row.operation, execution_status: row.status,
			boundary_mode: row.material_run_output_boundary || "None",
			boundary_required: row.material_run_output_boundary === "Every Material Run",
			material_rules: [], open_run: row.material_run,
			output_item_code: state.context.master?.item_code || state.context.cycle.item_code || state.context.card.item_code,
			...(row.material_run_context || {}),
			hopper_mode: row.material_run_context?.hopper_mode ?? row.material_run_hopper_mode ?? "None",
			hopper_warehouse: row.material_run_context?.hopper_warehouse ?? row.material_run_hopper_warehouse,
		}]));
		let queue = Promise.resolve();
		const context = () => contexts[dialog.get_value("execution_name")];
		const owner_session = state.session_token, owner_employee = state.operator?.employee, owner_card = state.context.card.name;
		const same_owner = () => state.session_token === owner_session && state.operator?.employee === owner_employee && state.context?.card?.name === owner_card;
		const focus = () => { if (dialog.$wrapper.is(":visible")) window.setTimeout(() => {
			if (!dialog.$wrapper.is(":visible") || !same_owner()) return;
			if (dialog.cfg_material_run_coach) return dialog.cfg_material_run_coach.focus();
			dialog.get_field("scanner_command").set_focus();
		}, 80); };
		const refresh = () => refresh_material_run_guide(dialog, context(), options);
		const lock = () => { dialog.cfg_selection_locked = true; dialog.set_df_property("execution_name", "read_only", 1); };
		const editable = () => {
			if (dialog.cfg_material_run_submitting || dialog.cfg_material_run_pending_request) {
				frappe.show_alert({message:__("Retry the original confirmation or Cancel and reload the Card to reconcile its outcome before editing."),indicator:"orange"});
				return false;
			}
			return true;
		};
		const reject_scan = message => {
			dialog.cfg_material_scan_error = String(message);
			material_run_feedback(dialog, "error", __("Scan rejected"), message);refresh();
			throw new Error(message);
		};
		const enqueue = task => {
			const next = queue.catch(() => {}).then(async () => {
				if (!dialog.$wrapper.is(":visible") || !same_owner() || !editable()) return;
				dialog.cfg_material_run_checking = true;refresh();
				try { return await task(); }
				catch (error) {
					dialog.cfg_material_scan_error = material_run_error_message(error);
					material_run_feedback(dialog, "error", __("Scan rejected"), dialog.cfg_material_scan_error);
					throw error;
				}
				finally { dialog.cfg_material_run_checking = false;refresh();focus(); }
			});
			queue = next;
			return next;
		};
		const dialog = new frappe.ui.Dialog({title:__("Start Operation Material Run"), fields:[
			{fieldname:"material_run_guide",fieldtype:"HTML"},
			{fieldname:"execution_name",label:__("Operation Context"),fieldtype:"Select",options:(candidates.length === 1 ? values : ["",...values]).join("\n"),default:candidates.length === 1 ? values[0] : "",read_only:candidates.length === 1},
			{fieldname:"material_draw_summary",fieldtype:"HTML"},
			{fieldname:"output_serial_boundary",label:__("New Output Boundary"),fieldtype:"Data",description:__("Scan 100 to set this boundary, or +5 to add five. Blank starts at zero for addition. Incoming source boundaries stay on their original records.")},
            {fieldname:"printed_expiry",label:__("Printed Expiry (Bag Label)"),fieldtype:"Date",hidden:1,description:__("Observed label date. Source certificates, expiry gates and Manufacture remain authoritative.")},
            {fieldname:"material_run_data_review",fieldtype:"HTML"},
            {fieldname:"scan_run_data",label:__("Scan Compound Bag Data"),fieldtype:"Button",hidden:1,click:()=>dialog.cfg_material_run_data_handler("scan")},
            {fieldname:"clear_run_data",label:__("Clear Bag Data"),fieldtype:"Button",hidden:1,click:()=>dialog.cfg_material_run_data_handler("clear")},
            {fieldname:"camera_run_data",label:__("Camera Scan Bag Data"),fieldtype:"Button",hidden:1,click:()=>dialog.cfg_material_run_data_handler("camera")},
            {fieldname:"scan_boundary_next",label:__("Scan Output Boundary Next"),fieldtype:"Button",click:()=>dialog.cfg_boundary_capture_handler()},
			{fieldname:"material_quantity",label:__("Material Quantity"),fieldtype:"Float",default:0},
			{fieldname:"apply_material_quantity",label:__("Apply Quantity"),fieldtype:"Button",click:()=>dialog.cfg_quantity_handler(Number(dialog.get_value("material_quantity") || 0))},
			{fieldname:"material_source_scan",label:__("Source Tag / Hopper / Output Boundary"),fieldtype:"Data"},
			{fieldname:"read_material_source",label:__("Read Scan"),fieldtype:"Button",click:()=>dialog.cfg_raw_scanner_handler(dialog.get_value("material_source_scan"))},
			{fieldname:"scanner_command",label:__("Scanner Input"),fieldtype:"Data",description:__("Follow the checklist: new output boundary, destination Hopper if configured, then quantity and source for each item. Recognized sources also work out of order. CFG:SELECT:n selects a material; source-first scans wait for quantity.")},
		],primary_action_label:__("Start Material Run"),primary_action:async form => {
			if (dialog.cfg_material_run_submitting) return;
			let tail;
			do { tail = queue;await tail.catch(() => {}); } while (tail !== queue);
			if (dialog.cfg_material_run_submitting || !dialog.$wrapper.is(":visible") || !same_owner()) return;
			const current = context();
			if (!current || current.open_run) {
				material_run_feedback(dialog, "info", current?.open_run ? __("Run already open") : __("Select operation"), current?.open_run?.name || "");refresh();
				frappe.show_alert({message:current?.open_run ? __("Material Run {0} is already open.",[current.open_run.name]) : __("Select the exact operation first."),indicator:"orange"});return focus();
			}
			const readiness = material_run_readiness(dialog, current);
			if (!readiness.ready && !dialog.cfg_material_run_pending_request) {
				material_run_feedback(dialog, "error", __("More input needed"), __("Complete every red checklist row before confirming."));refresh();
				frappe.show_alert({message:__("Complete every red checklist row before confirming."),indicator:"orange"});return focus();
			}
			const args = {execution_name:dialog.get_value("execution_name"),output_serial_boundary:dialog.get_value("output_serial_boundary"),
				material_draws:JSON.stringify(dialog.cfg_material_draws || []),hopper_scan:dialog.cfg_hopper_scan || null,
				event_token:dialog.cfg_material_run_event_token,operator_session_token:state.session_token};
            const data = data_values();
            if (data && Object.keys(data.values).length) Object.assign(args,{material_run_data:JSON.stringify(data),printed_expiry:dialog.get_value("printed_expiry") || null,kanban_card:owner_card});
			if (dialog.cfg_material_run_pending_request && JSON.stringify(args) !== JSON.stringify(dialog.cfg_material_run_pending_request)) return reject_scan(__("Retry the original confirmation data or Cancel and reload to reconcile the run."));
			dialog.cfg_material_run_pending_request = args;dialog.cfg_material_run_submitting = true;
			refresh();
			try {
				const response = await frappe.call({method:"cfg_kanban.services.operation_material_runs.start_scanner_run",args,silent:true,freeze:true,freeze_message:__("Opening Material Run...")});
				dialog.hide();
				frappe.show_alert({message:response.message.already_open ? __("Material Run {0} was already open",[response.message.name]) : current.execution_status === "Ready" ? __("Material Run {0} prepared. Start Operation before physical work.",[response.message.name]) : __("Material Run {0} started; input certificates checked",[response.message.name]),indicator:"green"},7);
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			} catch (error) {
				// A normal rejected Frappe request rolls back. An uncertain network result
				// retains its exact token/payload until replay or Card reload reconciles it.
				if (error?.exc_type || error?.responseJSON?.exc_type) dialog.cfg_material_run_pending_request = null;
				dialog.cfg_material_scan_error = material_run_error_message(error);
				material_run_feedback(dialog, "error", __("Confirmation not completed"), dialog.cfg_material_scan_error);
				throw error;
			} finally { dialog.cfg_material_run_submitting = false; refresh(); focus(); }
		}});
        dialog.cfg_accept_number_scans = true;
        dialog.cfg_material_run_dialog = true;
		dialog.cfg_focus_scanner = focus;
		dialog.cfg_material_sources = {};
		dialog.cfg_material_draws = [];
		dialog.cfg_pending_material_qty = 0;
		dialog.cfg_material_run_submitting = false;
		dialog.cfg_require_prefixed_selection = true;
		dialog.cfg_material_run_generation = 0;
		const state_for = rule => dialog.cfg_material_sources[rule.rule_row] ||= {qty:0,scan_value:null,preview:null,validated:false,error:""};
        const data_values = () => {
            const schema = context()?.data_scan_schema;
            if (!schema) return null;
            const values = {...(dialog.cfg_run_data_values || {})};
            if (schema.boundary_field && Object.keys(values).length) {
                const boundary = dialog.get_value("output_serial_boundary");
                if (boundary !== null && boundary !== undefined && boundary !== "") values[schema.boundary_field] = boundary;
                else delete values[schema.boundary_field];
            }
            if (schema.expiry_field) {
                const date = dialog.get_value("printed_expiry");
                if (date) values[schema.expiry_field] = date;
                else delete values[schema.expiry_field];
            }
            return {schema_hash:schema.schema_hash,values};
        };
        const data_action = async action => {
            if (!context()?.data_scan_schema) return reject_scan(__("Enable Normal and CMD in this Card's Material Run Scan Commands settings, then reopen this form."));
            if (action === "clear") {
                dialog.cfg_run_data_values = {};
                await dialog.set_value("printed_expiry","");
                await dialog.set_value("output_serial_boundary","");
                dialog.cfg_capture_boundary = false;dialog.cfg_material_scan_error = "";
				material_run_feedback(dialog, "info", __("Bag data cleared"), __("Selected material sources are kept."));
                return;
            }
            if (action === "camera") return open_camera_scanner(value=>{
                if (!same_owner() || !dialog.$wrapper.is(":visible")) return scanner_command_message(__("Work context changed; reopen the camera."));
                return dialog.cfg_raw_scanner_handler(value);
            });
            frappe.show_alert({message:__("Scan the same CMD: bag data label used by Certification. Plain scans still follow the normal flow."),indicator:"green"});
			material_run_feedback(dialog, "info", __("Ready for bag label"), __("Normal scans and CMD data keep their existing flow."));
        };
        dialog.cfg_material_run_data_handler = action => enqueue(()=>data_action(action));
		const sync_draws = () => {
			dialog.cfg_material_draws = (context()?.material_rules || []).flatMap(rule => {
				const row = dialog.cfg_material_sources[rule.rule_row];
				return row?.validated && !row.error ? [{scan_value:row.scan_value,qty:row.qty,display_source_code:row.preview.physical_container_code || row.preview.source_visible_code,...row.preview}] : [];
			});
		};
		const validate_row = async (rule, row, supplied = null) => {
			const generation = dialog.cfg_material_run_generation;
			row.validated = false;row.error = "";sync_draws();refresh();
			if (!(row.qty > 0) || !row.scan_value) return;
			try {
				const preview = supplied && Number(supplied.qty) === row.qty ? supplied : (await frappe.call({method:"cfg_kanban.services.operation_material_runs.preview_material_draw",args:{execution_name:dialog.get_value("execution_name"),scan_value:row.scan_value,quantity:row.qty,operator_session_token:state.session_token},silent:true,freeze:true,freeze_message:__("Checking source material...")})).message;
				if (generation !== dialog.cfg_material_run_generation || !dialog.$wrapper.is(":visible") || !same_owner()) return;
				if (preview.rule_row !== rule.rule_row) reject_scan(__("The source item changed; scan its current tag again."));
				row.preview = preview;row.validated = true;dialog.cfg_material_scan_error = "";
				material_run_feedback(dialog, "success", __("Source and quantity checked"), `${rule.item_code} · ${row.qty} ${rule.stock_uom} · ${preview.physical_container_code || preview.source_visible_code || row.scan_value}`);
				if (preview.material_rotation?.rotation_override) frappe.show_alert({message:__("Using active full Work Order FEFO override {0}",[preview.material_rotation.rotation_override]),indicator:"orange"},8);
			} catch (error) { row.error = material_run_error_message(error);throw error; }
			finally { sync_draws(); }
		};
		const select_rule = rule_row => enqueue(async () => {
			const rule = (context()?.material_rules || []).find(row => row.rule_row === rule_row);
			if (!rule) return;
			dialog.cfg_active_material_rule = rule_row;lock();
			material_run_feedback(dialog, "info", __("Material selected"), rule.item_code);
			const row = state_for(rule);
			if (dialog.cfg_pending_material_qty > 0) {
				row.qty = dialog.cfg_pending_material_qty;dialog.cfg_pending_material_qty = 0;
				await validate_row(rule,row);
			}
			await dialog.set_value("material_quantity",row.qty || 0);refresh();focus();
		});
		dialog.cfg_select_material_rule = select_rule;
		dialog.cfg_material_page_handler = value => {
			const count = (context()?.material_rules || []).length;
			dialog.cfg_material_page = Math.max(0,Math.min(Math.max(0,Math.ceil(count/10)-1),(dialog.cfg_material_page || 0)+(value.toUpperCase().includes(":NEXT_") ? 1 : -1)));refresh();focus();
		};
		const load_context = async name => {
			dialog.cfg_material_run_generation++;
			dialog.cfg_material_run_event_token = frappe.utils.get_random(24);
			dialog.cfg_material_run_pending_request = null;
			dialog.cfg_material_sources = {};dialog.cfg_material_draws = [];dialog.cfg_pending_material_qty = 0;
			dialog.cfg_hopper_scan = null;dialog.cfg_hopper_preview = null;dialog.cfg_hopper_error = "";dialog.cfg_active_material_rule = null;
			dialog.cfg_material_scan_error = "";dialog.cfg_capture_boundary = false;dialog.cfg_selection_locked = false;dialog.cfg_material_page = 0;
			dialog.cfg_run_data_values = {};
			material_run_feedback(dialog, "info", __("Ready to scan"), contexts[name]?.operation || __("Select the exact operation."));
			await dialog.set_value("output_serial_boundary","");await dialog.set_value("material_quantity",0);
            await dialog.set_value("printed_expiry","");
            dialog.set_df_property("printed_expiry","hidden",!contexts[name]?.data_scan_schema?.expiry_field);
            for (const field of ["scan_run_data","clear_run_data","camera_run_data"]) dialog.set_df_property(field,"hidden",!contexts[name]?.data_scan_schema);
			dialog.set_df_property("execution_name","read_only",candidates.length === 1);
			dialog.cfg_numbered_selection_handler = index => {
				const rule = (contexts[name]?.material_rules || [])[(dialog.cfg_material_page || 0)*10+index];
				if (index < 0 || index > 9 || !rule) return frappe.show_alert({message:__("That material choice is not available."),indicator:"orange"});
				select_rule(rule.rule_row);
			};
            if(state.context?.master?.resource_control){
                const response=await frappe.call({method:'cfg_kanban.services.production_resources.eligible_resources',args:{execution_name:name,operator_session_token:state.session_token}});
                contexts[name].resources=response.message||[];
            }
			dialog.set_df_property("output_serial_boundary","hidden",contexts[name]?.boundary_mode === "None" && !contexts[name]?.boundary_required);
            dialog.set_df_property("scan_boundary_next","hidden",contexts[name]?.boundary_mode === "None" && !contexts[name]?.boundary_required);
			refresh();
		};
		dialog.cfg_selection_changed = load_context;
		dialog.cfg_quantity_handler = (qty, additive = false) => enqueue(async () => {
			const current = context();if (!current || current.open_run) return;
			qty = Number(qty);if (!Number.isFinite(qty) || qty < 0) return reject_scan(__("Scan a finite positive material quantity."));
			const rule = (current.material_rules || []).find(row => row.rule_row === dialog.cfg_active_material_rule);
			lock();dialog.cfg_material_scan_error = "";
			if (rule) {
				const row = state_for(rule);row.qty = additive ? Number(row.qty || 0)+qty : qty;
				await dialog.set_value("material_quantity",row.qty);
				await validate_row(rule,row);
				if (row.validated) dialog.cfg_active_material_rule = null;
				else material_run_feedback(dialog, "success", __("Quantity captured"), `${rule.item_code} · ${row.qty} ${rule.stock_uom}`);
			} else {
				dialog.cfg_pending_material_qty = additive ? Number(dialog.cfg_pending_material_qty || 0)+qty : qty;
				await dialog.set_value("material_quantity",dialog.cfg_pending_material_qty);
				material_run_feedback(dialog, "success", __("Quantity captured"), String(dialog.cfg_pending_material_qty));
			}
		});
		dialog.cfg_boundary_capture_handler = () => {
			if (!editable() || !context()) return;
			if (context().boundary_mode === "None" && !context().boundary_required) return frappe.show_alert({message:__("This operation does not require a new output boundary."),indicator:"orange"});
			dialog.cfg_capture_boundary = true;refresh();focus();
		};
		dialog.cfg_raw_scanner_handler = raw => enqueue(async () => {
			const current = context();if (!current) return frappe.show_alert({message:__("Select the exact operation first."),indicator:"orange"});
			if (current.open_run) return frappe.show_alert({message:__("Material Run {0} is already open. Scan Cancel to return.",[current.open_run.name]),indicator:"blue"});
			const value = String(raw || "").trim();if (!value) return;
            const data_command = {"CFG:CMD:MATERIAL_RUN_DATA":"scan","CFG:CMD:MATERIAL_RUN_DATA_CLEAR":"clear","CFG:CMD:MATERIAL_RUN_DATA_CAMERA":"camera"}[value.toUpperCase()];
            if (data_command) return data_action(data_command);
			if (value.toUpperCase() === "CFG:CMD:MATERIAL_RUN_BOUNDARY") return dialog.cfg_boundary_capture_handler();
			if (/^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.test(value)) return dialog.cfg_material_page_handler(value);
            const number = window.CFGNumberInput.parse(value);

			const generation = dialog.cfg_material_run_generation, quantity_before = dialog.get_value("material_quantity");
			const classified = (await frappe.call({method:"cfg_kanban.services.operation_material_runs.identify_material_run_scan",args:{execution_name:dialog.get_value("execution_name"),scan_value:value,quantity:Number(dialog.cfg_pending_material_qty || 0),capture_boundary:dialog.cfg_capture_boundary ? 1 : 0,operator_session_token:owner_session,
                ...(/^CMD:/i.test(value) ? {kanban_card:owner_card,staged_data:JSON.stringify(data_values() || {})} : {})},silent:true,freeze:true,freeze_message:__("Checking scanned identity...")})).message;
			if (generation !== dialog.cfg_material_run_generation || !dialog.$wrapper.is(":visible") || !same_owner()) return;
            if (classified.scan_type === "Data") {
                if (!current.data_scan_schema || classified.schema_hash !== current.data_scan_schema.schema_hash) return reject_scan(__("The Card's CMD settings changed; reopen this form and rescan."));
                const updates = {};
                if (classified.boundary !== null && classified.boundary !== undefined) updates.output_serial_boundary = classified.boundary;
                if (classified.printed_expiry) updates.printed_expiry = classified.printed_expiry;
                await dialog.set_values(updates);
                dialog.cfg_run_data_values = classified.values;dialog.cfg_capture_boundary = false;
				material_run_feedback(dialog, "success", __("Bag label captured"), [classified.boundary, classified.printed_expiry].filter(value=>value!==null && value!==undefined && value!=="").join(" · "));
                frappe.show_alert({message:__("Bag label data filled. Review boundary and expiry, scan the actual material source, then Confirm."),indicator:"green"});
			} else if (classified.scan_type === "Boundary") {
                if (current.boundary_mode === "None" && !current.boundary_required) return reject_scan(__("This operation is not configured to capture an output boundary."));
                if (value.startsWith("+") && !number) return reject_scan(__("Scan a valid +number, such as +5."));
				if (dialog.get_value("output_serial_boundary") && !dialog.cfg_capture_boundary && !number) return reject_scan(__("The output boundary is already set. Use Scan Output Boundary Next to replace it."));
                let boundary = classified.boundary;
                if (number) {
                    try { boundary = window.CFGNumberInput.apply(dialog.get_value("output_serial_boundary"), value); }
                    catch (error) { return reject_scan(__(error.message)); }
                }
                lock();
				await dialog.set_value("output_serial_boundary",boundary);dialog.cfg_capture_boundary = false;
				material_run_feedback(dialog, "success", __("Output boundary captured"), String(boundary));
			} else if (classified.scan_type === "Hopper") {
				const before = dialog.cfg_hopper_preview, after = classified.preview;
				if (dialog.cfg_hopper_scan && ((before?.handling_unit && after.handling_unit && before.handling_unit !== after.handling_unit) || (dialog.cfg_hopper_scan !== value && !(before?.handling_unit && before.handling_unit === after.handling_unit)) || (before?.hopper_fill && after.hopper_fill && before.hopper_fill !== after.hopper_fill))) {
					dialog.cfg_hopper_error = __("This run already has a different Hopper or fill. Cancel and rescan before changing it.");
					return reject_scan(dialog.cfg_hopper_error);
				}
				dialog.cfg_hopper_scan = value;dialog.cfg_hopper_preview = after;dialog.cfg_hopper_error = "";
				material_run_feedback(dialog, "success", __("Hopper checked"), after.visible_code || value);
			} else if (classified.scan_type === "Material") {
				const preview = classified.preview;
				const rule = (current.material_rules || []).find(row => row.rule_row === preview.rule_row);
				if (!rule) return reject_scan(__("The scanned item does not match this operation's configured materials."));
				const row = state_for(rule);
				if (row.scan_value && ((row.preview?.source_handling_unit && preview.source_handling_unit && row.preview.source_handling_unit !== preview.source_handling_unit) || (row.scan_value !== value && !(row.preview?.source_handling_unit && row.preview.source_handling_unit === preview.source_handling_unit)))) return reject_scan(__("This item already has a different source in this Material Run. Cancel and rescan to replace it before confirmation; use the next Material Run when the physical source changes."));
				row.scan_value = value;row.preview = preview;row.error = "";
				if (dialog.cfg_pending_material_qty > 0) {row.qty = dialog.cfg_pending_material_qty;dialog.cfg_pending_material_qty = 0;}
				dialog.cfg_active_material_rule = rule.rule_row;
				await validate_row(rule,row,preview);
				if (row.validated) dialog.cfg_active_material_rule = null;
				else material_run_feedback(dialog, "success", __("Source captured"), `${rule.item_code} · ${preview.physical_container_code || preview.source_visible_code || value}`);
				if (dialog.get_value("material_quantity") === quantity_before) await dialog.set_value("material_quantity",row.qty || 0);
			} else return reject_scan(__("The scanned identity could not be matched safely."));
			lock();dialog.cfg_material_scan_error = "";
			if (String(dialog.get_value("material_source_scan") || "").trim() === value) await dialog.set_value("material_source_scan","");
		});
		dialog.show();
		dialog.cfg_material_run_coach = mount_material_run_coach(dialog, same_owner);
		dialog.get_field("output_serial_boundary").$input.on("change.cfg_run_boundary",()=>{if(!editable())return;lock();dialog.cfg_material_scan_error="";material_run_feedback(dialog,"info",__("Output boundary entered"),dialog.get_value("output_serial_boundary"));refresh();});
        dialog.get_field("printed_expiry").$wrapper.on("change.cfg_run_data","input",()=>{if(!editable())return;lock();dialog.cfg_material_scan_error="";material_run_feedback(dialog,"info",__("Expiry entered"),dialog.get_value("printed_expiry"));refresh();});
		if (candidates.length > 1) dialog.get_field("execution_name").$input.on("change.cfg_material_run",()=>{if(!dialog.cfg_selection_locked)load_context(dialog.get_value("execution_name"));});
		bind_confirmation_scanner(dialog,true,values,"execution_name");
		const previous_hide = dialog.onhide;
		dialog.onhide = () => { dialog.cfg_material_run_coach?.destroy();if (previous_hide) previous_hide(); };
		if (candidates.length === 1) {await load_context(values[0]);if(selectedResource)await dialog.cfg_raw_scanner_handler(selectedResource);}
		else { dialog.get_field("material_run_guide").$wrapper.html(`<div class="alert alert-info">${__("Select the exact operation using CFG:SELECT:1 through CFG:SELECT:10.")}<br>${options.map(frappe.utils.escape_html).join("<br>")}</div>`);refresh(); }
		focus();
	}

	function material_run_feedback(dialog, tone, title, detail = "") {
		dialog.cfg_material_run_feedback = {tone, title, detail: String(detail || "")};
	}

	function material_run_coach_state(dialog, context) {
		const feedback = dialog.cfg_material_run_feedback || {tone:"info",title:__("Ready to scan"),detail:""};
		let next = {kind:"choice",title:__("Select operation"),detail:__("Scan a numbered Select label.")};
		if (!context) return {feedback,next,ready:false};
		const status = material_run_readiness(dialog, context), rules = context.material_rules || [];
		const active = rules.find(rule=>rule.rule_row === dialog.cfg_active_material_rule);
		const active_source = active && dialog.cfg_material_sources?.[active.rule_row];
		const row = status.rows.find(item=>!item.ready);
		const pending_rule = row?.rule_row && rules.find(rule=>rule.rule_row === row.rule_row);
		const quantity_next = rule => ({kind:"quantity",title:__("Scan material quantity"),detail:`${rule.item_code} · ${rule.stock_uom}`});
		const source_next = rule => ({kind:"tag",title:__("Scan source tag"),detail:rule ? `${rule.item_code} · ${rule.stock_uom}` : __("The source Item identifies its material row.")});
		if (context.open_run) next = {kind:"cancel",title:__("Scan Cancel to return"),detail:context.open_run.name || ""};
		else if (dialog.cfg_material_run_pending_request) next = {kind:"confirm",title:__("Retry original Confirm"),detail:__("Keep the original data until its outcome is reconciled.")};
		else if (dialog.cfg_capture_boundary) next = {kind:"boundary",title:__("Scan output boundary"),detail:__("Plain number sets; +number adds.")};
		else if (active) next = !active_source?.validated && Number(active_source?.qty || 0) > 0 ? source_next(active) : quantity_next(active);
		else if (dialog.cfg_pending_material_qty > 0) next = source_next(null);
		else if (row?.kind === "boundary") next = {kind:"boundary",title:__("Scan output boundary"),detail:__("A configured CMD bag label can fill its mapped fields.")};
		else if (row?.kind === "hopper") next = {kind:"hopper",title:context.hopper_mode === "Fill Hopper" ? __("Scan destination Hopper") : __("Scan source Hopper"),detail:row.label};
		else if (pending_rule) {
			const source = dialog.cfg_material_sources?.[pending_rule.rule_row];
			next = Number(source?.qty || 0) > 0 ? source_next(pending_rule) : quantity_next(pending_rule);
		} else next = {kind:"confirm",title:__("Scan Confirm"),detail:__("Final stock, FEFO and certificate checks still apply.")};
		if (dialog.cfg_material_run_checking || dialog.cfg_material_run_submitting) return {
			feedback:{tone:"checking",title:__("Checking scanned evidence"),detail:__("Wait for the validation result.")},
			next:{kind:"wait",title:__("Wait for check"),detail:context.operation || ""},ready:false};
		return {feedback,next,ready:status.ready};
	}

	function mount_material_run_coach(dialog, same_owner) {
		const modal = dialog.$wrapper?.[0] || dialog.$wrapper?.get?.(0);
		const content = modal?.querySelector?.(".modal-content"), body = modal?.querySelector?.(".modal-body");
		const footer = modal?.querySelector?.(".modal-footer"), scanner = dialog.get_field("scanner_command");
		const dock = scanner?.$wrapper?.[0], input = scanner?.$input?.[0];
		if (!content || !body || !footer || !dock || !input) return null;
		const doc = modal.ownerDocument, coach = doc.createElement("div");
		coach.className = "cfg-material-run-coach";
		coach.innerHTML = `<section class="cfg-run-coach-result" role="status" aria-live="polite" aria-atomic="true">
			<span class="cfg-run-coach-mark" aria-hidden="true"></span><div><small></small><strong></strong><p></p></div>
			</section><section class="cfg-run-coach-next" aria-live="polite" aria-atomic="true">
			<span class="cfg-run-coach-icon" aria-hidden="true"></span><div><small></small><strong></strong><p></p></div></section>`;
		coach.querySelector(".cfg-run-coach-result small").textContent = __("Latest validation result");
		coach.querySelector(".cfg-run-coach-next small").textContent = __("Next action");
		content.insertBefore(coach, body);
		const heading = doc.createElement("p");heading.className = "cfg-run-coach-details-heading";
		heading.textContent = __("Full details — scroll below, or scan Scroll Down / Up / Top / Bottom. All fields remain expanded.");
		body.prepend(heading);
		if (scanner.df.description) {
			const instructions = doc.createElement("p");instructions.className = "text-muted small";
			instructions.textContent = scanner.df.description;body.append(instructions);
		}
		dock.classList.add("cfg-run-coach-scanner");footer.prepend(dock);
		modal.classList.add("cfg-material-run-coach-modal");
		const icons = {
			choice:'<path d="M7 8h10M7 16h10M7 24h10M24 7v18M21 10l3-3 3 3"/>',
			quantity:'<path d="M4 5h10v10H4zM19 5h10v10H19zM11 20h10v10H11z"/>',
			tag:'<path d="M3 4h13l15 15-12 12L3 15Z"/><circle cx="10" cy="11" r="2"/><path d="m17 16 6 6m-9-3 6 6"/>',
			boundary:'<path d="M4 8h25v17H4zM9 8v6M15 8v9M21 8v6M26 8v9"/>',
			hopper:'<path d="M4 5h26L20 20v9h-6v-9ZM8 11h18"/>',
			confirm:'<path d="m5 16 8 8L29 7"/>',
			wait:'<circle cx="17" cy="17" r="13"/><path d="M17 8v10l7 4"/>',
			cancel:'<path d="m7 7 20 20M27 7 7 27"/>'};
		let alive = true, signature = "";
		const topmost = () => Array.from(doc.querySelectorAll(".modal")).filter(element=>element.getClientRects().length).at(-1);
		const focus = () => {
			if (!alive || !same_owner() || !modal.getClientRects().length || (topmost() && topmost() !== modal)) return;
			const scroll = [body, modal, doc.scrollingElement].filter(Boolean).map(element=>[element,element.scrollTop,element.scrollLeft]);
			try { input.focus({preventScroll:true}); } catch (_) { input.focus(); }
			for (const [element,top,left] of scroll) {element.scrollTop=top;element.scrollLeft=left;}
		};
		const scroll = direction => {
			if (!alive || !same_owner() || !modal.getClientRects().length || (topmost() && topmost() !== modal)) return;
			const amount = Math.max(64, Math.floor(body.clientHeight * .75));
			const top = direction === "top" ? 0 : direction === "bottom" ? body.scrollHeight : body.scrollTop + (direction === "up" ? -amount : amount);
			body.scrollTop = Math.max(0, Math.min(body.scrollHeight - body.clientHeight, top));focus();
		};
		dialog.cfg_material_run_scroll = scroll;
		return {focus,scroll,render(view) {
			if (!alive || signature === JSON.stringify(view)) return;
			signature = JSON.stringify(view);
			const result = coach.querySelector(".cfg-run-coach-result"), next = coach.querySelector(".cfg-run-coach-next");
			result.dataset.tone = view.feedback.tone;
			result.querySelector(".cfg-run-coach-mark").textContent = {success:"✓",error:"×",checking:"◷",info:"○"}[view.feedback.tone] || "○";
			result.querySelector("strong").textContent = view.feedback.title;
			result.querySelector("p").textContent = view.feedback.detail;
			next.querySelector("strong").textContent = view.next.title;next.querySelector("p").textContent = view.next.detail;
			next.querySelector(".cfg-run-coach-icon").innerHTML = `<svg viewBox="0 0 34 34" aria-hidden="true">${icons[view.next.kind] || icons.tag}</svg>`;
			next.dataset.ready = String(view.ready);
		},destroy() {alive=false;dialog.cfg_material_run_scroll=null;}};
	}

	function material_run_error_message(error) {
		const encoded = error?._server_messages || error?.responseJSON?._server_messages;
		try {
			const entries = typeof encoded === "string" ? JSON.parse(encoded) : encoded;
			if (Array.isArray(entries)) {
				const messages = entries.map(entry => typeof entry === "string" ? JSON.parse(entry) : entry).map(entry => entry?.message).filter(Boolean);
				if (messages.length) return messages.join(" · ").replace(/<[^>]*>/g, "");
			}
		} catch (_error) { /* Use the safe readable fallback below. */ }
		return String(error?.message || __("Validation failed. Review the source, quantity and configuration message."));
	}

	function material_run_readiness(dialog, context) {
		const rows = [], boundary = String(dialog.get_value("output_serial_boundary") || "").trim();
		const boundary_valid = !!boundary && boundary.length <= 140 && !/[\x00-\x1f\x7f]/.test(boundary);
		if (context.boundary_required || boundary || dialog.cfg_capture_boundary) rows.push({kind:"boundary",label:__("New output boundary"),ready:boundary_valid && !dialog.cfg_capture_boundary,detail:boundary_valid ? boundary : __("Awaiting this operation's new output boundary")});
		const mode = context.hopper_mode || "None", hopper = dialog.cfg_hopper_preview;
		if (mode !== "None") {
			const quantity = hopper ? Number(hopper.run_qty ?? Math.min(Number(hopper.available_qty || 0),Number(hopper.loaded_qty || 0))) : 0;
			rows.push({kind:"hopper",label:mode === "Fill Hopper" ? __("Destination Hopper") : `${hopper?.item_code || context.output_item_code || __("Previous operation product")} · ${__("Hopper input")}`,
				ready:!!dialog.cfg_hopper_scan && !!hopper && !dialog.cfg_hopper_error && !hopper.allocation_block_reason && (mode === "Fill Hopper" || quantity > 0.000001),
				detail:hopper ? mode === "Fill Hopper" ? `${hopper.visible_code} · ${__("Empty; ready to receive output")}` : `${quantity} ${hopper.stock_uom} · ${hopper.visible_code} · ${__("Loaded")}: ${hopper.loaded_qty} · ${__("Available")}: ${hopper.available_qty}${hopper.source_boundary ? " · " + __("Source boundary") + ": " + hopper.source_boundary : ""}` : __("Awaiting the configured physical Hopper scan")});
			if (mode === "Consume Hopper" && hopper?.allocation_remaining_qty != null) {
				rows[rows.length-1].detail += ` · ${__("Card target")}: ${hopper.allocation_target_qty} · ${__("Processed")}: ${hopper.allocation_processed_qty} · ${__("Allocation remaining")}: ${hopper.allocation_remaining_qty}`;
				if (hopper.allocation_block_reason) rows[rows.length-1].detail += " · " + __(hopper.allocation_block_reason);
			}
			if (dialog.cfg_hopper_error) rows[rows.length-1].detail += " · " + dialog.cfg_hopper_error;
		}
		for (const rule of context.material_rules || []) {
			const source = dialog.cfg_material_sources?.[rule.rule_row], carry = Number(rule.carry_forward_qty || 0);
			const ready = source ? !!source.validated && !source.error : carry > 0;
			const detail = source ? `${source.qty > 0 ? source.qty : __("Quantity needed")} ${rule.stock_uom} · ${source.preview?.physical_container_code || source.preview?.source_visible_code || __("Source tag needed")}${source.preview?.expiry_date ? " · " + __("Expiry") + ": " + source.preview.expiry_date : ""}${source.error ? " · " + source.error : ""}` : carry > 0 ? `${carry} ${rule.stock_uom} · ${__("Existing source reservation / carry-forward")}` : `${__("Quantity needed")} · ${__("Physical source tag needed")} (${rule.stock_uom})`;
			rows.push({kind:"material",rule_row:rule.rule_row,label:rule.item_code,ready,detail});
		}
		return {rows,ready:rows.every(row=>row.ready) && !dialog.cfg_material_scan_error && !(dialog.cfg_pending_material_qty > 0) && !dialog.cfg_capture_boundary};
	}

	function refresh_material_run_guide(dialog, context, options) {
		dialog.cfg_material_run_coach?.render(material_run_coach_state(dialog, context));
		if (!context) return;
		const e=frappe.utils.escape_html, status=material_run_readiness(dialog,context), rules=context.material_rules || [];
		for (const name of ["output_serial_boundary","printed_expiry","material_quantity","material_source_scan"]) {
			const frozen = !!dialog.cfg_material_run_pending_request;
			if (!!dialog.get_field(name).df?.read_only !== frozen) dialog.set_df_property(name,"read_only",frozen);
		}
		const next=status.rows.find(row=>!row.ready);
        const schema=context.data_scan_schema;
        const data={...(dialog.cfg_run_data_values || {})};
        if(schema?.expiry_field && dialog.get_value("printed_expiry"))data[schema.expiry_field]=dialog.get_value("printed_expiry");
        if(schema?.boundary_field && data[schema.boundary_field] != null)data[schema.boundary_field]=dialog.get_value("output_serial_boundary");
        dialog.get_field("material_run_data_review")?.$wrapper.html(schema ? `<div class="alert alert-info"><strong>${__("Card scan commands: Normal and CMD")}</strong><br>${__("CMD: fills the configured label fields; other scans follow the standard flow. Label data does not replace source-tag or certificate validation.")}<br>${schema.fields.filter(field=>data[field.field_key] !== undefined).map(field=>`${e(field.label)}: <strong>${e(String(data[field.field_key]))}</strong>`).join("<br>")}</div>` : "");
		let instruction = context.open_run ? __("Material Run {0} is already prepared/open. Cancel to return.",[context.open_run.name]) : dialog.cfg_capture_boundary ? __("Scan the new output boundary next.") : next ? `${next.label}: ${next.detail}` : __("Scan Confirm to open the run, or Cancel to leave without recording.");
		if (!dialog.cfg_hopper_scan && context.hopper_mode === "Fill Hopper") instruction += " " + __("Scan an empty production Hopper");
		const page=dialog.cfg_material_page || 0;
		dialog.get_field("material_run_guide").$wrapper.html(`<div class="alert alert-info"><strong>${__("High-frequency Material Run")}</strong><br>${e(instruction)}<br><small>${__("Follow the listed order, or scan a known source out of order. Its Item identifies the row. Green means ready for final validation; Confirm rechecks source identity, quantities, FEFO and certificates. Start Operation is still required before physical work.")}</small>${rules.length ? `<br><small>${__("Material choices")}: ${page+1}/${Math.max(1,Math.ceil(rules.length/10))} · CFG:SELECT:n · CFG:CMD:NEXT_MATERIALS / CFG:CMD:PREVIOUS_MATERIALS</small>` : ""}${context.material_rotation_override ? `<br>${e(__("Full Work Order FEFO override active"))}: ${e(context.material_rotation_override.reason)}` : ""}</div>`);
		const summary=dialog.get_field("material_draw_summary");
		summary.$wrapper.html(`<div class="cfg-material-run-checklist"><strong>${__("Ready to confirm")} · ${status.ready ? __("Ready") : __("Waiting")}</strong>${status.rows.map((row,index)=>{
			const material_index=rules.findIndex(rule=>rule.rule_row===row.rule_row), choice=material_index-page*10;
			return `<div class="alert ${row.ready ? "alert-success" : "alert-danger"} mt-2 mb-2" data-cfg-run-step="${e(row.kind)}" ${row.rule_row ? `data-cfg-rule="${e(row.rule_row)}"` : ""}><strong>${index+1}. ${e(row.label)} · ${row.ready ? __("Ready") : __("Waiting / check")}</strong><br>${e(row.detail)}${row.rule_row ? `<br><button type="button" class="btn btn-default btn-xs cfg-run-select-material" data-rule="${e(row.rule_row)}">${__("Select material")}${choice >= 0 && choice < 10 ? ` · CFG:SELECT:${choice+1}` : ""}</button>` : ""}</div>`;
		}).join("")}${dialog.cfg_pending_material_qty > 0 ? `<div class="alert alert-warning">${__("Quantity awaiting a physical source")}: ${e(String(dialog.cfg_pending_material_qty))}</div>` : ""}${dialog.cfg_material_scan_error ? `<div class="alert alert-danger">${e(dialog.cfg_material_scan_error)}</div>` : ""}</div>`);
        if(context.resources){
            const choices=$('<div class="alert alert-info cfg-resource-choices"></div>').appendTo(summary.$wrapper);
            $('<strong></strong>').text(__('Eligible production resources (physical QR or explicit touch choice; final confirmation rechecks gates)')).appendTo(choices);
            if(!context.resources.length)$('<p></p>').text(__('No eligible resource is available. Review QC, holds and empty/cleaning gates.')).appendTo(choices);
            for(const resource of context.resources)$('<button type="button" class="btn btn-default m-1"></button>').text(resource.resource_name+' · '+resource.remaining_qty+' '+resource.stock_uom).appendTo(choices).on('click',()=>dialog.cfg_raw_scanner_handler(resource.qr_payload));
        }
		if (summary.$wrapper.find) summary.$wrapper.find(".cfg-run-select-material").on("click",event=>dialog.cfg_select_material_rule(event.currentTarget.dataset.rule));
	}

	function material_run_boundary_command() {
		const dialog=state.active_command_dialog;
		if (dialog?.$wrapper?.is(":visible") && dialog.cfg_boundary_capture_handler) return dialog.cfg_boundary_capture_handler();
		return scanner_command_message(__("Open Start Material Run before scanning its output boundary command."));
	}

    function material_run_data_command(action) {
        const dialog=state.active_command_dialog;
        if (dialog?.cfg_material_run_dialog && dialog.$wrapper?.is(":visible")) return dialog.cfg_material_run_data_handler(action);
        return scanner_command_message(__("Open Start Material Run first. Its Card must have Material Run Scan Commands set to Normal and CMD."));
    }

	function cancel_open_material_run(preferred_execution = null) {
		const available = material_run_candidates().filter((row) => row.material_run?.status === "Open");
		const candidates = preferred_execution
			? available.filter((row) => row.name === preferred_execution)
			: available;
		if (!candidates.length) {
			return scanner_command_message(__("No open Material Run is available to cancel on this Card."));
		}
		if (candidates.length > 10) {
			return scanner_command_message(__("More than ten Material Runs are open. Open the exact Process or Station Card first."));
		}
		const values = candidates.map((row) => row.name);
		const options = candidates.map((row, index) =>
			`${index + 1}. ${row.operation || __("Operation")} · ${row.material_run.name} · ${row.job_card || "-"}`);
		const dialog = new frappe.ui.Dialog({
			title: __("Cancel Open Material Run"),
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-warning">
					<strong>${__("Started by mistake only")}</strong><br>
					${candidates.length > 1 ? `${__("Select the exact run")}:<br>${options.map((row) => frappe.utils.escape_html(row)).join("<br>")}<br>` : ""}
					${__("This is allowed before progress is posted. Any staged operational material reservations are released but retained as Cancelled audit rows. Scan Confirm to cancel, or Cancel to leave it open.")}
				</div>` },
				{ fieldname: "execution_name", label: __("Operation Context"), fieldtype: "Select",
					options: values.join("\n"), default: values[0], read_only: candidates.length === 1 },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data" },
			],
			primary_action_label: __("Cancel Material Run"),
			primary_action: async (form_values) => {
				if (dialog.cfg_material_run_cancelling) return;
				dialog.cfg_material_run_cancelling = true;
				try {
					const response = await frappe.call({
						method: "cfg_kanban.services.operation_material_runs.cancel_scanner_run",
						args: {
							execution_name: form_values.execution_name,
							event_token: dialog.cfg_material_run_cancel_token,
							operator_session_token: state.session_token,
						},
						freeze: true,
						freeze_message: __("Cancelling Material Run..."),
					});
					dialog.hide();
					frappe.show_alert({
						message: response.message.cancelled
							? __("Material Run {0} cancelled", [response.message.name])
							: __("The Material Run was already closed"),
						indicator: response.message.cancelled ? "green" : "blue",
					}, 7);
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} finally {
					if (dialog.$wrapper.is(":visible")) {
						dialog.cfg_material_run_cancelling = false;
						window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
					}
				}
			},
		});
		dialog.cfg_material_run_cancel_token = frappe.utils.get_random(24);
		dialog.cfg_material_run_cancelling = false;
		dialog.cfg_require_prefixed_selection = true;
		dialog.show();
		bind_confirmation_scanner(dialog, true, values, "execution_name");
	}

	function pphu_event_configuration(event_type) {
		return {
			"PPHU Hopper Boundary": {
				title: __("Set / Change PPHU Hopper"),
				requires_identity: true,
				identity_label: __("Scanned Hopper"),
				identity_instruction: __("Scan the active Handling Unit configured as type Hopper."),
			},
			"PPHU Material Batch Boundary": {
				title: __("Record PPHU Material Batch Change"),
				requires_identity: true,
				identity_label: __("Scanned Material Tag"),
				identity_instruction: __("Scan the active material Stock Tag carrying the new Item and Batch."),
			},
			"PPHU Output Serial Start": {
				title: __("Set PPHU Output Serial Start"),
				requires_identity: false,
				identity_label: __("Physical Identity"),
				identity_instruction: "",
			},
		}[event_type];
	}

	function pphu_execution_candidates() {
		return (state.context?.executions || []).filter((row) =>
			["Ready", "In Progress", "Paused"].includes(row.status));
	}

	function open_pphu_event_dialog(event_type) {
		const config = pphu_event_configuration(event_type);
		const cycle = state.context?.cycle;
		const card = state.context?.card;
		if (!config || !cycle || !card) {
			frappe.msgprint({ title: __("PPHU Event Not Available"),
				message: __("Scan an active production Card before recording a PPHU event."),
				indicator: "orange" });
			return restore_scanner_focus();
		}
		if (!state.operator?.permissions?.report_progress) {
			frappe.msgprint({ title: __("Not Permitted"),
				message: __("This operator cannot record production progress or PPHU trace events."),
				indicator: "red" });
			return restore_scanner_focus();
		}
		const candidates = pphu_execution_candidates();
		if (!candidates.length) {
			frappe.msgprint({ title: __("No Active Operation"),
				message: __("Start or select an active operation before recording this boundary."),
				indicator: "orange" });
			return restore_scanner_focus();
		}
		if (candidates.length > 10) {
			frappe.msgprint({ title: __("Supervisor Selection Required"),
				message: __("More than ten operations are eligible. Open the exact operation Card first."),
				indicator: "orange" });
			return restore_scanner_focus();
		}

		const values = candidates.map((row) => row.name);
		const options = candidates.map((row, index) =>
			`${index + 1}. ${row.operation || __("Operation")} · ${row.workstation || "-"} · ${row.job_card || "-"}`);
		const dialog = new frappe.ui.Dialog({
			title: config.title,
			fields: [
				{ fieldname: "pphu_guide", fieldtype: "HTML" },
				{ fieldname: "execution_name", label: __("Operation Context"), fieldtype: "Select",
					options: values.join("\n"), default: values[0], read_only: candidates.length === 1 },
				{ fieldname: "identity_display", label: config.identity_label, fieldtype: "Data",
					read_only: 1, hidden: !config.requires_identity },
				{ fieldname: "output_serial_boundary", label: __("First Affected Output Serial"),
					fieldtype: "Data", read_only: 1 },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data",
					description: __("Use only the fixed scanner: numbered selection, identity, output serial, then Confirm or Cancel.") },
			],
			primary_action_label: __("Record PPHU Boundary"),
			primary_action: async (values_) => {
				if (dialog.cfg_pphu_submitting) return;
				if (config.requires_identity && !dialog.cfg_pphu_identity_scan) {
					frappe.show_alert({ message: config.identity_instruction, indicator: "orange" });
					return dialog.get_field("scanner_command").set_focus();
				}
				if (!values_.output_serial_boundary) {
					frappe.show_alert({ message: __("Scan the first output serial affected by this event."), indicator: "orange" });
					return dialog.get_field("scanner_command").set_focus();
				}
				dialog.cfg_pphu_submitting = true;
				try {
					const response = await frappe.call({
						method: "cfg_kanban.services.pphu_events.record_scanner_event",
						args: {
							event_type, card_name: card.name, execution_name: values_.execution_name,
							handling_unit_scan: dialog.cfg_pphu_identity_scan,
							output_serial_boundary: values_.output_serial_boundary,
							event_token: dialog.cfg_pphu_event_token,
							operator_session_token: state.session_token,
						},
						freeze: true, freeze_message: __("Recording PPHU trace boundary..."),
					});
					dialog.hide();
					frappe.show_alert({ message: __("PPHU event {0} recorded", [response.message.name]), indicator: "green" }, 7);
					await load_card(card.qr_code || card.card_number);
				} finally {
					if (dialog.$wrapper.is(":visible")) {
						dialog.cfg_pphu_submitting = false;
						window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 100);
					}
				}
			},
		});
		dialog.cfg_pphu_event_token = frappe.utils.get_random(24);
		dialog.cfg_pphu_submitting = false;
		dialog.cfg_require_prefixed_selection = true;
		dialog.cfg_scanner_selection_values = values;
		dialog.cfg_scanner_selection_field = "execution_name";
		dialog.cfg_selection_changed = async () => {
			dialog.cfg_pphu_identity_scan = null;
			dialog.cfg_pphu_event_token = frappe.utils.get_random(24);
			await dialog.set_value("identity_display", "");
			await dialog.set_value("output_serial_boundary", "");
			refresh_pphu_guide(dialog, config, candidates, options);
		};
		dialog.cfg_raw_scanner_handler = async (raw_value) => {
			if (config.requires_identity && !dialog.cfg_pphu_identity_scan) {
				try {
					const execution_name = dialog.get_value("execution_name");
					const response = await frappe.call({
						method: "cfg_kanban.services.pphu_events.preview_scanned_identity",
						args: {
							event_type, scan_value: raw_value, card_name: card.name, execution_name,
							operator_session_token: state.session_token,
						},
						freeze: true, freeze_message: __("Validating physical identity..."),
					});
					dialog.cfg_pphu_identity_scan = raw_value;
					await dialog.set_value("identity_display", response.message.visible_code);
					dialog.cfg_selection_locked = true;
					dialog.set_df_property("execution_name", "read_only", 1);
					refresh_pphu_guide(dialog, config, candidates, options);
					frappe.show_alert({ message: __("Identity accepted. Scan the first affected output serial."), indicator: "green" });
					return;
				} finally {
					if (dialog.$wrapper.is(":visible")) {
						window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 100);
					}
				}
			}
			if (!dialog.get_value("output_serial_boundary")) {
				await dialog.set_value("output_serial_boundary", raw_value);
				dialog.cfg_selection_locked = true;
				dialog.set_df_property("execution_name", "read_only", 1);
				refresh_pphu_guide(dialog, config, candidates, options);
				frappe.show_alert({ message: __("Boundary captured. Scan Confirm to record the event."), indicator: "blue" });
				return;
			}
			frappe.show_alert({ message: __("Boundary is ready. Scan Confirm or Cancel."), indicator: "orange" });
		};
		dialog.show();
		if (candidates.length > 1) {
			dialog.get_field("execution_name").$input.on("change.cfg_pphu", () => {
				if (!dialog.cfg_pphu_identity_scan && !dialog.get_value("output_serial_boundary")) return;
				dialog.cfg_selection_changed(dialog.get_value("execution_name"));
			});
		}
		refresh_pphu_guide(dialog, config, candidates, options);
		bind_confirmation_scanner(dialog, true, values, "execution_name");
	}

	function refresh_pphu_guide(dialog, config, candidates, options) {
		const e = frappe.utils.escape_html;
		const identity = dialog.get_value("identity_display");
		const boundary = dialog.get_value("output_serial_boundary");
		let next_step = boundary
			? __("Scan Confirm to record this immutable trace boundary, or Cancel to leave without recording.")
			: (config.requires_identity && !identity)
				? config.identity_instruction
				: __("Scan the first output serial affected by this change.");
		dialog.get_field("pphu_guide").$wrapper.html(`<div class="alert alert-info">
			<strong>${__("Scanner-only PPHU trace")}</strong><br>
			${candidates.length > 1 ? `${__("Select the operation first")}:<br>${options.map((row) => e(row)).join("<br>")}<br>` : ""}
			<strong>${__("Next step")}</strong>: ${e(next_step)}<br>
			<small>${__("This records operational evidence only. It does not post ERP stock, release QC material, or control a machine.")}</small>
		</div>`);
	}

	function render_pphu_events(events) {
		if (!events.length) return;
		const e = frappe.utils.escape_html;
		const $section = $(`<div class="cfg-pphu-events mb-4"><div class="cfg-work-section-heading">
			<div><h4>${__("PPHU Trace Boundaries")}</h4><small>${__("Recent scanner, sensor or industrial events for this production Cycle.")}</small></div>
			<span class="indicator-pill blue">${events.length}</span></div></div>`).appendTo($root);
		events.slice(0, 10).forEach((row) => $section.append(`<div class="frappe-card p-3 mb-2">
			<div class="d-flex justify-content-between flex-wrap"><strong>${e(row.event_type)}</strong>
				<span class="indicator-pill grey">${e(row.input_source || "System")}</span></div>
			<small>${e(row.operation || "-")} · ${e(row.workstation || "-")} · ${e(row.event_datetime || "-")}</small><br>
			${row.handling_unit ? `<span>${__("Identity")}: ${e(row.new_state || row.handling_unit)}</span> · ` : ""}
			<span>${__("First affected output serial")}: <strong>${e(row.output_serial_boundary || "-")}</strong></span>
			${row.material_item ? `<br><small>${e(row.material_item)} · ${e(row.material_batch || "-")}</small>` : ""}
		</div>`));
	}

	function material_confirmation_fields(read_only = false) {
		return [
			{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item", read_only: 1, in_list_view: 1, columns: 2 },
			{ fieldname: "qty", label: __("Actual Qty"), fieldtype: "Float", reqd: 1, read_only: read_only ? 1 : 0, in_list_view: 1, columns: 2 },
			{ fieldname: "stock_uom", label: __("Stock UOM"), fieldtype: "Data", read_only: 1, in_list_view: 1, columns: 1 },
			{ fieldname: "source_warehouse", label: __("Source Warehouse"), fieldtype: "Link", options: "Warehouse", reqd: 1, read_only: read_only ? 1 : 0, in_list_view: 1, columns: 2 },
			{ fieldname: "available_qty", label: __("Available"), fieldtype: read_only ? "Data" : "Float", read_only: 1, in_list_view: 1, columns: 2 },
			{ fieldname: "operation", label: __("Operation"), fieldtype: "Link", options: "Operation", read_only: 1, in_list_view: 1, columns: 1 },
		];
	}

	function production_material_dialog(flow, job, rows, scanner_mode = false) {
		const data = rows.filter((row) => row.pending_qty > 0.000001).map((row) => ({
			item_code: row.item_code, operation: job ? job.operation : row.operation,
			source_warehouse: row.source_warehouse, available_qty: row.available_qty,
			qty: row.pending_qty, stock_uom: row.stock_uom,
		}));
		const dialog = new frappe.ui.Dialog({
			title: job ? __("Confirm Materials for {0}", [job.operation]) : __("Confirm Work Order Material Transfer"),
			size: "extra-large",
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-info">${__("Verify the physical Source Warehouse and actual quantity. ERPNext stock remains authoritative. Posting policy")}: <strong>${frappe.utils.escape_html(flow.material_transfer_posting_mode)}</strong><br>
					<strong>${__("Scanner step")}</strong>: ${__("Scan Confirm / Submit to create the Draft transfer. Do not scan raw-material tags in this confirmation window; scan them in Production Material Trace after the Draft is created.")}</div>` },
				{ fieldname: "material_scanner_guide", fieldtype: "HTML" },
				{ fieldname: "materials", fieldtype: "Table", label: __("Confirmed Materials"),
					cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true,
					fields: material_confirmation_fields(), data },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator confirmed material preparation from the Kanban panel") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Confirm / Submit or Cancel. The scanner remains active without touching the screen.") },
			],
			primary_action_label: flow.material_transfer_posting_mode === "Submit on Operator Confirmation" ? __("Confirm and Submit Transfer") : __("Create Draft Transfer"),
			primary_action: async (values) => {
				const lines = (values.materials || []).map((row) => ({ item_code: row.item_code,
					source_warehouse: row.source_warehouse, qty: row.qty }));
				await frappe.call({ method: "cfg_kanban.services.production_material_flow.prepare_material_transfer", args: {
					cycle_name: flow.cycle, job_card: job && job.name, lines,
					requesting_cycle: flow.requesting_cycle,
					confirmation: values.confirmation,
					defer_submit_for_scanning: (scanner_mode || dialog.cfg_scanner_confirmed) ? 1 : 0,
					event_token: frappe.utils.get_random(24), operator_session_token: state.session_token,
				}, freeze: true, freeze_message: __("Preparing ERPNext material transfer...") });
				dialog.hide();
				await load_card(state.context.card.qr_code);
			},
		});
		dialog.onhide = restore_scanner_focus;
		dialog.show();
		configure_material_confirmation_scanner(dialog);
		bind_confirmation_scanner(dialog, true);
	}

	function production_consumption_dialog(flow, job, rows, scanner_mode = false) {
		const material_run_settlement = Boolean(job && job.material_run_job_end_pending_count);
		const data = rows.filter((row) => (row.qty ?? row.pending_qty) > 0.000001).map((row) => ({
			item_code: row.item_code, operation: job ? job.operation : row.operation,
			source_warehouse: row.source_warehouse,
            available_qty: material_run_settlement && row.available_qty == null ? __("Unavailable") : row.available_qty,
            qty: Number(row.qty ?? row.pending_qty), stock_uom: row.stock_uom,
		}));
		const posting_mode = flow.material_consumption_posting_mode || "Create Draft for Review";
        const event_token = frappe.utils.get_random(24);
        let submitting = false;
		const dialog = new frappe.ui.Dialog({
			title: material_run_settlement ? __("Settle Material Runs for {0}", [job.operation]) : job ? __("Record Actual Material Use for {0}", [job.operation]) :
				__("Record Work Order Material Use"),
			size: "extra-large",
			fields: [
				{ fieldtype: "HTML", options: `<div class="alert alert-info">${material_run_settlement ? __("These quantities come from completed Material Runs. Their original physical source-tag scans will be adopted into Production Material Trace automatically; do not scan them again.") : __("Enter the quantity physically used now. It may be less than the quantity held by a scanned tag. ERPNext remains the stock authority and records consumption only after submission.")}<br>
					<strong>${__("Posting policy")}</strong>: ${frappe.utils.escape_html(posting_mode)}<br>
					<strong>${__("Scanner step")}</strong>: ${material_run_settlement ? __("Scan Confirm to create the Draft, open Production Material Trace, verify the adopted lines, then scan Submit Materials. Do not rescan the sources.") : __("Create the Draft, scan actual material tags in Production Material Trace, then scan Submit Materials.")}</div>` },
				{ fieldname: "material_scanner_guide", fieldtype: "HTML" },
                ...(material_run_settlement ? [{fieldname:"settlement_materials",fieldtype:"HTML",options:
                    `<table class="table table-bordered"><thead><tr><th>${__("Item")}</th><th>${__("Source Warehouse")}</th><th>${__("Actual Qty")}</th><th>${__("Stock UOM")}</th><th>${__("Available")}</th></tr></thead><tbody>${data.map(row=>`<tr><td>${frappe.utils.escape_html(row.item_code)}</td><td>${frappe.utils.escape_html(row.source_warehouse)}</td><td class="cfg-settlement-actual">${Number.isInteger(row.qty)?row.qty.toFixed(1):String(row.qty)}</td><td>${frappe.utils.escape_html(row.stock_uom)}</td><td>${row.available_qty == null ? __("Unavailable") : frappe.utils.escape_html(String(row.available_qty))}</td></tr>`).join("")}</tbody></table>`}] :
                [{ fieldname: "materials", fieldtype: "Table", label: __("Actual Materials Used"),
                    cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true,
                    fields: material_confirmation_fields(), data }]),
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator confirmed actual Skip-WIP material usage") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Confirm / Submit or Cancel. The scanner remains active without touching the screen.") },
			],
			primary_action_label: posting_mode === "Submit on Operator Confirmation" ?
				__("Confirm Material Consumption") : __("Create Draft Consumption"),
			primary_action: async (values) => {
                if (submitting) return;
                submitting = true;
                try {
				const lines = (material_run_settlement ? data : (values.materials || [])).map((row) => ({ item_code: row.item_code,
					source_warehouse: row.source_warehouse, qty: row.qty }));
				await frappe.call({ method: "cfg_kanban.services.production_material_flow.prepare_material_consumption", args: {
					cycle_name: flow.cycle, job_card: job && job.name, lines,
					requesting_cycle: flow.requesting_cycle,
					confirmation: values.confirmation,
					defer_submit_for_scanning: (scanner_mode || dialog.cfg_scanner_confirmed) ? 1 : 0,
					event_token, operator_session_token: state.session_token,
				}, freeze: true, freeze_message: __("Preparing ERPNext material consumption...") });
				dialog.hide();
				await load_card(state.context.card.qr_code);
                } finally {
                    submitting = false;
                    if (dialog.$wrapper?.is(":visible")) window.setTimeout(() => dialog.get_field("scanner_command").set_focus(),80);
                }
			},
		});
		dialog.onhide = restore_scanner_focus;
		dialog.show();
		if (!material_run_settlement) configure_material_confirmation_scanner(dialog);
		bind_confirmation_scanner(dialog, true);
	}

	function configure_material_confirmation_scanner(dialog, receipt = false) {
		dialog.cfg_material_rows = dialog.get_value("materials") || [];
		dialog.cfg_material_row_index = receipt && dialog.cfg_material_rows.length !== 1 ? null : 0;
        if (receipt) {
            dialog.cfg_receipt_materials = true;
            dialog.cfg_require_prefixed_selection = true;
            dialog.cfg_material_page = 0;
            dialog.cfg_numbered_selection_handler = index => {
                const absolute = dialog.cfg_material_page * 10 + index;
                if (index < 0 || index >= 10 || !dialog.cfg_material_rows[absolute]) {
                    return frappe.show_alert({message:__("Select a displayed material row number."),indicator:"orange"});
                }
                dialog.cfg_material_row_index = absolute;
                refresh_material_scanner_guide(dialog);
            };
            dialog.cfg_material_page_handler = value => {
                const page = dialog.cfg_material_page + (String(value).toUpperCase().includes("NEXT_") ? 1 : -1);
                const next = Math.max(0,Math.min(Math.max(0,Math.ceil(dialog.cfg_material_rows.length/10)-1),page));
                if (next !== dialog.cfg_material_page) dialog.cfg_material_row_index = null;
                dialog.cfg_material_page = next;
                refresh_material_scanner_guide(dialog);
            };
            const original = dialog.cfg_raw_scanner_handler;
            dialog.cfg_raw_scanner_handler = value => {
                if (["CFG:CMD:NEXT_MATERIALS", "CFG:CMD:PREVIOUS_MATERIALS"].includes(String(value).toUpperCase())) {
                    return dialog.cfg_material_page_handler(value);
                }
                return original?.(value);
            };
            dialog.cfg_quantity_handler = (qty, additive = false) => {
                const row = dialog.cfg_material_rows[dialog.cfg_material_row_index];
                if (!row) return frappe.show_alert({message:__("Select the material with CFG:SELECT:n before scanning its quantity."),indicator:"orange"});
                const actual = additive ? Number(row.qty || 0) + qty : qty;
                if (!Number.isFinite(actual) || actual <= 0) return frappe.show_alert({message:__("Enter a positive actual material quantity."),indicator:"orange"});
                row.qty = actual;
                dialog.get_field("materials").grid.refresh();
                refresh_material_scanner_guide(dialog);
            };
        }
        globalThis.cfg_material_columns?.mount?.({dialog,state,frappe,translate:__,bindScanner:bind_confirmation_scanner,
            kind:receipt?"manufacture":"materials"});
		refresh_material_scanner_guide(dialog);
	}

	function refresh_material_scanner_guide(dialog) {
		const field = dialog.get_field("material_scanner_guide");
		if (!field) return;
		const e = frappe.utils.escape_html;
		const rows = dialog.cfg_material_rows || [];
		const offset = dialog.cfg_receipt_materials ? Number(dialog.cfg_material_page || 0)*10 : 0;
		const visible = dialog.cfg_receipt_materials ? rows.slice(offset,offset+10) : rows;
		field.$wrapper.html(`<div class="alert alert-success py-2"><strong>${__("Scanner-only quantity entry")}</strong><br>
			${visible.map((row, index) => `${index + 1}. ${e(row.item_code)} · ${e(row.qty || 0)} ${e(row.stock_uom || "")}${offset+index === dialog.cfg_material_row_index ? ` · <strong>${__("Selected")}</strong>` : ""}`).join("<br>")}<br>
			${dialog.cfg_receipt_materials ? `<small>${__("Only the editable receipt materials are listed. Recorded Material Run quantities keep their existing correction workflow.")}<br>${__("Page")}: ${Math.floor(offset/10)+1}/${Math.max(1,Math.ceil(rows.length/10))} · CFG:CMD:NEXT_MATERIALS / CFG:CMD:PREVIOUS_MATERIALS<br>CFG:CMD:MATERIAL_TABLE_COLUMNS (${__("Table Columns")})</small><br>` : ""}
			<small>${__("Scan Select Option, then scan Material Quantity. Example: CFG:SELECT:2 then CFG:QTY:MATERIAL:5. Scan Confirm / Submit when finished.")}</small></div>`);
	}

	function material_table_column_command(action) {
        const dialog = state.active_command_dialog;
        if (!dialog?.$wrapper?.is(":visible")) return scanner_command_message(__("Open a material confirmation table before choosing its columns."));
        if (action === "open" && dialog.cfg_material_columns) return dialog.cfg_material_columns.open();
        if (action !== "open" && dialog.cfg_material_column_action) return dialog.cfg_material_column_action(action);
        return scanner_command_message(__("Open Table Columns, select a column, then change its visibility or order."));
    }

	function receipt_expiry_command(value) {
		const dialog = state.active_command_dialog;
		if (!dialog?.$wrapper?.is(":visible") || !dialog.cfg_receipt_expiry_dialog) return scanner_command_message(__("Open Prepare Manufacture Receipt before selecting expiry or Finished Batch."));
		return handle_confirmation_scanner_value(dialog, value);
	}

    async function review_receipt_bindings(dialog,flow) {
        if (!flow.certificate_binding_policy) return scanner_command_message(__("This Cycle has no certificate bindings."));
        const session = state.session_token, employee = state.operator?.employee;
        const response = await frappe.call({method:"cfg_kanban.services.certificate_bindings.preview_receipt_bindings",args:{cycle_name:flow.cycle,operator_session_token:session}});
        if (state.session_token !== session || state.operator?.employee !== employee ||
                state.active_command_dialog !== dialog || !dialog.$wrapper.is(":visible")) return false;
        const result = response.message;
        const e = frappe.utils.escape_html;
        dialog.get_field("binding_review")?.$wrapper.html(`<div class="alert alert-info">${Object.entries(result?.batch_values || {}).map(([key,value])=>e(key)+" = "+e(String(value))).join("<br>")}<br>${(result?.resolved || []).map(r=>e(r.rule.input_item)+" · "+e(r.rule.source_field)+" · "+r.evidence.length+" "+__("proven sources")).join("<br>")}${(result?.finished_outputs || []).map(row=>`<p><strong>${e(row.tag)} · ${e(row.qty)} · ${e(row.source_progress)}</strong></p>${window.cfg_finished_certificate_data?.html(row,e) || ""}`).join("<hr>")}</div>`);
        return true;
    }

	function manufacture_receipt_dialog(flow, scanner_mode = false) {
		const direct = flow.mode === "Skip WIP Transfer";
        if (flow.reject_completion_block_reason) return frappe.msgprint(flow.reject_completion_block_reason);
		const adopts_material_runs = Boolean(flow.material_run_receipt_pending_count);
		const actuals = flow.material_run_receipt_actuals || [];
		const data = (flow.materials || []).filter(row => !actuals.some(actual =>
			actual.item_code === row.item_code && [actual.source_warehouse, actual.erp_source_warehouse].includes(row.source_warehouse))).map((row) => ({
			item_code: row.item_code, operation: row.operation,
			source_warehouse: direct ? row.source_warehouse : flow.wip_warehouse,
			available_qty: direct ? row.available_qty : row.wip_available_qty,
			stock_uom: row.stock_uom,
			qty: Math.max(0, row.manufacture_pending_qty ??
				((row.required_qty || 0) - (row.consumed_qty || 0))),
		})).filter((row) => row.qty > 0.000001);
		const dialog = new frappe.ui.Dialog({
			title: __("Confirm Manufacture Receipt"), size: "extra-large",
			fields: [
				...(flow.station_output_declarations_enabled ? [{fieldtype:"HTML",options:`<div class="alert alert-info"><strong>${__("Station-declared output")}: ${frappe.utils.escape_html(flow.declared_output_qty || 0)}</strong><br>${(flow.pending_output_declarations || []).map(row=>`${frappe.utils.escape_html(row.workstation)} · ${frappe.utils.escape_html(row.tag_code || row.container_code)} · ${frappe.utils.escape_html(row.qty)}`).join("<br>")}<br>${__("A Supervisor prepares the Draft from the exact pending bundles. Tags/bins will be adopted automatically. ERP submission remains the stock-posting action.")}</div>`}] : []),
				{ fieldtype: "HTML", options: `<div class="alert alert-warning">${__("Verify actual input consumption and accepted finished quantity before creating the ERPNext Manufacture entry. Posting policy")}: <strong>${frappe.utils.escape_html(flow.manufacture_posting_mode)}</strong>${adopts_material_runs ? `<br><strong>${__("Material Run settlement")}</strong>: ${__("The earlier source-tag scans will be attached automatically. The Manufacture entry will remain Draft until its complete Material Trace is submitted; do not scan those same source quantities again.")}` : ""}</div>` },
				...(actuals.length ? [{ fieldtype: "HTML", options: `<div class="alert alert-info"><strong>${__("Recorded Material Run consumption")}</strong><br>${actuals.map(actual => `${frappe.utils.escape_html(actual.item_code)}: ${actual.used_qty} ${frappe.utils.escape_html(actual.stock_uom)} ${__("used")}, ${actual.settled_qty} ${__("already posted")}, ${actual.pending_qty} ${__("to post now")}`).join("<br>")}<br>${__("Unused BOM balances remain in stock and are excluded. Correct recorded usage through Correct Material Use before preparation.")}</div>` }] : []),
                ...(flow.reject_completion ? [{fieldtype:"HTML",options:`<div class="alert alert-success"><strong>${__("Reject-aware completion")}</strong><br>${__("Original WO target")}: ${frappe.utils.escape_html(flow.reject_completion.target_qty)} · ${__("Accepted to receive")}: ${frappe.utils.escape_html(flow.remaining_output_qty)} · ${__("Recorded process loss")}: ${frappe.utils.escape_html(flow.reject_completion.loss_qty)} · ${__("ERP gross quantity")}: ${frappe.utils.escape_html(Number(flow.remaining_output_qty)+Number(flow.reject_completion.loss_qty))}<br>${__("Accepted Finished Quantity is good stock only. Native ERPNext retains gross quantity and loss separately; the original target remains unchanged.")}</div>`}] : []),
				{ fieldname: "output_qty", label: __("Accepted Finished Quantity"), fieldtype: "Float", reqd: 1, default: flow.station_output_declarations_enabled ? flow.declared_output_qty : flow.remaining_output_qty },
				{ fieldname: "target_warehouse", label: __("Finished Goods Warehouse"), fieldtype: "Link", options: "Warehouse", reqd: 1, default: flow.output_warehouse },
				{ fieldname: "use_printed_expiry", fieldtype: "Check", label: __("Use consumed material's printed expiry for Finished Batch"), default: 0, read_only: !flow.finished_batch_controlled,
					description: __("Requires a Batch-controlled finished Item and one matching printed date. Existing Batches must already match. Mixed dates require separate production batches.") },
				{ fieldtype: "HTML", options: `<small>${__("Consumed printed expiry dates")}: ${frappe.utils.escape_html((flow.manufacture_printed_expiry_dates || []).join(", ") || "-")}<br>CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY · CFG:CMD:RECEIPT_STANDARD_EXPIRY · CFG:CMD:RECEIPT_BATCH (${__("then scan the Finished Batch ID")})</small>` },
                ...(flow.certificate_binding_policy ? [
                    {fieldname:"binding_review",fieldtype:"HTML",options:`<div class="alert alert-info">${__("Certified input bindings apply automatically. Finished Stock Tag mappings use each exact declared Progress and need no Finished Batch. Batch targets still require an explicit Batch. This receipt stays Draft until Submit Materials rechecks its saved evidence. Use Review Certified Inputs to inspect all values.")}</div>`},
                    {fieldname:"binding_review_button",fieldtype:"Button",label:__("Review Certified Inputs"),click:()=>review_receipt_bindings(dialog,flow)},
                    {fieldname:"certificate_binding_verified",fieldtype:"Check",label:__("I verified the certified input data"),description:"CFG:CMD:RECEIPT_VERIFY_BINDINGS"},
                ] : []),
				{ fieldname: "batch_no", label: __("Finished Batch (Optional)"), fieldtype: "Data", default: flow.planned_batch,
					read_only: Boolean(flow.planned_batch),
					description: flow.planned_batch ?
						__("This Cycle already has a controlled planned Batch.") :
						__("Enter a Batch number to use/create that exact Batch, or leave blank so ERPNext generates it during submission from the Item Batch settings.") },
				{ fieldname: "material_scanner_guide", fieldtype: "HTML" },
				{ fieldname: "materials", fieldtype: "Table", label: __("Actual Input Consumption"),
					cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true,
					fields: material_confirmation_fields(), data },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator confirmed manufacture receipt from the Kanban panel") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Confirm / Submit or Cancel. The scanner remains active without touching the screen.") },
			],
			primary_action_label: flow.manufacture_posting_mode === "Submit on Operator Confirmation" && !adopts_material_runs && !flow.certificate_binding_policy ? __("Confirm and Submit Manufacture") : __("Create Draft Manufacture"),
			primary_action: async (values) => {
				if (dialog.cfg_receipt_submitting) return;
				dialog.cfg_receipt_submitting = true;
				try {
					const lines = (values.materials || []).map((row) => ({ item_code: row.item_code,
						source_warehouse: row.source_warehouse, qty: row.qty }));
					await frappe.call({ method: "cfg_kanban.services.production_material_flow.prepare_manufacture_receipt", args: {
						cycle_name: flow.cycle, output_qty: values.output_qty, target_warehouse: values.target_warehouse,
						batch_no: values.batch_no, use_printed_expiry: values.use_printed_expiry, lines, confirmation: values.confirmation,
                        certificate_binding_verified: values.certificate_binding_verified,
						defer_submit_for_scanning: (scanner_mode || dialog.cfg_scanner_confirmed) ? 1 : 0,
						event_token: frappe.utils.get_random(24),
						operator_session_token: state.session_token,
					}, freeze: true, freeze_message: __("Preparing ERPNext Manufacture receipt...") });
					dialog.hide();
					await load_card(state.context.card.qr_code);
				} finally {
					dialog.cfg_receipt_submitting = false;
					if (dialog.$wrapper.is(":visible")) window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
				}
			},
		});
		dialog.cfg_receipt_expiry_dialog = true;
		dialog.cfg_raw_scanner_handler = async value => {
			const command = String(value).toUpperCase();
            if (command === "CFG:CMD:RECEIPT_VERIFY_BINDINGS") {
                if (await review_receipt_bindings(dialog,flow)) return dialog.set_value("certificate_binding_verified",1);
                return;
            }
			if (command === "CFG:CMD:RECEIPT_USE_PRINTED_EXPIRY") {
				dialog.cfg_finished_batch_scan = false;
				if (!flow.finished_batch_controlled) return frappe.msgprint(__("The finished Item must use ERPNext Batch tracking."));
				return dialog.set_value("use_printed_expiry", 1);
			}
			if (command === "CFG:CMD:RECEIPT_STANDARD_EXPIRY") {
				dialog.cfg_finished_batch_scan = false;
				return dialog.set_value("use_printed_expiry", 0);
			}
			if (command === "CFG:CMD:RECEIPT_BATCH") {
				dialog.cfg_finished_batch_scan = true;
				return frappe.show_alert({message:__("Scan the Finished Batch ID next."),indicator:"blue"});
			}
			if (dialog.cfg_finished_batch_scan && !/^CFG:/i.test(value)) {
				if (flow.planned_batch && value !== flow.planned_batch) return frappe.msgprint(__("Use the Cycle's planned Finished Batch."));
				dialog.cfg_finished_batch_scan = false;
				return dialog.set_value("batch_no", value);
			}
			frappe.show_alert({message:__("Scan a receipt expiry choice, Finished Batch command, Confirm or Cancel."),indicator:"orange"});
		};
		dialog.onhide = restore_scanner_focus;
		dialog.show();
		configure_material_confirmation_scanner(dialog, true);
		bind_confirmation_scanner(dialog, true);
	}

	function bind_confirmation_scanner(dialog, focus_now = true, selection_values = [], selection_field = null) {
		const field = dialog.get_field("scanner_command");
		if (!field || !field.$input) return;
		dialog.cfg_scanner_selection_values = selection_values;
		dialog.cfg_scanner_selection_field = selection_field;
		state.active_command_dialog = dialog;
		const previous_onhide = dialog.onhide;
		dialog.onhide = () => {
			if (state.active_command_dialog === dialog) state.active_command_dialog = null;
			if (typeof previous_onhide === "function") previous_onhide();
			else restore_scanner_focus();
		};
		field.$input.attr({ autocomplete: "off", inputmode: "none" });
		field.$input.off("keydown.cfg_confirmation_scan").on("keydown.cfg_confirmation_scan", (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			const command = String(field.$input.val() || "").trim();
			const pending = handle_confirmation_scanner_value(dialog, command);
			if (dialog.cfg_material_run_dialog) pending.catch(() => { dialog.cfg_focus_scanner?.(); });
		});
		if (focus_now) window.setTimeout(() => dialog.cfg_focus_scanner ? dialog.cfg_focus_scanner() : field.set_focus(), 100);
	}

	async function handle_confirmation_scanner_value(dialog, raw_command) {
		const field = dialog.get_field("scanner_command");
		const focus = () => dialog.cfg_focus_scanner ? dialog.cfg_focus_scanner() : field.set_focus();
		const raw_value = String(raw_command || "").trim();
		const command = raw_value.toUpperCase();
		// Wedge input reaches the DOM before ControlData's debounced model update.
		// set_value("") may skip an equal model value, leaving the previous scan
		// visible. Clear synchronously so the next label cannot append to it.
		if (field.$input) field.$input.val("");
		await dialog.set_value("scanner_command", "");
		const scroll = command.match(/^CFG:CMD:SCROLL_(UP|DOWN|TOP|BOTTOM)$/);
		if (scroll && dialog.cfg_material_run_dialog) {
			dialog.cfg_material_run_scroll?.(scroll[1].toLowerCase());
			if (dialog.$wrapper.is(":visible")) window.setTimeout(focus, 80);
			return;
		}
		const selection_values = dialog.cfg_scanner_selection_values || [];
		const selection_field = dialog.cfg_scanner_selection_field;
		const selection = command.match(/^CFG:SELECT:(\d+)$/) ||
			(dialog.cfg_require_prefixed_selection ? null : command.match(/^(\d+)$/));
        if (selection && typeof dialog.cfg_numbered_selection_handler === "function") {
            try { await dialog.cfg_numbered_selection_handler(Number(selection[1]) - 1); }
            finally { if (dialog.$wrapper.is(":visible")) window.setTimeout(() => focus(), 80); }
            return;
        }
		if (selection && dialog.cfg_selection_locked) {
			frappe.show_alert({ message: __("The operation context is locked after physical evidence is scanned. Cancel and restart to change it."), indicator: "orange" });
			return window.setTimeout(() => focus(), 80);
		}
		if (selection && dialog.cfg_material_rows) {
			const index = Number(selection[1]) - 1;
			if (index >= 0 && index < dialog.cfg_material_rows.length) {
				dialog.cfg_material_row_index = index;
				refresh_material_scanner_guide(dialog);
				frappe.show_alert({ message: __("Material row {0} selected. Scan its Material Quantity.", [index + 1]), indicator: "blue" });
				return window.setTimeout(() => focus(), 80);
			}
			frappe.show_alert({ message: __("That material row number is not available."), indicator: "orange" });
			return window.setTimeout(() => focus(), 80);
		}
		const material_qty = command.match(/^CFG:QTY:MATERIAL:([+]?\d+(?:\.\d+)?)$/);
		if (command === "CFG:CMD:FULL_BIN" && typeof dialog.cfg_quantity_handler === "function") {
			await dialog.cfg_quantity_handler(0);
			return window.setTimeout(() => focus(), 80);
		}
		if (material_qty && typeof dialog.cfg_quantity_handler === "function") {
			const instruction = material_qty[1];
			await dialog.cfg_quantity_handler(Number(instruction), instruction.startsWith("+"));
			return window.setTimeout(() => focus(), 80);
		}
		if (material_qty && dialog.cfg_material_rows) {
			const row = dialog.cfg_material_rows[dialog.cfg_material_row_index || 0];
			if (!row) return window.setTimeout(() => focus(), 80);
			const instruction = material_qty[1];
			const current = Number(row.qty || 0);
			row.qty = instruction.startsWith("+") ? current + Number(instruction) : Number(instruction);
			dialog.get_field("materials").grid.refresh();
			refresh_material_scanner_guide(dialog);
			frappe.show_alert({ message: __("{0} material quantity: {1}", [row.item_code, row.qty]), indicator: "green" });
			return window.setTimeout(() => focus(), 80);
		}
		if (selection && selection_field) {
			const index = Number(selection[1]) - 1;
			if (index >= 0 && index < selection_values.length) {
				await dialog.set_value(selection_field, selection_values[index]);
				if (typeof dialog.cfg_selection_changed === "function") {
					await dialog.cfg_selection_changed(selection_values[index]);
				}
				if (selection_field === "selected_job_card" && dialog.get_field("override_reason") && index > 0) {
					await dialog.set_value("override_reason",
						__("Operator selected eligible option {0} using the scanner", [index + 1]));
				}
				frappe.show_alert({ message: __("Option {0} selected. Scan Confirm / Submit to continue.", [index + 1]), indicator: "blue" });
				return window.setTimeout(() => focus(), 80);
			}
			frappe.show_alert({ message: __("That numbered option is not available."), indicator: "orange" });
			return window.setTimeout(() => focus(), 80);
		}
		if (command === "CFG:CMD:CONFIRM") {
			dialog.cfg_scanner_confirmed = true;
			return dialog.get_primary_btn().trigger("click");
		}
		if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(command)) return dialog.hide();
		if (raw_value && typeof dialog.cfg_raw_scanner_handler === "function") {
			try {
				await dialog.cfg_raw_scanner_handler(raw_value);
			} finally {
				if (dialog.$wrapper.is(":visible")) window.setTimeout(() => focus(), 80);
			}
			return;
		}
		frappe.show_alert({ message: __("Scan Confirm / Submit or Cancel"), indicator: "orange" });
		window.setTimeout(() => focus(), 80);
	}

	function scanner_selection_dialog(title, choices, primary_label, on_confirm) {
		const e = frappe.utils.escape_html;
		const options = choices.map((choice) => ({ label: choice.label, value: choice.value }));
		const numbered = `<div class="alert alert-info"><strong>${__("Scan a numbered Select label")}</strong><br>${
			options.map((choice, index) => `${index + 1}. ${e(choice.label)}`).join("<br>")
		}</div>`;
		let dialog;
		dialog = new frappe.ui.Dialog({
			title,
			fields: [
				{ fieldname: "numbered_options", fieldtype: "HTML", options: numbered },
				{ fieldname: "selected_value", label: __("Selected Option"), fieldtype: "Select",
					options, default: options[0]?.value, reqd: 1 },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Select Option 1-10, then scan Confirm / Submit. Plain numbers work only while this dialog is open.") },
			],
			primary_action_label: primary_label,
			primary_action: async (values) => {
				const choice = choices.find((row) => row.value === values.selected_value);
				if (!choice) return;
				dialog.hide();
				await on_confirm(choice);
			},
		});
		dialog.show();
		bind_confirmation_scanner(dialog, true, options.map((row) => row.value), "selected_value");
		return dialog;
	}

	function open_scanner_standard_wip_usage() {
		const flow = state.context && state.context.production_material_flow;
		if (!flow || !state.operator.permissions.material_transfer) {
			return scanner_command_message(__("No authorized Standard WIP Bin use is available on this card."));
		}
		if (flow.work_order_docstatus !== 1) {
			return scanner_command_message(__("Submit the Work Order before recording Standard WIP Bin use."));
		}
		const eligible = (flow.jobs || []).filter((job) =>
			job.wip_bin_ready_count && !job.wip_bin_consumption_draft);
		if (!eligible.length) {
			return scanner_command_message(__("No Ready Standard Quantity WIP Bin is available for this production card."));
		}
		if (eligible.length > 1) return scanner_selection_dialog(
			__("Select Job Card for Standard WIP Bin Use"),
			eligible.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name} · ${job.wip_bin_ready_count} ${__("Ready bin(s)")}`, job })),
			__("Record Selected WIP Bin Use"),
			(choice) => record_wip_bin_consumption_dialog(flow, choice.job),
		);
		return record_wip_bin_consumption_dialog(flow, eligible[0]);
	}

	function open_scanner_loose_wip_usage() {
		const flow = state.context && state.context.production_material_flow;
		if (!flow || !state.operator.permissions.material_transfer) {
			return scanner_command_message(__("No authorized Loose WIP use is available on this card."));
		}
		if (flow.work_order_docstatus !== 1) {
			return scanner_command_message(__("Submit the Work Order before recording Loose WIP use."));
		}
		if (flow.loose_wip_consumption_draft) {
			return scanner_command_message(__("The consolidated Loose WIP consumption Draft is already open."));
		}
		const eligible = (flow.jobs || []).filter((job) =>
			job.has_loose_wip && (job.loose_wip_active_bins || []).length);
		if (!eligible.length) {
			return scanner_command_message(__("No active Loose WIP Bin is available for this production card."));
		}
		if (eligible.length > 1) return scanner_selection_dialog(
			__("Select Job Card for Loose WIP Use"),
			eligible.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name}`, job })),
			__("Record Selected Loose WIP Use"),
			(choice) => record_loose_wip_usage_dialog(flow, choice.job),
		);
		return record_loose_wip_usage_dialog(flow, eligible[0]);
	}

	function open_scanner_loose_wip_consumption() {
		const flow = state.context && state.context.production_material_flow;
		if (!flow || !state.operator.permissions.material_transfer) {
			return scanner_command_message(__("No authorized consolidated Loose WIP consumption is available on this card."));
		}
		const eligible = (flow.jobs || []).filter((job) =>
			job.loose_wip_recorded_count && job.erp_consumption_submission_ready &&
			!job.wip_bin_consumption_draft);
		if (eligible.length > 1) return scanner_selection_dialog(
			__("Select Completed Job Card for Loose WIP Posting"),
			eligible.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name}`, job })),
			__("Prepare Selected Consumption"),
			(choice) => prepare_consolidated_loose_wip_consumption_dialog(flow, choice.job),
		);
		if (eligible.length === 1) {
			return prepare_consolidated_loose_wip_consumption_dialog(flow, eligible[0]);
		}
		return scanner_command_message(
			__("No completed Job Card has recorded Loose WIP use awaiting ERP consumption.")
		);
	}

	function open_scanner_material_preparation() {
		const flow = state.context && state.context.production_material_flow;
		if (!flow || !state.operator.permissions.material_transfer) {
			return scanner_command_message(__("No authorized material transfer or consumption is available on this card."));
		}
		if (flow.work_order_docstatus !== 1) {
			return scanner_command_message(__("Submit the Work Order before preparing materials."));
		}
		if (flow.mode === "Skip WIP Transfer") {
			const pending_consumption = (flow.jobs || []).filter((job) =>
				job.material_run_job_end_pending_count && job.material_run_job_end_settlement_ready);
			if (pending_consumption.length > 1) return scanner_selection_dialog(
				__("Select Job Card for Material Consumption"),
				pending_consumption.map((job) => ({ value: job.name,
					label: `${job.operation || __("Operation")} · ${job.name}`, job })),
				__("Record Selected Material Use"),
				(choice) => production_consumption_dialog(
					flow, choice.job, choice.job.material_run_job_end_lines || [], true
				),
			);
			if (!pending_consumption.length) return scanner_command_message(__("No Job Card-end Material Run settlement is pending. Remaining inputs belong in the final Manufacture entry."));
			return production_consumption_dialog(
				flow, pending_consumption[0], pending_consumption[0].material_run_job_end_lines || [], true
			);
		}
		if (flow.mode === "Transfer to WIP by Work Order") {
			if (!flow.has_pending_materials) return scanner_command_message(__("No Work Order material remains to transfer."));
			return production_material_dialog(flow, null, flow.materials || [], true);
		}
		const ready_bins = (flow.jobs || []).filter((job) =>
			job.wip_bin_ready_count && !job.wip_bin_consumption_draft);
		if (ready_bins.length > 1) return scanner_selection_dialog(
			__("Select Job Card for Ready WIP Bin Consumption"),
			ready_bins.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name} · ${job.wip_bin_ready_count} ${__("Ready bin(s)")}`, job })),
			__("Record Selected WIP Bin Use"),
			(choice) => record_wip_bin_consumption_dialog(flow, choice.job),
		);
		if (ready_bins.length === 1) {
			return record_wip_bin_consumption_dialog(flow, ready_bins[0]);
		}
		const recorded_bins = (flow.jobs || []).filter((job) =>
			job.wip_bin_pending_erp_count && !job.wip_bin_consumption_draft &&
			job.erp_consumption_submission_ready);
		if (recorded_bins.length > 1) return scanner_selection_dialog(
			__("Select Job Card for ERP WIP Consumption"),
			recorded_bins.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name} · ${job.wip_bin_pending_erp_count} ${__("recorded bin(s)")}`, job })),
			__("Prepare ERP Consumption"),
			(choice) => prepare_wip_bin_consumption_dialog(flow, choice.job, true),
		);
		if (recorded_bins.length === 1) {
			return prepare_wip_bin_consumption_dialog(flow, recorded_bins[0], true);
		}
		const pending = (flow.jobs || []).filter((job) => job.has_pending_materials);
		const active_jobs = new Set((state.context.executions || [])
			.filter((row) => ["In Progress", "Ready"].includes(row.status)).map((row) => row.job_card));
		const preferred = pending.filter((job) => active_jobs.has(job.name));
		const eligible = preferred.length ? preferred : pending;
		if (eligible.length > 1) return scanner_selection_dialog(
			__("Select Job Card for Material Transfer"),
			eligible.map((job) => ({ value: job.name,
				label: `${job.operation || __("Operation")} · ${job.name}`, job })),
			__("Prepare Selected Materials"),
			(choice) => production_material_dialog(flow, choice.job, choice.job.materials || [], true),
		);
		if (!eligible.length) return scanner_command_message(__("No Job Card material remains to transfer."));
		return production_material_dialog(flow, eligible[0], eligible[0].materials || [], true);
	}

	function open_scanner_manufacture_receipt() {
		const flow = state.context && state.context.production_material_flow;
		if (!flow || !state.operator.permissions.production_receipt ||
			!flow.all_job_cards_completed || !(flow.remaining_output_qty > 0.000001)) {
			return scanner_command_message(__("Manufacture receipt is not ready for scanner confirmation."));
		}
		if (flow.wip_bin_receipt_ready === false) {
			return scanner_command_message(flow.wip_bin_receipt_block_reason ||
				__("Consume and submit the Ready WIP Bin material first."));
		}
		if (flow.material_run_job_end_pending_count) {
			return scanner_command_message(__("Settle the Job Card-end Material Runs before preparing Manufacture."));
		}
		if ((flow.open_pre_receipt_drafts || []).length) {
			return scanner_command_message(__("Submit or abandon the earlier production Draft before preparing Manufacture: {0}", [(flow.open_pre_receipt_drafts || []).join(", ")]));
		}
		return manufacture_receipt_dialog(flow, true);
	}

	function open_scanner_material_trace() {
		const candidates = (state.context && state.context.production_stock_entries || [])
			.filter((row) => row.can_stage_trace);
		if (candidates.length > 1) return scanner_selection_dialog(
			__("Select Draft Material Entry"),
			candidates.map((row) => ({ value: row.name,
				label: `${row.name} · ${row.purpose || row.stock_entry_type || "-"}` })),
			__("Scan Tags for Selected Entry"),
			(choice) => operator_material_trace_dialog(choice.value),
		);
		if (!candidates.length) return scanner_command_message(__("No Draft production material entry is ready for tag scanning."));
		return operator_material_trace_dialog(candidates[0].name);
	}

	async function submit_scanner_material_entry(selected_stock_entry = null) {
		const active_dialog = state.active_material_trace_dialog?.dialog;
		// The open trace plan is live and authoritative for scanner submission.  The
		// card context can be older than the popup after an operation cycle closes,
		// so it must not hide a Draft which the operator has just finished tracing.
		const active_entry = active_dialog?.cfg_trace_plan?.stock_entry ||
			state.active_material_trace_dialog?.stock_entry;
		const explicit_entry = selected_stock_entry || active_entry;
		if (explicit_entry) return submit_exact_production_stock_entry(explicit_entry, active_dialog);
		const candidates = (state.context && state.context.production_stock_entries || [])
			.filter((row) => row.can_submit);
		if (candidates.length > 1) return scanner_selection_dialog(
			__("Select Material Entry to Submit"),
			candidates.map((row) => ({ value: row.name,
				label: `${row.name} · ${row.purpose || row.stock_entry_type || "-"}` })),
			__("Submit Selected ERP Entry"),
			(choice) => submit_scanner_material_entry(choice.value),
		);
		if (!candidates.length) return scanner_command_message(__("No Draft production entry is ready to submit."));
		return submit_exact_production_stock_entry(candidates[0].name, null);
	}

	async function submit_exact_production_stock_entry(stock_entry, trace_dialog = null) {
		await frappe.call({ method: "cfg_kanban.services.production_material_flow.submit_production_stock_entry", args: {
			stock_entry, event_token: frappe.utils.get_random(24),
			operator_session_token: state.session_token,
		}, freeze: true, freeze_message: __("Submitting ERPNext stock entry...") });
		// Keep the trace visible when ERPNext or a Kanban gate rejects submission.
		// Only close it after the server confirms the exact Stock Entry was posted.
		if (trace_dialog && state.active_material_trace_dialog?.dialog === trace_dialog) {
			close_operator_material_trace_dialog(trace_dialog);
		}
		frappe.show_alert({ message: __("Production material entry submitted"), indicator: "green" });
		await load_card(state.context.card.qr_code || state.context.card.card_number);
	}

	function render_certificate_process(context, $actions, cycle) {
		const e = frappe.utils.escape_html;
		if (state.context?.master?.certificate_finish_once || context?.finish_once) {
			add_action($actions, __("Certificate Settlements"), "btn-default", open_certificate_settlements);
		}
		if (!context) {
			if (!cycle) {
				$root.append(`<div class="alert alert-info"><strong>${__("Ready to activate")}</strong><br>
					${__("This no-BOM Certificate Process does not create a Work Order. Select Consume / Trigger or scan Activate to create its Cycle and approval Signal.")}</div>`);
			} else {
				const signal = cycle.signal ? document_link("cfg-kanban-signal", cycle.signal) : __("Signal pending");
				$root.append(`<div class="alert alert-warning"><strong>${__("Waiting for Certificate Process release")}</strong><br>
					${__("Approve the Signal in the Kanban Supervisor Action Centre.")} ${signal}</div>`);
			}
			return;
		}
		const run = context.run;
        if (run.unified_inputs) {
            const sources = (context.input_rows || []).map(row => `<tr><td>${e(row.source_code)}${row.item_barcode_evidence_json ? `<small class="text-success d-block">${__("Item Barcode Verified at Start")}</small>` : ""}</td><td>${e(row.source_kind)}</td><td>${e(Number(row.qty)-Number(row.released_qty||0))} ${e(run.stock_uom)}${Number(row.released_qty||0)>0?` (${e(row.released_qty)} returned)`:""}</td><td>${e(row.status)}</td></tr>`).join("");
            const tags = (context.output_rows || []).map(row => `<div>${e(row.tag_code)} · ${e(row.tag_held ? __("Shared tag held — awaiting all certification increments") : row.status === "Pending" ? __("Pending ERP Settlement — unavailable for dispatch") : row.status)}</div>`).join("");
            $root.append(`<div class="frappe-card p-3 mb-3"><h5>${__("Material Inputs — same Card for declared output and ERP stock")}</h5><p>${__("Quantities follow the confirmed input order. Each micro-lot retains its exact source allocations.")}</p><table class="table table-sm"><thead><tr><th>${__("Physical Source")}</th><th>${__("Source Type")}</th><th>${__("Selected")}</th><th>${__("ERP Readiness")}</th></tr></thead><tbody>${sources}</tbody></table>${tags}</div>`);
            if (run.status === "Awaiting Source ERP Stock") $root.append(`<div class="alert alert-warning"><strong>${__("Physical work recorded — Awaiting Source ERP Stock")}</strong>${certificate_source_erp_message(context)}</div>`);
        }
		const batch_line = context.batch_controlled
			? `${__("ERPNext Batch control")}: <strong>${e(run.source_batch || __("captured when source tag is scanned"))}</strong>`
			: `${__("ERPNext Batch control")}: <strong>${__("Not enabled for this Item")}</strong>`;
		$root.append(`<div class="frappe-card p-4 mb-3" data-live-focus="certificate-process:${e(run.name)}">
			<div class="d-flex justify-content-between flex-wrap"><div><h4>${e(run.operation)}</h4>
				<div>${document_link("cfg-process-certificate-run", run.name)} · ${e(run.item_code)} · ${e(run.planned_qty)} ${e(run.stock_uom)}</div></div>
				<span class="indicator-pill ${indicator(run.status)}">${e(run.status)}</span></div><hr>
			<div class="row"><div class="col-md-4"><small>${__("Source Tag")}</small><div>${document_link("cfg-kanban-handling-unit", run.source_handling_unit)}</div></div>
			<div class="col-md-4"><small>${__("Output Tag")}</small><div>${document_link("cfg-kanban-handling-unit", run.output_handling_unit) || e(run.pending_output_tag_code || "-")}</div></div>
			<div class="col-md-4"><small>${__("ERPNext Repack")}</small><div>${document_link("stock-entry", run.repack_stock_entry)}</div></div></div>
			<div class="mt-3"><small>${batch_line}</small><br><small>${__("Selected / Good / Reject")}: ${e(run.selected_qty || 0)} / ${e(run.good_qty || 0)} / ${e(run.reject_qty || 0)} ${e(run.stock_uom)}</small></div>
		</div>`);
        if (!run.unified_inputs && run.certificate_data_json) $root.append(`<div class="frappe-card p-3 mb-3">${certificate_data_summary(run.certificate_data_json)}</div>`);
		if ((context.progress_rows || []).length) {
			$root.append(`<div class="frappe-card p-3 mb-3"><h5>${__("Consolidated Partial Progress")}</h5>
				<div class="table-responsive"><table class="table table-sm"><thead><tr><th>${__("Run")}</th><th>${__("Output Tag")}</th><th>${__("Good")}</th><th>${__("Reject")}</th><th>${__("Certificate Set")}</th><th>${__("Captured Data / Operator")}</th><th>${__("ERP Status")}</th></tr></thead><tbody>
				${context.progress_rows.map((row) => `<tr><td>${e(row.sequence)}</td><td>${e(row.output_tag_code)}</td><td>${e(row.good_qty)} ${e(run.stock_uom)}</td><td>${e(row.reject_qty)} ${e(run.stock_uom)}</td><td>${document_link("cfg-process-certificate-set", row.result_certificate_set)}</td><td>${certificate_data_summary(row.certificate_data_json)}<small>${e(row.recorded_by_operator || "")} · ${e(row.recorded_on || "")}</small></td><td><span class="indicator-pill ${row.status === "ERP Posted" ? "green" : "orange"}">${e(row.status === "Recorded" ? __("Pending ERP Consolidation") : row.status)}</span></td></tr>`).join("")}
				</tbody></table></div></div>`);
		}
		if (context.recovery) {
			$root.append(`<div class="alert alert-danger"><strong>${__("Controlled recovery in progress")}</strong><br>
				${__("This Certificate Process and Card are frozen. A Manufacturing Manager must complete ERP and physical reconciliation.")}
				${document_link("cfg-process-certificate-recovery", context.recovery)}</div>`);
		} else if (["Awaiting ERP Submission", "Completed", "Exception"].includes(run.status)) {
			$root.append(`<div class="alert alert-warning"><strong>${__("Normal cancellation is no longer available")}</strong><br>
				${__("Open the Certificate Process Run and request Controlled Recovery if this Repack must be reversed.")}</div>`);
		}
		if (run.status === "Ready" && state.operator.permissions.start) {
			add_action($actions, __("Start Certificate Process"), "btn-primary", open_certificate_process_start);
		}
		if (run.status === "In Progress" && run.progress_mode === "Consolidated Partial Progress" && state.operator.permissions.complete) {
			add_action($actions, __("Report Certificate Progress"), "btn-success", open_certificate_process_progress);
			if (Number(run.good_qty || 0) > 0) {
				add_action($actions, __(context.finish_once ? "Finish Physical Certification" : "Close and Prepare Consolidated Repack"), "btn-primary", close_consolidated_certificate_process);
			}
		} else if (run.status === "In Progress" && state.operator.permissions.complete) {
			add_action($actions, __("Complete Certificate Process"), "btn-success", open_certificate_process_completion);
		}
		if (run.status === "Awaiting ERP Submission" && state.operator.permissions.complete) {
			add_action($actions, __("Submit ERPNext Repack"), "btn-primary", submit_certificate_process);
		}
        if (run.unified_inputs && run.status === "Awaiting Source ERP Stock" && state.operator.permissions.complete) {
            add_action($actions, __(context.finish_once ? "Finish Physical Certification" : "Check Stock / Prepare Repack"), "btn-primary", close_consolidated_certificate_process);
        }
		if (["Ready", "In Progress", ...(run.unified_inputs ? ["Awaiting Source ERP Stock"] : [])].includes(run.status) && state.operator.permissions.start) {
			add_action($actions, __("Cancel Certificate Process"), "btn-danger", cancel_certificate_process);
		}
	}

	function open_certificate_process_start() {
		const context = state.context?.certificate_process;
		if (!context || context.run.status !== "Ready") {
			return scanner_command_message(__("No released Certificate Process is ready to start."));
		}
        if (context.item_barcode_gate?.required && !globalThis.cfg_certificate_item_barcode?.attach) {
            return scanner_command_message(__("The required printed-barcode scanner did not load. Reload the panel before starting."));
        }
        if (context.output_destination_check && !globalThis.cfg_certificate_output_destination?.attach) {
            return scanner_command_message(__("The receiving-tag scanner did not load. Reload the panel before starting."));
        }
        const shared = Boolean(context.run.unified_inputs), startToken = frappe.utils.get_random(24);
        let starting = false;
		const dialog = new frappe.ui.Dialog({
			title: __("Start Certificate Process"),
			fields: [
				{ fieldname: "instruction", fieldtype: "HTML", options: `<div class="alert alert-info">${__("Scan Material Quantity, then scan the exact source Stock Tag. Batch control is read automatically from the ERPNext Item.")}</div>` },
				{ fieldname: "scanner_status", fieldtype: "HTML" },
                { fieldname: "item_barcode_status", fieldtype: "HTML", hidden: !context.item_barcode_gate?.required },
				{ fieldname: "selected_qty", label: __("Selected Quantity"), fieldtype: "Float", reqd: !context.item_barcode_gate?.required, default: context.run.planned_qty },
				{ fieldname: "source_tag", label: __("Source Stock Tag"), fieldtype: "Data", reqd: !context.item_barcode_gate?.required, read_only: 1 },
                { fieldname: "source_camera", label: __("Camera Scan Source Tag"), fieldtype: "Button",
                    click: () => open_camera_scanner(async (value) => { if (dialog.cfg_item_barcode) return dialog.cfg_item_barcode.source(value); await dialog.set_value("source_tag", value); void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:"source_tag",scan:value,state,frappe,translate:__}); if (shared) await add_certificate_input(dialog); }) },
                { fieldname: "selected_inputs", fieldtype: "HTML", hidden: !shared },
                { fieldname: "add_input", label: __("Add Scanned Material Input"), fieldtype: "Button", hidden: !shared,
                    click: () => add_certificate_input(dialog) },
                { fieldname: "remove_input", label: __("Remove Selected Input"), fieldtype: "Button", hidden: !shared,
                    click: () => remove_certificate_input(dialog) },
                { fieldname: "output_tag", label: __("Intended Receiving Tag"), fieldtype: "Data", read_only: 1, hidden: !context.output_destination_check },
                { fieldname: "receiving_tag_camera", label: __("Camera Scan Receiving Tag"), fieldtype: "Button", hidden: !context.output_destination_check,
                    click: () => open_camera_scanner(value => dialog.cfg_destination?.destination(value)) },
                { fieldname: "receiving_tag_review", fieldtype: "HTML", hidden: !context.output_destination_check },
				{ fieldname: "stock_activity", fieldtype: "HTML" },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: __("Start"),
			primary_action: async (values) => {
                if (starting || dialog.cfg_input_busy) {
                    const message = __("Wait for the current source validation before confirming.");
                    return dialog.cfg_item_barcode ? dialog.cfg_item_barcode.showError({message}) : scanner_command_message(message);
                }
                if (dialog.cfg_destination && !dialog.cfg_destination.current()) return scanner_command_message(__("Operator or Certificate Card changed. Cancel and reopen the action."));
                if (dialog.cfg_item_barcode && !dialog.cfg_start_request && !await dialog.cfg_item_barcode.prepare()) return;
                if (dialog.cfg_item_barcode && !dialog.cfg_item_barcode.current()) return;
                if (shared && !dialog.cfg_certificate_sources?.length) await add_certificate_input(dialog);
                if (shared && !dialog.cfg_certificate_sources?.length) return;
                const destination = dialog.cfg_destination && !dialog.cfg_start_request ? await dialog.cfg_destination.prepare() : null;
                if (dialog.cfg_destination && !dialog.cfg_start_request && !destination) return;
                starting = true; dialog.cfg_starting = true;
				try {
                    const startArgs = dialog.cfg_start_request || {
						cycle_name: context.run.kanban_cycle, source_scan: values.source_tag,
                        qty: shared ? dialog.cfg_certificate_sources.reduce((n,row) => n + Number(row.qty), 0) : values.selected_qty,
                        sources: shared ? JSON.stringify(dialog.cfg_certificate_sources.map(row => ({scan_value:row.scan_value,qty:row.qty,source_identity:row.source_identity,
                            ...(row.barcode_verification ? {barcode_verification:row.barcode_verification} : {})}))) : undefined,
                        ...(dialog.cfg_item_barcode ? {barcode_verification:dialog.cfg_item_barcode.single?.barcode_verification} : {}),
                        ...(destination ? {output_destination: JSON.stringify(destination)} : {}),
                        event_token: startToken,
						operator_session_token: dialog.cfg_item_barcode?.owner.token || state.session_token,
					};
                    if (dialog.cfg_item_barcode || dialog.cfg_destination) dialog.cfg_start_request = startArgs;
                    await frappe.call({ method: "cfg_kanban.services.certificate_process.start_certificate_process", args: startArgs,
                        silent: Boolean(dialog.cfg_item_barcode), freeze: true, freeze_message: __("Starting Certificate Process...") });
                    if (dialog.cfg_item_barcode && !dialog.cfg_item_barcode.current()) {dialog.hide(); return;}
					dialog.hide();
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} catch (error) {
                    if (!dialog.cfg_item_barcode && !dialog.cfg_destination) throw error;
                    if (error?.responseJSON?.exc_type || error?.exc_type) dialog.cfg_start_request = null;
                    if (dialog.cfg_item_barcode) dialog.cfg_item_barcode.startError(error);
                    if (dialog.cfg_destination) await dialog.cfg_destination.rejected(error);
                } finally {
                    starting = false; dialog.cfg_starting = false;
					rearm_certificate_scanner(dialog);
				}
			},
		});
        dialog.cfg_certificate_sources = [];
        dialog.cfg_certificate_source_page = 0;
        dialog.cfg_unified_inputs = shared;
        if (context.output_destination_check) dialog.cfg_destination = globalThis.cfg_certificate_output_destination.attach({
            dialog, context, state, frappe, translate:__, rearm:rearm_certificate_scanner, mode:"start"});
        if (context.item_barcode_gate?.required) dialog.cfg_item_barcode = globalThis.cfg_certificate_item_barcode.attach({
            dialog, context, state, frappe, translate:__, rearm:rearm_certificate_scanner,
            renderInputs:render_certificate_inputs,
        });
        if (context.item_barcode_gate?.required) dialog.fields_dict.instruction.$wrapper.html(`<div class="alert alert-info">${__("Scan the printed ERPNext Item Barcode, then its exact source Stock Tag or bin. Set Material Quantity with the existing quantity commands. Repeat the barcode and source for each new lot, review Item Barcode Verified, then Confirm. A quantity edit on the same selected lot keeps its check.")}</div>`);
        else if (shared) dialog.fields_dict.instruction.$wrapper.html(`<div class="alert alert-info">${__("Scan Material Quantity then the actual mesh or Stock Tag. The server identifies pending output or ERP stock. Add all inputs in physical use order, scan Certificate Output Tag and the intended receiving tag, review any Work Order warning, then Confirm to start this one Card.")}</div>`);
		activate_certificate_dialog(dialog, "start");
	}


    function render_certificate_inputs(dialog) {
        if (!dialog.cfg_unified_inputs) return;
        const e = frappe.utils.escape_html, sources = dialog.cfg_certificate_sources || [];
        dialog.cfg_destination?.render();
        const offset = Number(dialog.cfg_certificate_source_page || 0) * 10;
        dialog.fields_dict.selected_inputs.$wrapper.html(`<p>${__("Selected inputs: {0} / {1} {2}", [sources.reduce((n,row) => n+Number(row.qty),0),state.context.certificate_process.run.planned_qty,state.context.certificate_process.run.stock_uom])}</p>` + sources.slice(offset,offset+10).map((row,index) => `<button class="btn btn-default cfg-cert-input-choice" data-index="${offset+index}" type="button">${index+1}. ${e(row.source_code)} · ${e(row.qty)} · ${e(row.source_kind)}${row.expiry_date?` · ${__("Expiry")}: ${e(row.expiry_date)}`:""} ${dialog.cfg_item_barcode ? `<span class="text-${row.barcode_verification ? "success" : "danger"}">${row.barcode_verification ? __("Item Barcode Verified") : __("Waiting for Item Barcode")}</span> · ${e(row.item_barcode || "")}` : ""} ${dialog.cfg_certificate_selected === offset+index ? "✓" : ""}</button>`).join("<br>"));
        dialog.fields_dict.selected_inputs.$wrapper.find(".cfg-cert-input-choice").on("click",async function(){if (dialog.cfg_item_barcode && (dialog.cfg_input_busy || dialog.cfg_starting)) return;dialog.cfg_certificate_selected=Number(this.dataset.index);if (dialog.cfg_item_barcode) await dialog.cfg_item_barcode.select(dialog.cfg_certificate_selected);render_certificate_inputs(dialog);rearm_certificate_scanner(dialog);});
    }

    async function add_certificate_input(dialog) {
        if (dialog?.cfg_item_barcode) return dialog.cfg_item_barcode.addCurrent();
        if (!dialog?.cfg_unified_inputs || dialog.cfg_input_busy || dialog.cfg_starting) return;
        if (dialog.cfg_start_request) return scanner_command_message(__("A Start acknowledgement is pending. Confirm retries the original sources and receiving tag; Cancel keeps that request unchanged."));
        dialog.cfg_input_busy = true;
        try {
            const scan = dialog.get_value("source_tag"), qty = Number(dialog.get_value("selected_qty"));
            if (!scan || !(qty > 0)) throw new Error(__("Scan a positive Material Quantity and the exact mesh or Stock Tag."));
            const response = await frappe.call({method:"cfg_kanban.services.certificate_inputs.preview_certificate_input",args:{cycle_name:state.context.certificate_process.run.kanban_cycle,scan_value:scan,qty,operator_session_token:state.session_token}});
            const row = response.message;
            const sources = dialog.cfg_certificate_sources;
            if (sources.some(value => value.source_kind === row.source_kind && value.source_code === row.source_code)) throw new Error(__("That physical source is already selected. Remove its row before changing its quantity."));
            if (sources.reduce((n,value) => n+Number(value.qty),qty) > Number(state.context.certificate_process.run.planned_qty)) throw new Error(__("Combined inputs exceed this Card quantity."));
            sources.push(row); dialog.cfg_certificate_selected=sources.length-1;
            dialog.cfg_certificate_source_page=Math.floor((sources.length-1)/10);
            render_certificate_inputs(dialog);
        } catch (error) {
            frappe.msgprint(error.message || __("Material input could not be added. Review the displayed server message."));
            return false;
        } finally { dialog.cfg_input_busy=false;rearm_certificate_scanner(dialog); }
    }

    function remove_certificate_input(dialog) {
        if (!dialog?.cfg_unified_inputs || dialog.cfg_input_busy || dialog.cfg_starting) return;
        if (dialog.cfg_start_request) return dialog.cfg_item_barcode?.showError({message:__("A Start acknowledgement is pending. Confirm retries the original selection; Cancel and reload the Card before changing material.")});
        const index=dialog.cfg_certificate_selected;
        if (!Number.isInteger(index) || !dialog.cfg_certificate_sources[index]) return scanner_command_message(__("Choose the exact numbered input before removing it."));
        dialog.cfg_certificate_sources.splice(index,1);
        dialog.cfg_certificate_selected=null;
        dialog.cfg_item_barcode?.removed();
        dialog.cfg_certificate_source_page=Math.max(0,Math.min(dialog.cfg_certificate_source_page,Math.ceil(dialog.cfg_certificate_sources.length/10)-1));
        render_certificate_inputs(dialog);rearm_certificate_scanner(dialog);
    }

	function open_certificate_process_completion() {
		const context = state.context?.certificate_process;
		if (!context || context.run.status !== "In Progress") {
			return scanner_command_message(__("No Certificate Process is ready to complete."));
		}
        if (context.output_destination_check && !globalThis.cfg_certificate_output_destination?.attach) {
            return scanner_command_message(__("The receiving-tag scanner did not load. Reload the panel before recording output."));
        }
		const run = context.run;
		const dialog = new frappe.ui.Dialog({
			title: __("Complete Certificate Process"), size: "large",
			fields: [
				{ fieldname: "instruction", fieldtype: "HTML", options: `<div class="alert alert-info">${__("Scan Good and Reject quantities. Scan either an unused output tag or an active compatible output tag. Use a Certificate field-arm command before scanning Batch, expiry, or serial values.")}</div>` },
				{ fieldname: "scanner_status", fieldtype: "HTML" },
				{ fieldname: "good_qty", label: __("Good Quantity"), fieldtype: "Float", reqd: 1, default: run.selected_qty },
				{ fieldname: "reject_qty", label: __("Reject Quantity"), fieldtype: "Float", default: 0 },
				{ fieldname: "output_tag", default: context.output_destination?.tag_code || "", label: __("New or Compatible Existing Output Tag"), fieldtype: "Data", read_only: 1 },
				{ fieldname: "output_camera", label: __("Camera Scan Output Tag"), fieldtype: "Button",
					click: () => open_camera_scanner(async (value) => { if (dialog.cfg_destination) return dialog.cfg_destination.destination(value); await dialog.set_value("output_tag", value); void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:"output_tag",scan:value,state,frappe,translate:__}); }) },
                { fieldname: "receiving_tag_review", fieldtype: "HTML", hidden: !context.output_destination_check },
				{ fieldname: "output_batch", label: __("Output Batch"), fieldtype: "Data", depends_on: "eval:" + (context.batch_controlled ? "1" : "0") },
				{ fieldname: "printed_expiry", label: __("Printed Expiry"), fieldtype: "Date", depends_on: "eval:" + (context.capture_expiry ? "1" : "0") },
				{ fieldname: "first_output_serial", label: __("First Printed Serial"), fieldtype: "Data", depends_on: "eval:" + (context.capture_serial_boundary ? "1" : "0") },
				{ fieldname: "last_output_serial", label: __("Last Printed Serial"), fieldtype: "Data", depends_on: "eval:" + (context.capture_serial_boundary ? "1" : "0") },
				...certificate_capture_fields(context),
				{ fieldname: "scanner_target", label: __("Next Scan Target"), fieldtype: "Data", read_only: 1, default: __("Output Tag") },
				{ fieldname: "stock_activity", fieldtype: "HTML" },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: __("Create ERPNext Repack"),
			primary_action: async (values) => {
				if (dialog.cfg_capture_busy || dialog.cfg_completing) return;
                const destination = dialog.cfg_destination ? await dialog.cfg_destination.prepare() : null;
                if (dialog.cfg_destination && !destination) return;
				dialog.cfg_completing = true;
				try {
					await frappe.call({ method: "cfg_kanban.services.certificate_process.complete_certificate_process", args: {
						cycle_name: run.kanban_cycle, good_qty: values.good_qty,
						reject_qty: values.reject_qty, output_tag_scan: values.output_tag,
						output_batch: values.output_batch, printed_expiry: values.printed_expiry,
						first_output_serial: values.first_output_serial,
						last_output_serial: values.last_output_serial,
                        ...(destination ? {destination_acknowledgement: JSON.stringify(destination)} : {}),
						captured_data: certificate_capture_values(dialog),
						event_token: dialog.cfg_capture_event || (dialog.cfg_capture_event = frappe.utils.get_random(24)),
						operator_session_token: state.session_token,
					}, freeze: true, freeze_message: __("Creating controlled ERPNext Repack...") });
					dialog.hide();
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} finally {
					dialog.cfg_completing = false;
					rearm_certificate_scanner(dialog);
				}
			},
		});
        if (context.output_destination_check) dialog.cfg_destination = globalThis.cfg_certificate_output_destination.attach({
            dialog, context, state, frappe, translate:__, rearm:rearm_certificate_scanner, mode:"progress"});
		activate_certificate_dialog(dialog, "complete");
	}

	// Durable intent, shared by tabs on this origin. Never persist operator credentials.
	function certificate_progress_key(cycle) {
		return `cfg_certificate_progress_v1:${cycle}`;
	}

	function read_certificate_progress(cycle) {
		const raw = localStorage.getItem(certificate_progress_key(cycle));
		if (!raw) return null;
		const saved = JSON.parse(raw);
		if (saved.version !== 1 || saved.payload?.cycle_name !== cycle ||
			!saved.payload.event_token || !["pending", "recorded", "rejected"].includes(saved.status)) {
			throw new Error(__("Saved certificate progress needs supervisor review. Do not clear browser storage or resubmit elsewhere."));
		}
		return saved;
	}

	function save_certificate_progress(cycle, saved) {
		const raw = JSON.stringify(saved);
		localStorage.setItem(certificate_progress_key(cycle), raw);
		if (localStorage.getItem(certificate_progress_key(cycle)) !== raw) {
			throw new Error(__("Cannot preserve certificate progress safely. Submission stopped."));
		}
	}

	function certificate_progress_values(saved) {
		const { good_qty, reject_qty, output_tag_scan, output_batch, printed_expiry,
			first_output_serial, last_output_serial } = saved.payload;
		const data = typeof saved.payload.captured_data === "string" ? JSON.parse(saved.payload.captured_data) : (saved.payload.captured_data || {});
		return { good_qty, reject_qty, output_tag: output_tag_scan, output_batch,
			printed_expiry, first_output_serial, last_output_serial,
			...Object.fromEntries(Object.entries(data).filter(([key]) => !["printed_expiry","first_output_serial","last_output_serial"].includes(key)).map(([key,value]) => ["cert_data_"+key,value])) };
	}

	function lock_certificate_progress_fields(dialog, locked) {
		dialog.certificate_progress_pending = locked;
		for (const field of ["good_qty", "reject_qty", "output_batch", "printed_expiry",
			"first_output_serial", "last_output_serial", ...(dialog.cfg_capture_fields || []).filter(f=>!["printed_expiry","first_output_serial","last_output_serial"].includes(f.field_key)).map(f=>"cert_data_"+f.field_key)]) {
			dialog.set_df_property(field, "read_only", locked ? 1 : 0);
		}
		dialog.set_df_property("output_camera", "hidden", locked ? 1 : 0);
	}

	function certificate_progress_current(dialog) {
		const owner = dialog.cfg_progress_owner;
		if (!owner) return true;
		const card = state.context?.card;
		return state.operator?.employee === owner.employee && frappe.session?.user === owner.user &&
			(card?.name || card?.qr_code || card?.card_number) === owner.card &&
			state.context?.certificate_process?.run?.name === owner.run &&
			state.context?.certificate_process?.run?.kanban_cycle === owner.cycle &&
			(typeof frappe.get_route !== "function" || JSON.stringify(frappe.get_route()) === owner.route);
	}

	function certificate_progress_foreground(dialog) {
		if (state.active_certificate_dialog?.dialog !== dialog || !dialog.$wrapper?.is(":visible")) return false;
		const modal = dialog.$wrapper[0], doc = modal?.ownerDocument;
		if (!doc?.querySelectorAll) return true;
		const top = Array.from(doc.querySelectorAll(".modal")).filter(element=>element.getClientRects().length).at(-1);
		return !top || top === modal;
	}

	function certificate_progress_notice(dialog, tone, title, detail) {
		dialog.cfg_progress_feedback = {tone,title,detail:String(detail || "")};
		if (dialog.cfg_certificate_coach) dialog.cfg_certificate_coach.refresh();
		else if (tone === "error") frappe.msgprint(detail || title);
	}

	function certificate_progress_coach_state(dialog, context) {
		const active = state.active_certificate_dialog, destination = dialog.cfg_destination?.view;
		const totals = {good:dialog.get_value("good_qty") ?? "",reject:dialog.get_value("reject_qty") ?? 0};
		let feedback = dialog.cfg_progress_feedback || {tone:"info",title:__("Review this micro-lot"),detail:__("Physical progress stays pending ERP settlement.")};
		let next = {kind:"confirm",title:__("Scan Confirm"),detail:__("Final source, tag and certificate checks still apply.")};
		if (dialog.cfg_capture_busy || destination?.busy || dialog.cfg_progress_submitting) return {totals,ready:false,
			feedback:{tone:"checking",title:__("Checking certificate progress"),detail:__("Wait for the validation result.")},
			next:{kind:"wait",title:__("Wait for check"),detail:__("No extra Confirm is needed while checking.")}};
		if (dialog.certificate_progress_pending) return {totals,ready:false,feedback,
			next:{kind:"confirm",title:__("Retry original Confirm"),detail:__("Quantities and evidence stay locked. Cancel keeps this micro-lot saved.")}};
		if (destination?.needs_choice) {
			feedback = {tone:"error",title:__("Review receiving tag"),detail:destination.error || destination.warning};
			next = destination.selection ? {kind:"confirm",title:__("Confirm tag choice"),detail:destination.selection === 1 ? __("Use Separate Tag — then scan its label.") : __("Continue with the permitted standalone top-up.")} :
				{kind:"choice",title:__("Choose receiving tag action"),detail:__("Select 1: Use Separate Tag.") + (destination.can_standalone ? " " + __("Select 2: Standalone top-up.") : "")};
		} else if (destination?.armed || !String(dialog.get_value("output_tag") || "").trim()) {
			next = {kind:"tag",title:__("Scan receiving tag"),detail:__("Use the actual output Stock Tag label.")};
		} else if (dialog.cfg_data_menu) {
			const page = dialog.cfg_data_page || 0;
			next = {kind:"choice",title:__("Choose certificate field"),detail:(dialog.cfg_capture_fields || []).slice(page*10,page*10+10).map((field,index)=>`${index+1}. ${field.label}`).join(" · ")};
		} else if (active?.target && active.target !== "output_tag") {
			next = {kind:active.target.includes("serial") ? "boundary" : "tag",title:__("Scan selected field"),detail:dialog.get_value("scanner_target") || active.target};
		} else {
			const missing = (dialog.cfg_capture_fields || []).find(field=>{
				const key = ["printed_expiry","first_output_serial","last_output_serial"].includes(field.field_key) ? field.field_key : "cert_data_"+field.field_key;
				const value = dialog.get_value(key);
				return field.required && (value === "" || value === null || value === undefined);
			});
			if (!Number.isFinite(Number(totals.good)) || Number(totals.good) < 0 || !Number.isFinite(Number(totals.reject)) || Number(totals.reject) < 0 || Number(totals.good) + Number(totals.reject) <= 0) {
				next = {kind:"quantity",title:__("Scan Good / Reject quantity"),detail:__("Use this micro-lot's quantity labels.")};
			} else if (missing) next = {kind:"choice",title:__("Capture certificate data"),detail:missing.label + " · CFG:CMD:CERTIFICATE_DATA / CMD:"+missing.scan_identifier+":…"};
		}
		if (destination?.error && !destination.needs_choice && feedback.tone !== "error") feedback = {tone:"error",title:__("Receiving tag needs checking"),detail:destination.error};
		return {totals,feedback,next,ready:next.kind === "confirm" && !destination?.needs_choice && !destination?.error};
	}

	function mount_certificate_progress_coach(dialog, context) {
		const controller = mount_progress_coach({dialog}, () => state.active_certificate_dialog?.dialog === dialog && certificate_progress_current(dialog));
		if (!controller) return null;
		dialog.$wrapper[0].classList.add("cfg-certificate-progress-coach-modal");
		let detail = "";
		return {...controller,refresh() {
			const view = certificate_progress_coach_state(dialog, context);
			controller.render(view);
			const status = dialog.get_field("certificate_validation"), e = frappe.utils.escape_html;
			const html = view.feedback.tone === "error" ? `<div class="alert alert-danger" role="alert"><strong>${e(view.feedback.title)}</strong><br>${e(view.feedback.detail)}</div>` : "";
			if (status && html !== detail) {status.$wrapper.html(html);detail=html;}
		}};
	}

	async function open_certificate_process_progress() {
		const context = state.context?.certificate_process;
		if (!context || context.run.progress_mode !== "Consolidated Partial Progress") {
			return scanner_command_message(__("No consolidated Certificate Process is ready for partial progress."));
		}
        if (context.output_destination_check && !globalThis.cfg_certificate_output_destination?.attach) {
            return scanner_command_message(__("The receiving-tag scanner did not load. Reload the panel before recording output."));
        }
		const run = context.run;
		let saved;
		try {
			saved = read_certificate_progress(run.kanban_cycle);
		} catch (error) {
			return scanner_command_message(error.message);
		}
		if (run.status !== "In Progress" && saved?.status !== "pending") {
			return scanner_command_message(__("No consolidated Certificate Process is ready for partial progress."));
		}
		if (!navigator.locks?.request) {
			return scanner_command_message(__("Safe certificate retry requires a browser with Web Locks on HTTPS or localhost."));
		}
		let baseline = saved?.payload.event_token || null;
		let busy = false, finished = false;
		let recovering = saved?.status === "pending";
		const remaining = Math.max(Number(run.selected_qty || 0) - Number(run.good_qty || 0) - Number(run.reject_qty || 0), 0);
		const dialog = new frappe.ui.Dialog({
			title: __("Report Certificate Progress"), size: "large",
			fields: [
				{ fieldname: "instruction", fieldtype: "HTML", options: `<div class="alert alert-info">${__(run.unified_inputs ? "Record physical work against the confirmed input order. Scan the same output tag again to add another micro-lot, or use another unused or Active compatible main Stock Tag. Added quantity remains pending until exact source ERP settlement and submitted Repack. An existing tag must stay unchanged until settlement." : "Record this physical micro-lot. It becomes visible as Pending ERP Consolidation; ERPNext stock is posted only when the Card is closed.")}</div>` },
				{ fieldname: "scanner_status", fieldtype: "HTML" },
				{ fieldname: "certificate_validation", fieldtype: "HTML" },
				{ fieldname: "good_qty", label: __("Partial Good Quantity"), fieldtype: "Float", reqd: 1, default: remaining },
				{ fieldname: "reject_qty", label: __("Partial Reject Quantity"), fieldtype: "Float", default: 0 },
				{ fieldname: "output_tag", default: context.output_destination?.tag_code || "", label: __(run.unified_inputs ? "Output Tag for This Group" : "Same Consolidated Output Tag"), fieldtype: "Data", reqd: 1, read_only: 1 },
				{ fieldname: "output_camera", label: __("Camera Scan Output Tag"), fieldtype: "Button",
					click: () => open_camera_scanner(async (value) => { if (dialog.cfg_destination) return dialog.cfg_destination.destination(value); await dialog.set_value("output_tag", value); void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:"output_tag",scan:value,state,frappe,translate:__}); }) },
                { fieldname: "receiving_tag_review", fieldtype: "HTML", hidden: !context.output_destination_check },
				{ fieldname: "output_batch", label: __("Output Batch"), fieldtype: "Data", depends_on: "eval:" + (context.batch_controlled ? "1" : "0") },
				{ fieldname: "printed_expiry", label: __("Printed Expiry"), fieldtype: "Date", depends_on: "eval:" + (context.capture_expiry ? "1" : "0") },
				{ fieldname: "first_output_serial", label: __("First Printed Serial"), fieldtype: "Data", depends_on: "eval:" + (context.capture_serial_boundary ? "1" : "0") },
				{ fieldname: "last_output_serial", label: __("Last Printed Serial"), fieldtype: "Data", depends_on: "eval:" + (context.capture_serial_boundary ? "1" : "0") },
				...certificate_capture_fields(context),
				{ fieldname: "scanner_target", label: __("Next Scan Target"), fieldtype: "Data", read_only: 1, default: __("Output Tag") },
				{ fieldname: "stock_activity", fieldtype: "HTML" },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: __("Record Partial Progress"),
			primary_action: async (values) => {
				if (busy || finished || dialog.cfg_capture_busy) return;
				if (!certificate_progress_current(dialog)) return dialog.hide();
                if (dialog.cfg_destination && !dialog.cfg_destination.current()) return scanner_command_message(__("Operator or Certificate Card changed. Cancel and reopen the action."));
				busy = true;dialog.cfg_progress_submitting=true;dialog.cfg_certificate_coach?.refresh();
				try {
					await navigator.locks.request(certificate_progress_key(run.kanban_cycle),
						{ ifAvailable: true }, async (lock) => {
						if (!lock) throw new Error(__("Certificate progress is being submitted in another tab. Reopen after it finishes."));
						const current = read_certificate_progress(run.kanban_cycle);
						if ((current?.payload.event_token || null) !== baseline) {
							throw new Error(__("Certificate progress changed in another dialog. Cancel and reopen to review it."));
						}
						if (recovering && current?.status === "recorded") {
							finished = true;
							return;
						}
						if (recovering && current?.status === "rejected") {
							recovering = false;
							lock_certificate_progress_fields(dialog, false);
							certificate_progress_notice(dialog,"error",__("Progress rejected"),__("This attempt was rejected in another dialog. Review and correct the inputs before confirming again."));
							return;
						}
						if (current?.status === "pending") {
							saved = current;
						} else {
                            const destination = dialog.cfg_destination ? await dialog.cfg_destination.prepare() : null;
                            if (dialog.cfg_destination && !destination) return;
							saved = { version: 1, status: "pending", payload: {
								cycle_name: run.kanban_cycle, good_qty: Number(values.good_qty || 0),
								reject_qty: Number(values.reject_qty || 0), output_tag_scan: values.output_tag || "",
								output_batch: values.output_batch || "", printed_expiry: values.printed_expiry || "",
								first_output_serial: values.first_output_serial || "", last_output_serial: values.last_output_serial || "",
                                ...(destination ? {destination_acknowledgement: JSON.stringify(destination)} : {}),
								captured_data: certificate_capture_values(dialog),
								event_token: frappe.utils.get_random(24),
							} };
							save_certificate_progress(run.kanban_cycle, saved);
							baseline = saved.payload.event_token;
						}
						recovering = true;
						lock_certificate_progress_fields(dialog, true);
						await dialog.set_values(certificate_progress_values(saved));
						const response = await frappe.call({
							method: "cfg_kanban.services.certificate_process.record_certificate_process_progress",
							args: { ...saved.payload, operator_session_token: state.session_token },
							silent: Boolean(dialog.cfg_certificate_coach), freeze: true, freeze_message: __("Recording provisional certificate progress..."),
						});
						const result = response.message;
						if (response.exc || result?.event_token !== saved.payload.event_token ||
							!["recorded", "rejected"].includes(result?.outcome)) {
							throw new Error(__("Certificate progress outcome is uncertain."));
						}
						saved = { ...saved, status: result.outcome };
						save_certificate_progress(run.kanban_cycle, saved);
						if (result.outcome === "rejected") {
							recovering = false;
							lock_certificate_progress_fields(dialog, false);
                            if (dialog.cfg_destination) await dialog.cfg_destination.rejected({message:__("The server rejected this attempt; nothing was recorded. Review the current receiving tag before confirming again.")});
							const message = __("The server confirmed that this attempt was rejected and nothing was recorded. Correct the inputs and confirm again.");
							const diagnostic = response._server_messages ? material_run_error_message(response) : "";
							certificate_progress_notice(dialog,"error",__("Progress rejected — nothing recorded"),message + (diagnostic ? " " + diagnostic : ""));
							return;
						}
						finished = true;
					});
					if (!finished) return;
					const current = certificate_progress_current(dialog);
					dialog.hide();
					if (!current) return;
					frappe.show_alert({ message: __("Certificate progress recorded. Added output remains pending ERP consolidation."), indicator: "green" });
					await load_card(state.context.card.qr_code || state.context.card.card_number);
				} catch (error) {
					if (finished) {
						frappe.msgprint(__("Progress was acknowledged, but the panel could not refresh. Refresh before reporting the next micro-lot."));
					} else {
						certificate_progress_notice(dialog,"error",dialog.certificate_progress_pending ? __("Micro-lot not acknowledged") : __("Report not sent"),__("Progress was not acknowledged. Keep this browser's saved request; cancel/reopen or refresh and scan Confirm to retry the original micro-lot. Do not record it in another browser. Review recorded progress with a supervisor if it cannot be resolved."));
					}
				} finally {
					busy = false;dialog.cfg_progress_submitting=false;
					rearm_certificate_scanner(dialog);
				}
			},
		});
		// Bind the view to the Employee/Card/Run, while allowing this Employee to reauthenticate for an exact retry.
		const card = state.context.card;
		dialog.cfg_progress_owner = {employee:state.operator?.employee,user:frappe.session?.user,
			card:card.name || card.qr_code || card.card_number,run:run.name,cycle:run.kanban_cycle,
			route:typeof frappe.get_route === "function" ? JSON.stringify(frappe.get_route()) : null};
		if (saved?.status === "pending") {
			await dialog.set_values(certificate_progress_values(saved));
			lock_certificate_progress_fields(dialog, true);
		}
        if (context.output_destination_check) dialog.cfg_destination = globalThis.cfg_certificate_output_destination.attach({
            dialog, context, state, frappe, translate:__, rearm:rearm_certificate_scanner, mode:"progress"});
		activate_certificate_dialog(dialog, "progress");
		if (saved?.status === "pending") {
			dialog.get_field("scanner_status").$wrapper.text(__("Unacknowledged micro-lot restored. Confirm retries its original quantities and evidence; Cancel keeps it saved."));
			certificate_progress_notice(dialog,"info",__("Saved micro-lot restored"),__("Confirm retries the original evidence. Cancel keeps it saved."));
		}
	}

	function certificate_source_erp_message(context) {
		const e = frappe.utils.escape_html;
		const run = context.run;
		const pending = (context.input_rows || []).filter(row =>
			row.status === "Pending ERP" && Number(row.qty) - Number(row.released_qty || 0) > 0);
		const qty = pending.reduce((total, row) => total + Number(row.qty) - Number(row.released_qty || 0), 0);
		const sources = pending.map(row => `<li>${e(row.source_code || "")} · ${e(row.source_declaration || "")} · ${e(Number(row.qty) - Number(row.released_qty || 0))} ${e(run.stock_uom || "")}</li>`).join("");
		if (run.physical_finished_on) {
			return `<p>${e(__("Physical work is finished and the reusable Card is available. Run: {0}", [run.name]))}</p>
				${sources ? `<ul>${sources}</ul>` : ""}
				<p>${e(__(run.settlement_state === "Failed" ? "Automatic settlement stopped. A scoped Supervisor must review the exception and authorize a retry; do not report the physical work again." :
					"The exact source Manufacture will resume this saved certification automatically. You do not need to reopen each finished cycle or report this work again."))}</p>
				<p>${e(run.settlement_state || "")} · ${e(run.settlement_message || "")}</p>
				<p>${e(__(run.posting_mode === "Submit on Operator Confirmation" ?
					"Your finish confirmation authorizes automatic Repack submission when the exact stock and current permissions are valid." :
					"A Repack Draft will be prepared automatically for office review. An authorized office user must submit it."))}</p>
				<p>${e(__("Certified additions remain blocked until the Repack submits. Open Certificate Settlements for pending follow-up or completed History."))}</p>`;
		}
		return `<p>${e(pending.length ? __("{0} {1} of claimed source material is awaiting ERP stock.", [qty, run.stock_uom || ""]) : __("The exact source material is awaiting ERP stock."))}</p>
			${sources ? `<ul>${sources}</ul>` : ""}
			<p>${e(__("No Repack was prepared. Submit the exact source Manufacture through the normal production receipt workflow, then select Check Stock / Prepare Repack. The claim quantity does not change that receipt's output quantity."))}</p>
			<p>${e(__("Do not report this physical work again. Previously posted output quantities are unchanged; the new addition is not released."))}</p>`;
	}

	function close_consolidated_certificate_process() {
		const run = state.context?.certificate_process?.run;
		if (!run || !["In Progress", ...(run.unified_inputs ? ["Awaiting Source ERP Stock"] : [])].includes(run.status) ||
            (!run.unified_inputs && run.progress_mode !== "Consolidated Partial Progress") || !(Number(run.good_qty || 0) > 0)) {
			return scanner_command_message(__("Record positive Certificate Process progress before closing."));
		}
		const session = state.session_token;
		const card_code = state.context.card.qr_code || state.context.card.card_number;
		const event_token = frappe.utils.get_random(24);
		const same_context = () => state.session_token === session &&
			state.context?.certificate_process?.run?.name === run.name;
		let busy = false;
		const finish_once = Boolean(state.context.certificate_process.finish_once);
		const dialog = new frappe.ui.Dialog({
			title: __(finish_once ? "Finish Physical Certification" : "Close Certificate Process"),
			fields: [
				{ fieldname: "summary", fieldtype: "HTML", options: `<div class="alert alert-warning"><strong>${__(finish_once ? "Finish this physical work and release the reusable Card? ERP settlement will follow automatically under this Run's saved posting policy." : run.unified_inputs ? "Finalize physical input usage and check exact ERP source settlement?" : "Create one consolidated ERPNext Repack?")}</strong><br>${__("Good: {0}; Reject: {1}; selected: {2} {3}", [run.good_qty, run.reject_qty, run.selected_qty, run.stock_uom])}<br>${finish_once ? frappe.utils.escape_html(run.posting_mode || "") : ""}</div>` },
				{ fieldname: "scanner_status", fieldtype: "HTML" },
				{ fieldname: "scanner_command", label: __("Scanner Input"), fieldtype: "Data" },
			],
			primary_action_label: __(finish_once ? "Finish Once and Queue Settlement" : run.unified_inputs ? "Check Stock / Prepare Repack" : "Close and Create Repack"),
			primary_action: async () => {
				if (busy) return;
				if (!same_context()) return scanner_command_message(__("Operator or Certificate Card changed. Reopen the action for the current operator and Card."));
				busy = true;
				let acknowledged = false;
				try {
					const response = await frappe.call({ method: "cfg_kanban.services.certificate_process.close_consolidated_certificate_process", args: {
						cycle_name: run.kanban_cycle, event_token,
						operator_session_token: session,
					}, freeze: true, freeze_message: __("Checking source ERP stock and preparing Repack...") });
					if (!same_context()) {
						dialog.hide();
						return scanner_command_message(__("The earlier Certificate request returned after the operator or Card changed. Reopen its original Card to review the result."));
					}
					const result = response.message;
					if (response.exc || result?.run?.name !== run.name ||
						!["Awaiting Source ERP Stock", "Awaiting ERP Settlement", "Awaiting ERP Submission", "Completed"].includes(result.run.status) ||
						(["Awaiting Source ERP Stock", "Awaiting ERP Settlement"].includes(result.run.status) ? result.run.repack_stock_entry : !result.run.repack_stock_entry)) {
						throw new Error(__("Certificate Repack outcome was not confirmed."));
					}
					acknowledged = true;
					dialog.hide();
					if (result.run.physical_finished_on || result.run.status === "Awaiting Source ERP Stock") {
						frappe.msgprint({ title: __(result.run.physical_finished_on ? "Physical Certification Finished" : "Awaiting Source ERP Stock"),
							message: certificate_source_erp_message(result), indicator: "orange" });
					} else {
						frappe.show_alert({ message: __(result.run.status === "Completed" ?
							"Certificate Process completed. Repack: {0}" : "Repack prepared: {0}. ERP submission is still required.",
							[result.run.repack_stock_entry]), indicator: "green" });
					}
					await load_card(card_code);
				} catch (error) {
					if (same_context()) frappe.msgprint({ title: __(acknowledged ? "Refresh required" : "Repack preparation not confirmed"),
						message: __(acknowledged ? "The server returned the Certificate result, but the panel could not refresh. Reload the Card before taking the next action." :
						"The Repack result could not be confirmed. Keep the recorded progress. Retry this action or reload the Card to review its current status; do not report the physical work again."),
						indicator: "orange" });
				} finally {
					busy = false;
					rearm_certificate_scanner(dialog);
				}
			},
		});
		activate_certificate_dialog(dialog, "close");
	}

	function open_certificate_settlements(view = "Pending") {
		view = view === "History" ? "History" : "Pending";
		const card = state.context?.card;
		if (!card || state.context?.master?.control_type !== "Certificate Process") {
			return scanner_command_message(__("Scan the reusable Certificate Card before opening its finished settlements."));
		}
		const session = state.session_token, card_name = card.name;
		if (state.active_certificate_dialog?.dialog?.$wrapper?.is(":visible")) {
            return scanner_command_message(__("Close the current Certificate form before opening settlements."));
        }
        const current = state.active_settlement_browser;
        if (current && !current.identity()) current.close();
        if (current?.visible && current.identity()) return current.command("CFG:CMD:SETTLEMENT_" + (view === "History" ? "HISTORY" : "PENDING"));
        if (!globalThis.cfg_certificate_settlements) return scanner_command_message(__("Reload this page to load the settlement browser."));
        return globalThis.cfg_certificate_settlements.open({state,frappe,translate:__,view,
            bindScanner:bind_confirmation_scanner,notify:scanner_command_message,onClose:restore_scanner_focus,
            review:(row,resume)=>{
                const dialog = open_certificate_settlement_review(row,session,card_name);
                if (!dialog) return resume();
                const previous = dialog.onhide;
                dialog.onhide = () => {previous?.();resume();};
            }});
	}

    function certificate_settlement_command(value) {
        if (state.active_settlement_browser?.visible) return state.active_settlement_browser.command(value);
        if (value === "CFG:CMD:SETTLEMENT_HISTORY") return open_certificate_settlements("History");
        if (value === "CFG:CMD:SETTLEMENT_PENDING") return open_certificate_settlements();
        return scanner_command_message(__("Open Certificate Settlements before using its filter or page commands."));
	}

	function open_certificate_settlement_review(row, session, card_name) {
		if (state.session_token !== session || state.context?.card?.name !== card_name) return;
		const e = frappe.utils.escape_html, token = frappe.utils.get_random(24);
		let busy = false;
		const dialog = new frappe.ui.Dialog({title:__("Finished Certificate Settlement"),fields:[
			{fieldname:"summary",fieldtype:"HTML",options:`<div class="alert alert-info"><strong>${e(row.name)}</strong><br>${e(row.good_qty)} ${e(row.stock_uom)} · ${e(row.status)} · ${e(row.settlement_state)}<br>${e(row.settlement_message || "")}<br>${e(row.repack_stock_entry || "")}</div>`},
			...(row.can_retry ? [{fieldname:"reason",label:__("Supervisor reason for retry or pending cancellation"),fieldtype:"Small Text",reqd:1},
				{fieldname:"cancel_pending",fieldtype:"Button",label:__("Cancel Pending Certification"),click:()=>submit("cancel")}] : []),
			{fieldname:"scanner_status",fieldtype:"HTML"},
			{fieldname:"scanner_command",label:__("Scanner Input"),fieldtype:"Data"}],
			primary_action_label:__(row.can_retry ? "Queue Settlement Retry" : "Close"),
			primary_action:()=>row.can_retry ? submit("retry") : dialog.hide()});
		async function submit(action) {
			if (busy) return;
			if (!row.can_retry || state.session_token !== session || state.context?.card?.name !== card_name) return scanner_command_message(__("Operator or Card changed. Reopen the selected settlement."));
			const reason = String(dialog.get_value("reason") || "").trim();
			if (reason.length < 10) return scanner_command_message(__("Enter a detailed reason of at least 10 characters."));
			busy = true;
			try {
				const response = await frappe.call({method:action === "cancel" ?
					"cfg_kanban.services.certificate_process.cancel_certificate_process" : "cfg_kanban.services.certificate_deferred.retry_settlement",
					args:{run_name:row.name,reason,event_token:token,operator_session_token:session},freeze:true});
				if (state.session_token !== session || state.context?.card?.name !== card_name) return;
				if (action === "cancel" ? !response.message?.cancelled : !response.message?.queued) throw new Error("Unconfirmed settlement action");
				dialog.hide();frappe.show_alert({message:__(action === "cancel" ? "Pending certification cancelled; its physical labels still require reconciliation." : "Settlement retry queued. Stock remains blocked until submitted Repack."),indicator:"orange"});
			} catch (error) { scanner_command_message(__("Settlement action was not confirmed. Keep the reason and retry this same dialog, or review its current result before another action.")); }
			finally {busy=false;rearm_certificate_scanner(dialog);}
		}
		dialog.cfg_cancel_settlement=()=>submit("cancel");
		activate_certificate_dialog(dialog,"settlement");
		return dialog;
	}

    function certificate_data_summary(raw) {
        let saved;try {saved=typeof raw === "string" ? JSON.parse(raw) : raw;} catch (_) {return __("Certificate data unavailable; review evidence.");}
        const labels = Object.fromEntries((state.context?.certificate_process?.capture_schema?.fields || []).map(f=>[f.field_key,f.label]));
        const e=frappe.utils.escape_html;
        return Object.entries(saved?.values || {}).map(([key,value])=>`<div>${e(labels[key] || key)}: <strong>${e(String(value))}</strong></div>`).join("");
    }

    function certificate_capture_fields(context) {
        const fields = context.capture_schema?.fields || [];
        const legacy = ["printed_expiry", "first_output_serial", "last_output_serial"];
        const e = frappe.utils.escape_html;
        return [
            ...fields.filter(f => !legacy.includes(f.field_key)).map(f => ({
                fieldname:"cert_data_"+f.field_key, label:__(f.label),
                fieldtype:f.data_type === "Integer" ? "Int" : f.data_type,
                reqd:Boolean(f.required), default:f.default_value ?? undefined,
                description:`CMD:${f.scan_identifier}:value`,
            })),
            ...(fields.length ? [
                {fieldname:"certificate_data_help",fieldtype:"HTML",options:`<div class="alert alert-info">${__("Certificate data: scan one compound CMD: QR or use Certificate Data → numbered field → value. Review before Confirm.")}<br>${fields.map(f=>e(f.label)+" · CMD:"+e(f.scan_identifier)+":value").join("<br>")}</div>`},
                {fieldname:"certificate_data_camera",label:__("Camera Scan Certificate Data"),fieldtype:"Button",click:()=>{
                    const target=state.active_certificate_dialog?.dialog, session=state.session_token;
                    open_camera_scanner(value=>{
                        if (!target || state.active_certificate_dialog?.dialog !== target || state.session_token !== session) return scanner_command_message(__("Work context changed; open the camera again."));
                        return handle_certificate_dialog_scan(target,value);
                    });
                }},
                {fieldname:"certificate_data_choose",label:__("Choose Certificate Data Field"),fieldtype:"Button",click:()=>certificate_data_menu(state.active_certificate_dialog?.dialog)},
            ] : [])
        ];
    }

    function certificate_capture_values(dialog) {
        const values = {};
        for (const field of dialog.cfg_capture_fields || state.context?.certificate_process?.capture_schema?.fields || []) {
            const key = field.field_key;
            const value = dialog.get_value(["printed_expiry","first_output_serial","last_output_serial"].includes(key) ? key : "cert_data_"+key);
            if (value !== null && value !== undefined && value !== "") values[key] = value;
        }
        return JSON.stringify(values);
    }

    function certificate_data_menu(dialog, page=0) {
        const active = state.active_certificate_dialog;
        if (!dialog || active?.dialog !== dialog || !["progress","complete"].includes(active.mode) || dialog.certificate_progress_pending || dialog.cfg_capture_busy) return scanner_command_message(__("Open editable Certificate Progress or Completion before choosing data fields."));
        const fields = dialog.cfg_capture_fields || [];
        if (!fields.length) return scanner_command_message(__("This run has no released certificate data fields."));
        dialog.cfg_data_page = Math.max(0,Math.min(Math.ceil(fields.length/10)-1,page));
        dialog.cfg_data_menu = true;
        const e = frappe.utils.escape_html;
        dialog.get_field("certificate_data_help")?.$wrapper.html(`<div class="alert alert-info">${fields.slice(dialog.cfg_data_page*10,dialog.cfg_data_page*10+10).map((f,i)=>`${i+1}. ${e(f.label)} · CFG:SELECT:${i+1}`).join("<br>")}<br>${__("Next/Previous Material Choices changes page. Select a field, then scan its value. Confirm records the report; Cancel closes safely.")}</div>`);
        rearm_certificate_scanner(dialog);
    }

    async function apply_certificate_data_scan(dialog, payload) {
        const active = state.active_certificate_dialog;
        if (!active || active.dialog !== dialog || !["progress","complete"].includes(active.mode) || dialog.certificate_progress_pending || dialog.cfg_completing) throw new Error(__("Certificate data is unavailable in this work context."));
        const operator = state.operator?.employee, session = state.session_token;
        const cycle = dialog.cfg_capture_cycle;
        dialog.cfg_capture_busy = true;dialog.cfg_certificate_coach?.refresh();
        try {
            const response = await frappe.call({method:"cfg_kanban.services.certificate_data.preview_capture",args:{
                cycle_name:cycle,payload,staged:certificate_capture_values(dialog),operator_session_token:session},silent:Boolean(dialog.cfg_certificate_coach)});
            if (state.active_certificate_dialog?.dialog !== dialog || state.session_token !== session || state.operator?.employee !== operator || state.context?.certificate_process?.run?.kanban_cycle !== cycle) throw new Error(__("Work context changed; scan the data again."));
            const values = {};
            for (const [key,value] of Object.entries(response.message || {})) values[["printed_expiry","first_output_serial","last_output_serial"].includes(key) ? key : "cert_data_"+key] = value;
            await dialog.set_values(values);
            dialog.cfg_data_menu = false;
            active.target = "output_tag";
            await dialog.set_value("scanner_target",__("Output Tag"));
            if (dialog.cfg_certificate_scan_feedback) dialog.cfg_certificate_scan_feedback("success",__("Certificate data captured"),__("Review the values before Confirm. Certified stock remains blocked until submitted Repack."));
			else frappe.show_alert({message:__("Certificate data applied. Review the values before Confirm."),indicator:"green"});
        } finally { dialog.cfg_capture_busy = false; rearm_certificate_scanner(dialog); }
    }

	function activate_certificate_dialog(dialog, mode) {
		state.active_certificate_dialog = { dialog, mode, target: mode === "start" ? "source_tag" :
			(mode === "cancel" ? "reason" : mode === "close" ? null : "output_tag") };
		dialog.onhide = () => {
			dialog.cfg_certificate_coach?.destroy();
			if (state.active_certificate_dialog?.dialog === dialog) state.active_certificate_dialog = null;
			$(document).off("hidden.bs.modal.cfg-certificate-focus");
			focus_scanner();
		};
		dialog.cfg_capture_fields = state.context?.certificate_process?.capture_schema?.fields || [];
		dialog.cfg_capture_cycle = state.context?.certificate_process?.run?.kanban_cycle;
        for (const field of dialog.cfg_capture_fields) {
            if (!["printed_expiry","first_output_serial","last_output_serial"].includes(field.field_key) || !dialog.get_field(field.field_key)) continue;
            dialog.set_df_property(field.field_key,"reqd",field.required ? 1 : 0);
            dialog.set_df_property(field.field_key,"label",__(field.label));
            if (field.default_value && !dialog.get_value(field.field_key)) dialog.set_value(field.field_key,field.default_value);
        }
		dialog.show();
		if (mode === "progress") {
			dialog.cfg_certificate_coach = mount_certificate_progress_coach(dialog,state.context.certificate_process);
			if (dialog.cfg_certificate_coach) {
				dialog.cfg_certificate_scan_feedback = (tone,title,detail) => certificate_progress_notice(dialog,tone,title,detail);
				dialog.$wrapper.on("change.cfg-certificate-coach", "[data-fieldname] input, [data-fieldname] select, [data-fieldname] textarea", () => dialog.cfg_certificate_coach?.refresh());
			}
		}
        const stock = dialog.get_field("stock_activity");
        if (stock) {
            stock.$wrapper.html(globalThis.cfg_finished_certificate_data?.certificateInputsHTML?.(state.context?.certificate_process,frappe.utils.escape_html,__) || "");
            for (const row of (state.context?.certificate_process?.input_rows || []).slice(0,20)) {
                void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:"input:"+row.name,inputName:row.name,state,frappe,translate:__});
            }
            const output = dialog.get_value("output_tag");
            if (output) void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:"output_tag",scan:output,state,frappe,translate:__});
        }
		const status_field = dialog.get_field("scanner_status");
		if (status_field) status_field.$wrapper.html(
			`<div class="alert alert-success py-2 mb-2"><strong>${__("Scanner Ready")}</strong><br>${__("Scan a command or physical identity. Focus is restored after success, error, and cancellation.")}</div>`
		);
		const scanner_field = dialog.get_field("scanner_command");
		scanner_field.$input.off(".cfg-certificate-scan")
			.on("change.cfg-certificate-scan", async () => {
				const value = scanner_field.get_value();
				if (!value) return;
                dialog.cfg_scan_queue = (dialog.cfg_scan_queue || Promise.resolve()).then(() => handle_certificate_dialog_scan(dialog,value)).catch(error => {
                    if (dialog.cfg_certificate_scan_feedback) dialog.cfg_certificate_scan_feedback("error",__("Scan not applied"),material_run_error_message(error));
					else scanner_command_message(error.message || __("The scan was not applied."));
                }).finally(() => rearm_certificate_scanner(dialog));
                await dialog.cfg_scan_queue;
			})
			.on("keydown.cfg-certificate-scan", (event) => {
				if (event.key !== "Enter" && !((dialog.cfg_item_barcode || dialog.cfg_destination || dialog.cfg_certificate_coach) && event.key === "Tab")) return;
				event.preventDefault();
				event.stopPropagation();
				scanner_field.$input.trigger("change");
			});
		dialog.$wrapper.off("shown.bs.modal.cfg-certificate hidden.bs.modal.cfg-certificate click.cfg-certificate")
			.on("shown.bs.modal.cfg-certificate", () => rearm_certificate_scanner(dialog))
			.on("hidden.bs.modal.cfg-certificate", () => focus_scanner())
			.on("click.cfg-certificate", (event) => {
				if (!$(event.target).is("input, textarea, select, button, a")) {
					rearm_certificate_scanner(dialog);
				}
			});
		$(document).off("hidden.bs.modal.cfg-certificate-focus")
			.on("hidden.bs.modal.cfg-certificate-focus", () => {
				const active_dialog = state.active_certificate_dialog?.dialog;
				if (active_dialog === dialog) rearm_certificate_scanner(dialog);
			});
		rearm_certificate_scanner(dialog);
	}

	function rearm_certificate_scanner(dialog) {
		if (!dialog?.$wrapper?.is(":visible")) return;
		window.setTimeout(() => {
			if (!dialog?.$wrapper?.is(":visible")) return;
			if (dialog.cfg_certificate_coach) {dialog.cfg_certificate_coach.refresh();dialog.cfg_certificate_coach.focus();}
			else dialog.get_field("scanner_command")?.set_focus();
		}, 80);
	}

	async function handle_certificate_dialog_scan(dialog, raw_value) {
		const active = state.active_certificate_dialog;
		if (dialog.cfg_certificate_coach && !certificate_progress_foreground(dialog)) return;
		if (dialog.cfg_certificate_coach && !certificate_progress_current(dialog)) return dialog.hide();
		const value = String(raw_value || "").trim();
		dialog.get_field("scanner_command")?.$input?.val("");
		await dialog.set_value("scanner_command", "");
		const upper = value.toUpperCase();
		const scroll = /^CFG:CMD:SCROLL_(UP|DOWN|TOP|BOTTOM)$/.exec(upper);
		if (scroll && dialog.cfg_certificate_coach) {dialog.cfg_certificate_coach.scroll(scroll[1].toLowerCase());return;}
		if (upper === "CFG:CMD:HELP" && dialog.cfg_certificate_coach) return dispatch_scanner_command(value);
        if (dialog.cfg_starting) return rearm_certificate_scanner(dialog);
		if (upper === "CFG:CMD:CANCEL") return dialog.hide();
        if (active.mode === "start" && dialog.cfg_destination && dialog.cfg_start_request && upper !== "CFG:CMD:CONFIRM") {
            frappe.show_alert({message:__("Start is awaiting acknowledgement. Confirm retries the original sources and receiving tag; Cancel closes safely."),indicator:"orange"});
            return rearm_certificate_scanner(dialog);
        }
        if (dialog.cfg_destination && await dialog.cfg_destination.scan(value)) {
            const view = dialog.cfg_destination.view;
            if (view?.error) dialog.cfg_certificate_scan_feedback?.("error",__("Receiving tag needs checking"),view.error);
            if (view && !view.busy && !view.needs_choice && !view.armed && !view.error) dialog.cfg_certificate_scan_feedback?.("success",__("Receiving tag checked"),__("Final Batch, expiry, certificate and stock checks still apply."));
            return rearm_certificate_scanner(dialog);
        }
		if (upper === "CFG:CMD:CONFIRM") {
            if (dialog.cfg_capture_busy) return rearm_certificate_scanner(dialog);
			dialog.get_primary_btn().trigger("click");
			return rearm_certificate_scanner(dialog);
		}
		if (active.mode === "start" && dialog.cfg_item_barcode && await dialog.cfg_item_barcode.scan(value)) return rearm_certificate_scanner(dialog);
        if (active.mode === "settlement") {
			if (upper === "CFG:CMD:CANCEL_CERTIFICATE_PROCESS") return dialog.cfg_cancel_settlement?.();
			if (upper === "CFG:CMD:CERTIFICATE_SETTLEMENT_REASON") return rearm_certificate_scanner(dialog);
			if (!dialog.get_field("reason") || upper.startsWith("CFG:")) return scanner_command_message(__("Scan the Supervisor reason, Confirm to retry, or Cancel to close. CANCEL_CERTIFICATE_PROCESS cancels the selected pending Run."));
			await dialog.set_value("reason",value);return rearm_certificate_scanner(dialog);
		}
		if (dialog.certificate_progress_pending) {
			if (dialog.cfg_certificate_scan_feedback) dialog.cfg_certificate_scan_feedback("error",__("Original micro-lot is locked"),__("This micro-lot is awaiting acknowledgement. Scan Confirm to retry unchanged, or Cancel to keep it saved."));
			else frappe.show_alert({ message: __("This micro-lot is awaiting acknowledgement. Scan Confirm to retry unchanged, or Cancel to keep it saved."), indicator: "orange" });
			return rearm_certificate_scanner(dialog);
		}
        if (/^CMD:/i.test(value)) {
            try { await apply_certificate_data_scan(dialog,value); }
            catch (error) { if (dialog.cfg_certificate_scan_feedback) dialog.cfg_certificate_scan_feedback("error",__("Certificate scan rejected"),material_run_error_message(error)); else scanner_command_message(error.message || __("Certificate scan rejected; previous values kept.")); }
            return rearm_certificate_scanner(dialog);
        }
        if (upper === "CFG:CMD:CERTIFICATE_DATA") return certificate_data_menu(dialog);
        if (dialog.cfg_data_menu) {
            if (["CFG:CMD:NEXT_MATERIALS","CFG:CMD:PREVIOUS_MATERIALS"].includes(upper)) return certificate_data_menu(dialog,(dialog.cfg_data_page || 0)+(upper.includes("NEXT_")?1:-1));
            const choice = /^CFG:SELECT:(10|[1-9])$/.exec(upper);
            const selected = choice && dialog.cfg_capture_fields[(dialog.cfg_data_page || 0)*10+Number(choice[1])-1];
            if (!selected) return scanner_command_message(__("Select a displayed certificate field number."));
            active.target = ["printed_expiry","first_output_serial","last_output_serial"].includes(selected.field_key) ? selected.field_key : "cert_data_"+selected.field_key;
            dialog.cfg_data_menu = false;
            await dialog.set_value("scanner_target",selected.label);
            return rearm_certificate_scanner(dialog);
        }
        if (active.mode === "start" && dialog.cfg_unified_inputs) {
            if (upper === "CFG:CMD:ADD_CERTIFICATE_INPUT") return add_certificate_input(dialog);
            if (upper === "CFG:CMD:REMOVE_CERTIFICATE_INPUT") return remove_certificate_input(dialog);
            if (["CFG:CMD:NEXT_MATERIALS","CFG:CMD:PREVIOUS_MATERIALS"].includes(upper)) {
                const page=dialog.cfg_certificate_source_page+(upper.includes("NEXT_")?1:-1);
                dialog.cfg_certificate_source_page=Math.max(0,Math.min(Math.ceil(dialog.cfg_certificate_sources.length/10)-1,page));
                render_certificate_inputs(dialog);return rearm_certificate_scanner(dialog);
            }
            const selection=/^CFG:SELECT:(10|[1-9])$/.exec(upper);
            if (selection) {
                if (dialog.cfg_item_barcode && (dialog.cfg_input_busy || dialog.cfg_starting)) return rearm_certificate_scanner(dialog);
                const index=dialog.cfg_certificate_source_page*10+Number(selection[1])-1;
                if (!dialog.cfg_certificate_sources[index]) return scanner_command_message(__("Select a displayed input number."));
                dialog.cfg_certificate_selected=index;if (dialog.cfg_item_barcode) await dialog.cfg_item_barcode.select(index);render_certificate_inputs(dialog);return rearm_certificate_scanner(dialog);
            }
        }
		const quantity = /^CFG:QTY:(MATERIAL|GOOD|REJECT):([+-]?\d+(?:\.\d+)?)$/i.exec(value);
		if (quantity) {
			const fieldname = active.mode === "start" ? "selected_qty" :
				(quantity[1].toUpperCase() === "REJECT" ? "reject_qty" : "good_qty");
			const current = Number(dialog.get_value(fieldname) || 0);
			const instruction = quantity[2];
			await dialog.set_value(fieldname, Math.max(0, instruction.startsWith("+") || instruction.startsWith("-")
				? current + Number(instruction) : Number(instruction)));
			dialog.cfg_certificate_scan_feedback?.("success",__("Quantity captured"),__("Review Good / Reject totals; Confirm still validates this micro-lot."));
			return rearm_certificate_scanner(dialog);
		}
		const targets = {
			"CFG:CMD:CERTIFICATE_OUTPUT_TAG": ["output_tag", __("Output Tag")],
			"CFG:CMD:CERTIFICATE_BATCH": ["output_batch", __("Output Batch")],
			"CFG:CMD:CERTIFICATE_EXPIRY": ["printed_expiry", __("Printed Expiry")],
			"CFG:CMD:CERTIFICATE_SERIAL_START": ["first_output_serial", __("First Printed Serial")],
			"CFG:CMD:CERTIFICATE_SERIAL_END": ["last_output_serial", __("Last Printed Serial")],
		};
		if (targets[upper]) {
			active.target = targets[upper][0];
			if (dialog.get_field("scanner_target")) await dialog.set_value("scanner_target", targets[upper][1]);
			return rearm_certificate_scanner(dialog);
		}
		if (!active.target || !dialog.get_field(active.target)) {
			frappe.show_alert({ message: __("Scan Confirm or Cancel for this dialog"), indicator: "orange" });
			return rearm_certificate_scanner(dialog);
		}
        const selected = (dialog.cfg_capture_fields || []).find(f => active.target === "cert_data_"+f.field_key || active.target === f.field_key);
        if (selected) {
            try { await apply_certificate_data_scan(dialog,`CMD:${selected.scan_identifier}:${value}`); }
            catch (error) { if (dialog.cfg_certificate_scan_feedback) dialog.cfg_certificate_scan_feedback("error",__("Certificate value rejected"),material_run_error_message(error)); else scanner_command_message(error.message || __("Certificate value rejected.")); }
            return rearm_certificate_scanner(dialog);
        }
		await dialog.set_value(active.target, value);
		dialog.cfg_certificate_scan_feedback?.("success",__("Input captured"),__("Final source, receiving-tag and certificate checks still apply."));
        if (["source_tag","output_tag"].includes(active.target)) void globalThis.cfg_finished_certificate_data?.inspectCertificateScan?.({dialog,field:active.target,scan:value,state,frappe,translate:__});
        if (active.mode === "start" && active.target === "source_tag" && dialog.cfg_unified_inputs) await add_certificate_input(dialog);
		if (active.mode === "start") active.target = "source_tag";
		else if (active.mode === "cancel") active.target = "reason";
		else active.target = "output_tag";
		if (dialog.get_field("scanner_target")) await dialog.set_value("scanner_target", __("Output Tag"));
		rearm_certificate_scanner(dialog);
	}

	async function submit_certificate_process() {
		const run = state.context?.certificate_process?.run;
		if (!run || run.status !== "Awaiting ERP Submission") {
			return scanner_command_message(__("No Certificate Process Repack is ready to submit."));
		}
		await frappe.call({ method: "cfg_kanban.services.certificate_process.submit_certificate_process", args: {
			run_name: run.name, event_token: frappe.utils.get_random(24),
			operator_session_token: state.session_token,
		}, freeze: true, freeze_message: __("Submitting ERPNext Repack...") });
		await load_card(state.context.card.qr_code || state.context.card.card_number);
	}

	function cancel_certificate_process() {
		const run = state.context?.certificate_process?.run;
		if (!run || !["Ready", "In Progress", ...(run.unified_inputs ? ["Awaiting Source ERP Stock"] : [])].includes(run.status)) {
			return scanner_command_message(__("This Certificate Process requires controlled supervisor recovery."));
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Cancel Certificate Process"),
			fields: [
				{ fieldname: "scanner_status", fieldtype: "HTML" },
				{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data" },
			],
			primary_action_label: __("Cancel Process"),
			primary_action: async (values) => {
				try {
					await frappe.call({ method: "cfg_kanban.services.certificate_process.cancel_certificate_process", args: {
						run_name: run.name, reason: values.reason, event_token: frappe.utils.get_random(24),
						operator_session_token: state.session_token,
					}, freeze: true });
					dialog.hide();
					clear_for_next_card();
				} finally {
					rearm_certificate_scanner(dialog);
				}
			},
		});
		activate_certificate_dialog(dialog, "cancel");
	}

	function scanner_command_message(message) {
		frappe.msgprint({ title: __("Scanner Command Not Applied"), message, indicator: "orange" });
		return false;
	}

	function render_production_stock_entries(entries, work_order, flow) {
		if (!work_order) return;
		const e = frappe.utils.escape_html;
		const $section = $(`<div class="cfg-material-trace-section"><h4>${__("Production Material Trace")}</h4></div>`)
			.appendTo($root);
		if (!entries.length) {
			$section.append(`<div class="frappe-card p-3 mb-3 text-muted">
				${__("No Manufacture, Repack, Material Transfer for Manufacture, or Material Consumption Stock Entry is linked to this Work Order yet. ERP-only materials require no tag action.")}
			</div>`);
			return;
		}
		entries.forEach((row) => {
			const trace_color = row.trace_status === "Confirmed" ? "green" :
				row.trace_status === "Draft" ? "orange" : "grey";
			const $row = $(`<div class="frappe-card p-3 mb-2" data-live-focus="stock-entry:${e(row.name)}"><div class="row align-items-center">
				<div class="col-md-4"><strong>${document_link("stock-entry", row.name)}</strong><br>
					<small>${e(row.purpose || row.stock_entry_type || "-")}</small></div>
				<div class="col-md-2"><span class="indicator-pill ${row.docstatus === 1 ? "green" : "orange"}">${e(row.erp_status)}</span></div>
				<div class="col-md-3"><small>${__("Material Trace")}</small><br>
					<span class="indicator-pill ${trace_color}">${e(row.trace_status)}</span>
					${row.trace ? `<small class="ml-1">${e(row.trace)}</small>` : ""}</div>
				<div class="col-md-3 text-right cfg-material-trace-actions"></div>
			</div></div>`).appendTo($section);
			const $actions = $row.find(".cfg-material-trace-actions");
			if (row.is_wip_bin_return) {
				$row.find(".col-md-4").append(`<br><small class="text-warning">${__("Unused WIP-bin material return to source warehouse")}</small>`);
			}
			const label = row.is_wip_bin_return ? __("View Return Entry") :
				row.can_stage_trace ? __("Scan Material Tags") :
				row.trace_status === "Confirmed" ? __("View Confirmed Trace") : __("View ERP-Only Entry");
			const css = row.can_stage_trace ? "btn-primary" : "btn-default";
			if (!row.is_wip_bin_return) {
				add_action($actions, label, css, () => operator_material_trace_dialog(row.name));
			}
			const can_submit = row.submit_permission === "material_transfer" ?
				state.operator.permissions.material_transfer : state.operator.permissions.production_receipt;
			const route_deferred_consumption = row.purpose === "Material Consumption for Manufacture" &&
				row.docstatus === 0 && row.erp_route_ready === false;
			if (route_deferred_consumption) {
				const owning_job = (flow?.jobs || []).find((job) => job.name === row_effective_job_card(row));
				const ready_bins = owning_job?.wip_bin_ready_count || 0;
				const pending_label = ready_bins
					? __("Scan {0} Ready WIP Bin(s) before closing this operation", [ready_bins])
					: (row.submit_block_reason || __("Operation use recorded · ERP posting waits for all Work Order operations"));
				$row.find(".col-md-4").append(`<br><small class="text-warning">${e(pending_label)}</small>`);
				$actions.append(`<span class="indicator-pill orange">${ready_bins ? __("Scan Bins") : __("ERP Posting Pending")}</span>`);
			}
			if (row.can_submit && can_submit && !route_deferred_consumption) {
				add_action($actions, row.is_wip_bin_return
					? __("Confirm Unused Material Return") : __("Submit ERP Entry"), "btn-success", () => {
					frappe.confirm(__("Submit {0}? ERPNext stock will change only if all validations pass.", [row.name]), async () => {
						await frappe.call({ method: "cfg_kanban.services.production_material_flow.submit_production_stock_entry", args: {
							stock_entry: row.name, event_token: frappe.utils.get_random(24),
							operator_session_token: state.session_token,
						}, freeze: true, freeze_message: __("Submitting ERPNext stock entry...") });
						await load_card(state.context.card.qr_code);
					});
				});
			}
			if (row.can_submit && row.purpose === "Manufacture" &&
				flow?.wip_bin_receipt_ready === false &&
				state.operator.permissions.production_receipt) {
				add_action($actions, __("Discard Premature Draft"), "btn-danger", () => {
					frappe.prompt([
						{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text",
							reqd: 1, default: __("Created before WIP-bin consumption was completed") },
					], async (values) => {
						await frappe.call({
							method: "cfg_kanban.services.production_material_flow.discard_premature_manufacture_draft",
							args: { stock_entry: row.name, reason: values.reason,
								operator_session_token: state.session_token },
							freeze: true,
							freeze_message: __("Discarding premature Manufacture draft..."),
						});
						frappe.show_alert({ message: __("Premature Manufacture draft discarded"),
							indicator: "orange" });
						await load_card(state.context.card.qr_code || state.context.card.card_number);
					}, __("Discard Premature Manufacture Draft"), __("Discard Draft"));
				});
			}
		});
	}

	async function operator_material_trace_dialog(stock_entry) {
		let plan = await load_operator_trace_plan(stock_entry);
		let dialog;
		const reload = async () => {
			plan = await load_operator_trace_plan(stock_entry);
			await refresh_operator_trace_dialog(dialog, plan, reload);
		};
		dialog = new frappe.ui.Dialog({
			title: __("Production Material Trace: {0}", [stock_entry]), size: "extra-large",
			fields: [
				{ fieldname: "summary", fieldtype: "HTML" },
				{ fieldname: "trace_scanner_status", fieldtype: "HTML" },
				{ fieldname: "trace_scan", label: __("Scanner Ready — Scan Material Tag or Command"), fieldtype: "Data",
					description: __("This field remains armed. A physical tag is matched to its ERP row automatically. Scan Submit Materials when staging is complete, or Cancel to close.") },
				{ fieldname: "wip_bin_section", label: __("Load Standard Quantity Reusable WIP Bin"), fieldtype: "Section Break" },
				{ fieldname: "wip_bin_row", label: __("WIP Bin ERP Material Row"), fieldtype: "Select",
					description: __("Use the numbered scanner command to select a different row when more than one material uses fixed WIP bins.") },
				{ fieldname: "wip_source_scan", label: __("Source Stock Tag (when used)"), fieldtype: "Data",
					description: __("Scan the source Stock Tag first. For an Optional Physical Tag row, scan No Source to use ERP-only stock.") },
				{ fieldname: "wip_bin_scan", label: __("Empty Reusable WIP Bin"), fieldtype: "Data",
					description: __("Scan an Empty bin approved in the configured WIP Bin Pool.") },
				{ fieldname: "allocate_wip_bin", label: __("Allocate Full WIP Bin"), fieldtype: "Button",
					click: async () => allocate_operator_wip_bin(dialog, stock_entry, reload, false) },
				{ fieldname: "wip_partial_notice", fieldtype: "HTML" },
				{ fieldname: "wip_partial_qty", label: __("Partial-bin Quantity"), fieldtype: "Float",
					description: __("During loading this is the quantity prepared. During consumption this is the actual quantity used.") },
				{ fieldname: "wip_partial_reason", label: __("Quantity Adjustment Reason"), fieldtype: "Small Text",
					description: __("Required whenever the quantity is lower than the prepared or full-bin quantity.") },
				{ fieldname: "allocate_partial_wip_bin", label: __("Approve and Allocate Partial WIP Bin"), fieldtype: "Button",
					click: async () => allocate_operator_wip_bin(dialog, stock_entry, reload, true) },
				{ fieldname: "input_section", label: __("Scan Tagged Material Input"), fieldtype: "Section Break" },
				{ fieldname: "input_row", label: __("Matched ERP Input Row"), fieldtype: "Select", read_only: 1,
					description: __("The scanned tag automatically selects the matching Item, Warehouse, UOM, Batch, and remaining ERP row.") },
				{ fieldname: "input_scan", label: __("Handling Unit Tag"), fieldtype: "Data",
					description: __("Scan the physical input tag. With quantity 0, the system allocates the available tag quantity up to the ERP row balance.") },
				{ fieldname: "input_camera", label: __("Camera Scan Input Tag"), fieldtype: "Button",
					click: () => open_camera_scanner((value) => {
						dialog.set_value("input_scan", value);
						dialog.get_field("allocate_input").$input.trigger("click");
					}) },
				{ fieldname: "input_qty", label: __("Stock Quantity (0 = automatic)"), fieldtype: "Float", default: 0 },
				{ fieldname: "allocate_input", label: __("Allocate Input Tag"), fieldtype: "Button",
					click: async () => {
						await frappe.call({ method: "cfg_kanban.services.production_trace.allocate_input_tag", args: {
							stock_entry, item_row: null,
							scan_value: dialog.get_value("input_scan"), qty: dialog.get_value("input_qty") || 0,
							operator_session_token: state.session_token, kanban_card: state.context.card.name,
						}, freeze: true, freeze_message: __("Reserving tagged production input...") });
						frappe.show_alert({ message: __("Input tag reserved"), indicator: "green" });
						await dialog.set_value("input_scan", "");
						await reload();
					} },
				{ fieldname: "output_section", label: __("Stage Production Output Identity"), fieldtype: "Section Break" },
				{ fieldname: "output_row", label: __("ERP Output Row"), fieldtype: "Select" },
				{ fieldname: "output_scan", label: __("Unused Main Tag or Empty Production Output Container"), fieldtype: "Data",
					description: __("Scan either an unused preprinted Main Stock Tag or an empty permanent Production Output Container. The identity remains pending until ERPNext submits this Stock Entry.") },
				{ fieldname: "output_camera", label: __("Camera Scan Output Tag"), fieldtype: "Button",
					click: () => open_camera_scanner((value) => dialog.set_value("output_scan", value)) },
				{ fieldname: "output_qty", label: __("Stock Quantity"), fieldtype: "Float",
					description: __("Quantity carried by this tag. Repeat Stage Output Tag until the ERP output quantity is covered, then submit the Manufacture entry once.") },
				{ fieldname: "output_serial_numbers", label: __("Exact Output Serial Numbers"), fieldtype: "Small Text",
					description: __("Serial-controlled output only. One ERPNext Serial No per line. Do not enter a Batch here; ERPNext assigns the submitted output Batch to every staged tag.") },
				{ fieldname: "handling_unit_type", label: __("Handling Unit Type"), fieldtype: "Select",
					options: "Pallet\nMesh\nTote\nContainer\nReusable Box\nOther", default: "Container" },
				{ fieldname: "stage_output", label: __("Stage Output Tag"), fieldtype: "Button",
					click: async () => stage_operator_output_tag(dialog, stock_entry, reload) },
				{ fieldname: "line_section", label: __("Current Trace Lines"), fieldtype: "Section Break" },
				{ fieldname: "lines", fieldtype: "HTML" },
			],
		});
		state.active_material_trace_dialog = { dialog, stock_entry };
		dialog.onhide = () => {
			if (dialog.cfg_trace_scan_input && dialog.cfg_trace_scan_handler) {
				dialog.cfg_trace_scan_input.removeEventListener(
					"keydown", dialog.cfg_trace_scan_handler, true
				);
			}
			if (dialog.cfg_trace_scan_input && dialog.cfg_trace_input_handler) {
				dialog.cfg_trace_scan_input.removeEventListener(
					"input", dialog.cfg_trace_input_handler, true
				);
			}
			window.clearTimeout(dialog.cfg_trace_scan_timer);
			dialog.$wrapper.off(".cfg_material_trace_persist");
			if (state.active_material_trace_dialog?.dialog === dialog) state.active_material_trace_dialog = null;
			restore_scanner_focus();
		};
		dialog.show();
		configure_operator_material_trace_dialog(dialog);
		await refresh_operator_trace_dialog(dialog, plan, reload);
	}

	function configure_operator_material_trace_dialog(dialog) {
		dialog.cfg_operator_close_requested = false;
		const modal = dialog.$wrapper.data("bs.modal");
		if (modal && modal._config) {
			modal._config.backdrop = "static";
			modal._config.keyboard = false;
		}
		dialog.$wrapper
			.off("click.cfg_material_trace_persist")
			.on("click.cfg_material_trace_persist",
				".modal-header .close, .modal-header .btn-modal-close, .modal-header [data-dismiss='modal']", () => {
					dialog.cfg_operator_close_requested = true;
				})
			.on("click.cfg_material_trace_persist", "[data-cancel-wip-bin-load]", (event) => {
				cancel_operator_wip_bin_load(dialog, event);
			})
			.on("click.cfg_material_trace_persist", "[data-cancel-operator-trace-line]", (event) => {
				cancel_operator_trace_line(dialog, event);
			})
			.off("hide.bs.modal.cfg_material_trace_persist")
			.on("hide.bs.modal.cfg_material_trace_persist", (event) => {
				if (!dialog.cfg_material_scan_lock || dialog.cfg_operator_close_requested) return;
				event.preventDefault();
				refocus_operator_material_trace(dialog);
			});
	}

	function close_operator_material_trace_dialog(dialog) {
		dialog.cfg_operator_close_requested = true;
		dialog.cfg_pending_material_scans = [];
		window.clearTimeout(dialog.cfg_trace_scan_timer);
		dialog.$wrapper.one("hidden.bs.modal.cfg_material_trace_restore", () => {
			restore_scanner_focus();
		});
		dialog.hide();
		// Bootstrap finishes its modal transition after Dialog.onhide. Keep a fallback
		// for themes that do not emit hidden.bs.modal reliably in full-screen mode.
		window.setTimeout(() => restore_scanner_focus(), 400);
	}

	function refocus_operator_material_trace(dialog, delay = 80) {
		window.setTimeout(() => {
			if (dialog.cfg_operator_close_requested || !dialog.$wrapper.is(":visible")) return;
			bind_material_trace_scanner(dialog);
			dialog.get_field("trace_scan")?.set_focus();
		}, delay);
	}

	async function load_operator_trace_plan(stock_entry) {
		const response = await frappe.call({
			method: "cfg_kanban.services.production_trace.get_stock_entry_trace_plan",
			args: { stock_entry, operator_session_token: state.session_token,
				kanban_card: state.context.card.name },
		});
		return response.message;
	}

	async function refresh_operator_trace_dialog(dialog, plan, reload) {
		dialog.cfg_trace_plan = plan;
		dialog.cfg_trace_reload = reload;
		const inputs = (plan.rows || []).filter((row) => row.direction === "Input" &&
			row.tagging_available && row.remaining_qty > 0.000001);
		const wip_inputs = (plan.rows || []).filter((row) => row.direction === "Input" &&
			row.wip_bin_required && row.wip_bin_remaining_qty > 0.000001);
		const outputs = (plan.rows || []).filter((row) => row.direction === "Output" &&
			row.tagging_available && row.remaining_qty > 0.000001);
		const input_options = inputs.map(operator_trace_row_option);
		const output_options = outputs.map(operator_trace_row_option);
		dialog.set_df_property("input_row", "options", input_options.join("\n"));
		const wip_options = wip_inputs.map((row, index) => operator_wip_row_option(row, index));
		dialog.set_df_property("wip_bin_row", "options", wip_options.join("\n"));
		dialog.set_df_property("output_row", "options", output_options.join("\n"));
		dialog.fields_dict.summary.$wrapper.html(operator_trace_summary(plan));
		dialog.fields_dict.lines.$wrapper.html(operator_trace_lines(plan));
		const input_visible = plan.can_edit && input_options.length;
		const output_visible = plan.can_edit && output_options.length;
		const wip_visible = plan.can_edit && wip_options.length;
		// The Stock Entry purpose is the authority for scanner behaviour. A stale row
		// selection must never turn a consumption scan back into the two-scan load flow.
		const wip_consumption = wip_visible &&
			plan.purpose === "Material Consumption for Manufacture";
		const selected_wip = operator_wip_row(wip_inputs, dialog.get_value("wip_bin_row")) || wip_inputs[0];
		const loose_wip = Boolean(selected_wip?.wip_bin_mode === "Loose Multi-Item");
		const scanner_instruction = wip_visible
			? operator_wip_scanner_instruction(dialog, wip_inputs)
			: input_visible
			? __("Scanner ready for an INPUT handling-unit tag. The Item, Warehouse, UOM, Batch, and ERP row are selected automatically.")
			: output_visible
				? __("All required input tags are staged. Scanner ready for an unused OUTPUT tag.")
				: plan.can_submit
					? __("Tag staging is complete. Scan Submit Materials to post the ERPNext entry.")
					: __("No physical tag scan is required for the remaining ERP rows.");
		dialog.fields_dict.trace_scanner_status.$wrapper.html(
			`<div class="alert alert-success py-2"><strong>${__("Scanner Ready")}</strong><br>${scanner_instruction}</div>`
		);
		["input_section", "input_row", "input_scan", "input_camera", "input_qty", "allocate_input"]
			.forEach((name) => toggle_dialog_field(dialog, name, input_visible));
		["wip_bin_section", "wip_bin_scan", "allocate_wip_bin"]
			.forEach((name) => toggle_dialog_field(dialog, name, wip_visible));
		toggle_dialog_field(dialog, "wip_bin_row", wip_visible && !wip_consumption);
		toggle_dialog_field(dialog, "wip_source_scan", wip_visible && !wip_consumption);
		dialog.set_df_property("wip_bin_section", "label", wip_consumption
			? __("Consume Ready Standard Quantity WIP Bin")
			: loose_wip ? __("Load Loose Multi-Item WIP Bin")
				: __("Load Standard Quantity Reusable WIP Bin"));
		dialog.set_df_property("wip_bin_scan", "label", wip_consumption
			? __("Ready Reusable WIP Bin") : loose_wip
				? __("Authorized Loose WIP Bin") : __("Empty Reusable WIP Bin"));
		dialog.set_df_property("allocate_wip_bin", "label", wip_consumption
			? __("Bind Ready Bin to Consumption") : loose_wip
				? __("Load Remaining Quantity") : __("Allocate Full WIP Bin"));
		["output_section", "output_row", "output_scan", "output_camera", "output_qty",
			"output_serial_numbers", "handling_unit_type", "stage_output"]
			.forEach((name) => toggle_dialog_field(dialog, name, output_visible));
		if (input_visible) {
			const selected = input_options.includes(dialog.get_value("input_row")) ?
				dialog.get_value("input_row") : input_options[0];
			await dialog.set_value("input_row", selected);
			bind_operator_trace_enter(dialog, "input_scan", "allocate_input");
		}
		if (wip_visible) {
			const selected = wip_options.includes(dialog.get_value("wip_bin_row")) ?
				dialog.get_value("wip_bin_row") : wip_options[0];
			await dialog.set_value("wip_bin_row", selected);
			const $wip_select = dialog.get_field("wip_bin_row").$input;
			$wip_select.off("change.cfg_wip_row").on("change.cfg_wip_row", async () => {
				if (dialog.cfg_setting_wip_row) return;
				dialog.cfg_wip_row_explicit = true;
				dialog.cfg_wip_erp_only = false;
				dialog.cfg_held_wip_scan = null;
				dialog.cfg_pending_wip_bin_scan = null;
				await dialog.set_value("wip_source_scan", "");
				await dialog.set_value("wip_bin_scan", "");
				await dialog.set_value("wip_partial_reason", "");
				const selected_row = operator_wip_row(wip_inputs, dialog.get_value("wip_bin_row"));
				if (dialog.cfg_pending_wip_qty && selected_row) {
					await arm_operator_wip_quantity(
						dialog, selected_row, dialog.cfg_pending_wip_qty, wip_consumption
					);
				} else {
					dialog.cfg_wip_partial_qty = 0;
					await dialog.set_value("wip_partial_qty", 0);
				}
				await refresh_wip_partial_controls(dialog, wip_inputs);
				window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			});
			bind_operator_trace_enter(dialog, "wip_bin_scan", "allocate_wip_bin");
		}
		await refresh_wip_partial_controls(dialog, wip_inputs, wip_consumption);
		if (output_visible) {
			const selected = output_options.includes(dialog.get_value("output_row")) ?
				dialog.get_value("output_row") : output_options[0];
			await dialog.set_value("output_row", selected);
			const selected_row = operator_trace_row(outputs, selected);
			if (!dialog.get_value("output_qty") && selected_row) {
				await dialog.set_value("output_qty", selected_row.remaining_qty);
			}
			await update_operator_output_serial_field(dialog, selected_row);
			const $output_select = dialog.get_field("output_row").$input;
			$output_select.off("change.cfg_serials").on("change.cfg_serials", () => {
				update_operator_output_serial_field(
					dialog, operator_trace_row(outputs, dialog.get_value("output_row"))
				);
			});
			bind_operator_trace_enter(dialog, "output_scan", "stage_output");
		}
		bind_material_trace_scanner(dialog);
		refocus_operator_material_trace(dialog);
	}

	async function cancel_operator_trace_line(dialog, event) {
		event.preventDefault();
		event.stopImmediatePropagation();
		event.stopPropagation();
		const $button = $(event.target).closest("[data-cancel-operator-trace-line]");
		if ($button.prop("disabled")) return;
		$button.prop("disabled", true);
		try {
			await frappe.call({ method: "cfg_kanban.services.production_trace.cancel_trace_line", args: {
				stock_entry: dialog.cfg_trace_plan.stock_entry,
				trace_line: $button.attr("data-cancel-operator-trace-line"),
				operator_session_token: state.session_token, kanban_card: state.context.card.name,
			}, freeze: true, freeze_message: __("Releasing staged trace line...") });
			frappe.show_alert({ message: __("Staged material released"), indicator: "green" });
			if (typeof dialog.cfg_trace_reload === "function") {
				await dialog.cfg_trace_reload();
			}
		} finally {
			$button.prop("disabled", false);
			refocus_operator_material_trace(dialog);
		}
	}

	async function cancel_operator_wip_bin_load(dialog, event) {
		event.preventDefault();
		event.stopImmediatePropagation();
		event.stopPropagation();
		const $button = $(event.target).closest("[data-cancel-wip-bin-load]");
		if ($button.prop("disabled")) return;
		$button.prop("disabled", true);
		const load_name = $button.attr("data-cancel-wip-bin-load");
		const status = $button.attr("data-wip-bin-status");
		const method = status === "Consumption Draft"
			? "cfg_kanban.services.wip_bin_loads.cancel_consumption_bin"
			: "cfg_kanban.services.wip_bin_loads.cancel_transfer_bin";
		try {
			await frappe.call({ method, args: {
				load_name,
				operator_session_token: state.session_token, kanban_card: state.context.card.name,
			}, freeze: true, freeze_message: __("Releasing Draft WIP Bin allocation...") });
			frappe.show_alert({ message: status === "Consumption Draft"
				? __("WIP Bin removed from Draft consumption and restored to Ready.")
				: __("Draft WIP Bin allocation cancelled and source reservation released."),
			indicator: "green" });
			if (typeof dialog.cfg_trace_reload === "function") {
				await dialog.cfg_trace_reload();
			}
		} finally {
			$button.prop("disabled", false);
			refocus_operator_material_trace(dialog);
		}
	}

	async function refresh_wip_partial_controls(dialog, rows, force_consumption = false) {
		const row = operator_wip_row(rows, dialog.get_value("wip_bin_row")) || rows[0];
		const consumption = Boolean(row && (force_consumption || row.wip_bin_action === "Consume"));
		const transfer = Boolean(row && !consumption && row.wip_bin_action === "Load");
		const loose = Boolean(transfer && row?.wip_bin_mode === "Loose Multi-Item");
		const configured = transfer && Boolean(row.allow_supervisor_partial_exception);
		const consumption_needs_supervisor = consumption && Boolean(row.require_full_bin_consumption);
		const authorized = loose || (consumption
			? (!consumption_needs_supervisor || (row.allow_supervisor_partial_exception &&
				Boolean(dialog.cfg_trace_plan?.can_approve_partial_wip_bin)))
			: configured && Boolean(dialog.cfg_trace_plan?.can_approve_partial_wip_bin));
		["wip_partial_qty", "wip_partial_reason", "allocate_partial_wip_bin"]
			.forEach((name) => toggle_dialog_field(dialog, name, authorized));
		const notice = dialog.get_field("wip_partial_notice");
		toggle_dialog_field(dialog, "wip_partial_notice", Boolean(row));
		dialog.set_df_property("wip_partial_qty", "label", consumption
			? __("Actual Quantity Consumed") : loose
				? __("Loose WIP Load Quantity") : __("Approved Partial-bin Quantity"));
		dialog.set_df_property("wip_partial_reason", "label", consumption
			? __("Consumption Adjustment Reason") : loose
				? __("Load Note (optional)") : __("Supervisor Exception Reason"));
		dialog.set_df_property("allocate_partial_wip_bin", "label", consumption
			? __("Report Actual Use and Bind Bin") : loose
				? __("Load Quantity into Loose WIP Bin") : __("Approve and Allocate Partial WIP Bin"));
		if (!row) return;
		let message;
		let indicator = "info";
		if (loose) {
			message = __("Enter or scan the actual quantity being moved into this authorized Loose WIP Bin. The bin may already hold other authorized Items for this same Job Card; no child tag is printed or split.");
		} else if (consumption && consumption_needs_supervisor && !authorized) {
			message = row.allow_supervisor_partial_exception
				? __("This Pool requires full-bin consumption. Switch to a Supervisor QR with Override permission to report a lower actual quantity.")
				: __("This Pool requires full-bin consumption and does not permit partial-consumption exceptions.");
			indicator = "warning";
		} else if (consumption) {
			message = __("Enter or scan the actual quantity used, add a reason, then scan the Ready WIP Bin. The balance will become a separate WIP-to-source return Draft after ERP consumption is submitted.");
		} else if (configured && !authorized) {
			message = __("Partial bins require an active Supervisor QR session with Override permission. Full-bin scanning remains available.");
		} else if (authorized) {
			message = __("Supervisor partial-bin control is available. Each scanned bin supplies its own Item-specific full capacity. Use a Material Quantity command and reason only when that physical bin is deliberately under-filled.");
		} else {
			message = __("This Pool accepts full-bin allocation only. The scanned bin's Item-specific capacity determines the allocated quantity.");
		}
		notice.$wrapper.html(`<div class="alert alert-${indicator} py-2">${frappe.utils.escape_html(message)}</div>`);
	}

	async function update_operator_output_serial_field(dialog, row) {
		const visible = Boolean(row && row.serial_controlled);
		toggle_dialog_field(dialog, "output_serial_numbers", visible);
		await dialog.set_value("output_serial_numbers",
			visible ? (row.available_serial_numbers || []).join("\n") : "");
	}

	function toggle_dialog_field(dialog, fieldname, visible) {
		const field = dialog.get_field(fieldname);
		const wrapper = field?.$wrapper || field?.wrapper;
		if (!wrapper) return;
		$(wrapper).toggle(Boolean(visible));
	}

	function bind_operator_trace_enter(dialog, scan_field, action_field) {
		dialog.get_field(scan_field).$input.off("keydown.cfg_material_trace").on("keydown.cfg_material_trace", async (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			event.stopImmediatePropagation();
			const direct_scan_value = String(event.currentTarget.value || "").trim();
			await dialog.set_value(scan_field, direct_scan_value);
			const value = direct_scan_value.toUpperCase();
			if (value === "CFG:CMD:SUBMIT_MATERIALS") {
				return submit_scanner_material_entry(dialog.cfg_trace_plan?.stock_entry);
			}
			if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(value)) {
				return close_operator_material_trace_dialog(dialog);
			}
			const selected_action = scan_field === "wip_bin_scan" &&
				Number(dialog.get_value("wip_partial_qty") || dialog.cfg_wip_partial_qty || 0)
				? "allocate_partial_wip_bin" : action_field;
			dialog.get_field(selected_action).$input.trigger("click");
		});
	}

	function bind_material_trace_scanner(dialog) {
		const field = dialog.get_field("trace_scan");
		field.$input.attr({ autocomplete: "off", inputmode: "none" });
		field.$input.off("keydown.cfg_material_trace_scanner");
		if (dialog.cfg_trace_scan_input && dialog.cfg_trace_scan_handler) {
			dialog.cfg_trace_scan_input.removeEventListener(
				"keydown", dialog.cfg_trace_scan_handler, true
			);
		}
		if (dialog.cfg_trace_scan_input && dialog.cfg_trace_input_handler) {
			dialog.cfg_trace_scan_input.removeEventListener(
				"input", dialog.cfg_trace_input_handler, true
			);
		}
		window.clearTimeout(dialog.cfg_trace_scan_timer);
		const input = field.$input.get(0);
		const submit = () => {
			window.clearTimeout(dialog.cfg_trace_scan_timer);
			const value = String(input.value || "").trim();
			if (!value) return;
			input.value = "";
			run_material_trace_scan(dialog, value);
		};
		const handler = (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			event.stopImmediatePropagation();
			submit();
		};
		const input_handler = () => {
			window.clearTimeout(dialog.cfg_trace_scan_timer);
			if (!String(input.value || "").trim()) return;
			dialog.cfg_trace_scan_timer = window.setTimeout(submit, 180);
		};
		input.addEventListener("keydown", handler, true);
		input.addEventListener("input", input_handler, true);
		dialog.cfg_trace_scan_input = input;
		dialog.cfg_trace_scan_handler = handler;
		dialog.cfg_trace_input_handler = input_handler;
	}

	async function run_material_trace_scan(dialog, raw_value) {
		const value = String(raw_value || "").trim();
		if (dialog.cfg_material_scan_lock) {
			if (value && value !== dialog.cfg_active_material_scan) {
				dialog.cfg_pending_material_scans = dialog.cfg_pending_material_scans || [];
				if (dialog.cfg_pending_material_scans.length >= 20) {
					frappe.show_alert({
						message: __("Material scanner queue is full. Wait for the current scan result, then rescan {0}.", [value]),
						indicator: "red",
					}, 10);
					return;
				}
				dialog.cfg_pending_material_scans.push(value);
				frappe.show_alert({
					message: __("Scan queued ({0} waiting). It will run after the current material scan.",
						[dialog.cfg_pending_material_scans.length]),
					indicator: "blue",
				}, 4);
			}
			return;
		}
		dialog.cfg_active_material_scan = value;
		dialog.cfg_material_scan_lock = true;
		try {
			await handle_material_trace_scan(dialog, value);
		} catch (error) {
			const message = error?.message || error?.exc ||
				__("The material scan could not be processed. Review the visible message and rescan.");
			frappe.show_alert({
				message: __("Material scan {0} was not accepted: {1}", [value, message]),
				indicator: "red",
			}, 10);
		} finally {
			window.setTimeout(() => {
				dialog.cfg_material_scan_lock = false;
				dialog.cfg_active_material_scan = null;
				const queue = dialog.cfg_pending_material_scans || [];
				const pending = queue.shift();
				dialog.cfg_pending_material_scans = queue;
				if (pending && !dialog.cfg_operator_close_requested) {
					run_material_trace_scan(dialog, pending);
				} else {
					refocus_operator_material_trace(dialog, 0);
				}
			}, 80);
		}
	}

	async function handle_material_trace_scan(dialog, raw_value) {
		const value = String(raw_value || "").trim();
		const command = value.toUpperCase();
		await dialog.set_value("trace_scan", "");
		if (!value) return dialog.get_field("trace_scan").set_focus();
		if (command === "CFG:CMD:SUBMIT_MATERIALS" || command === "CFG:CMD:CONFIRM") {
			return submit_scanner_material_entry(dialog.cfg_trace_plan?.stock_entry);
		}
		if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(command)) {
			return close_operator_material_trace_dialog(dialog);
		}
		const output_qty_command = command.match(/^CFG:QTY:GOOD:\+?(\d+(?:\.\d+)?)$/);
		if (output_qty_command) {
			const outputs = (dialog.cfg_trace_plan?.rows || []).filter((row) =>
				row.direction === "Output" && row.tagging_available && row.remaining_qty > 0.000001);
			const selected = operator_trace_row(outputs, dialog.get_value("output_row")) || outputs[0];
			if (!selected) frappe.throw(__("No remaining production output is available for this quantity command."));
			const qty = Number(output_qty_command[1]);
			if (!(qty > 0) || qty > Number(selected.remaining_qty) + 0.000001) {
				frappe.throw(__("Output-tag quantity must be above zero and no more than the remaining {0} {1}.",
					[selected.remaining_qty, selected.stock_uom]));
			}
			await dialog.set_value("output_row", operator_trace_row_option(selected));
			await dialog.set_value("output_qty", qty);
			frappe.show_alert({
				message: __("Output quantity {0} {1} armed. Scan the unused output tag or empty permanent output container next.",
					[qty, selected.stock_uom]), indicator: "green",
			});
			return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
		}
		const pending_wip = (dialog.cfg_trace_plan?.rows || []).filter((row) =>
			row.direction === "Input" && row.wip_bin_required && row.wip_bin_remaining_qty > 0.000001);
		if (pending_wip.length) {
			const consumption_entry = dialog.cfg_trace_plan?.purpose ===
				"Material Consumption for Manufacture";
			const partial_qty = command.match(/^CFG:QTY:MATERIAL:([+]?(?:\d+\.?\d*|\.\d+))$/);
			if (partial_qty) {
				const instruction = partial_qty[1];
				const qty = instruction.startsWith("+")
					? Number(dialog.cfg_pending_wip_qty || dialog.get_value("wip_partial_qty") || 0) + Number(instruction)
					: Number(instruction);
				dialog.cfg_pending_wip_qty = qty;
				const selected = operator_wip_row(pending_wip, dialog.get_value("wip_bin_row"));
				if (pending_wip.length === 1 || dialog.cfg_wip_row_explicit) {
					await arm_operator_wip_quantity(
						dialog, selected || pending_wip[0], qty, consumption_entry
					);
				} else {
					frappe.show_alert({
						message: __("Material quantity {0} armed. Scan the source tag or WIP Bin; its physical identity will select the correct material row.", [qty]),
						indicator: "blue",
					});
				}
				return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			}
			const row = operator_wip_row(pending_wip, dialog.get_value("wip_bin_row")) || pending_wip[0];
			if (command === "CFG:CMD:FULL_BIN" &&
				["Load", "Consume"].includes(row?.wip_bin_action)) {
				dialog.cfg_pending_wip_qty = null;
				dialog.cfg_wip_partial_qty = 0;
				await dialog.set_value("wip_partial_qty", 0);
				await dialog.set_value("wip_partial_reason", "");
				frappe.show_alert({ message: row.wip_bin_action === "Consume"
					? __("Full prepared quantity consumption restored.")
					: __("Full-bin allocation restored."), indicator: "blue" });
				return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			}
			if (/^(CFG:SELECT:)?\d+$/.test(command)) {
				const index = parseInt(command.replace("CFG:SELECT:", ""), 10) - 1;
				if (pending_wip[index]) {
					const selected_row = pending_wip[index];
					const held = dialog.cfg_held_wip_scan;
					if (held && !(held.classification?.candidate_rows || []).includes(selected_row.row_name)) {
						frappe.throw(__("The held tag cannot be used for material row {0}.", [index + 1]));
					}
					dialog.cfg_wip_row_explicit = true;
					dialog.cfg_wip_erp_only = false;
					await dialog.set_value("wip_source_scan", "");
					await dialog.set_value("wip_bin_scan", "");
					dialog.cfg_setting_wip_row = true;
					await dialog.set_value("wip_bin_row", operator_wip_row_option(selected_row, index));
					dialog.cfg_setting_wip_row = false;
					if (dialog.cfg_pending_wip_qty) {
						await arm_operator_wip_quantity(
							dialog, selected_row, dialog.cfg_pending_wip_qty, consumption_entry
						);
					}
					if (held) {
						dialog.cfg_held_wip_scan = null;
						return route_classified_wip_scan(
							dialog, held.value, held.classification, pending_wip, selected_row
						);
					}
				}
				else frappe.show_alert({ message: __("That WIP material row number is not available."), indicator: "orange" });
				return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			}
			if (command === "CFG:CMD:NO_SOURCE") {
				if (pending_wip.length > 1 && !dialog.cfg_wip_row_explicit) {
					frappe.throw(__("Scan a numbered Select command before No Source when more than one WIP material row is pending."));
				}
				if (row?.tag_required) frappe.throw(__("This Item requires a source Stock Tag."));
				dialog.cfg_wip_erp_only = true;
				await dialog.set_value("wip_source_scan", "");
				if (dialog.cfg_pending_wip_bin_scan) {
					const held_bin = dialog.cfg_pending_wip_bin_scan;
					dialog.cfg_pending_wip_bin_scan = null;
					return route_classified_wip_scan(
						dialog, held_bin.value, held_bin.classification, pending_wip, row
					);
				}
				frappe.show_alert({ message: __("ERP-only source selected; scan the reusable WIP Bin."), indicator: "blue" });
				return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			}
			const response = await frappe.call({
				method: "cfg_kanban.services.production_trace.classify_wip_trace_scan",
				args: { stock_entry: dialog.cfg_trace_plan.stock_entry, scan_value: value,
					operator_session_token: state.session_token,
					kanban_card: state.context.card.name },
			});
			const classification = response.message || {};
			const candidates = classification.candidate_rows || [];
			if (!candidates.length) {
				frappe.throw(__(classification.message || "The scanned tag does not match a pending WIP material row."));
			}
			let matched_row = candidates.length === 1
				? pending_wip.find((candidate) => candidate.row_name === candidates[0]) : null;
			if (!matched_row && (dialog.cfg_wip_row_explicit || dialog.get_value("wip_source_scan"))) {
				const current = operator_wip_row(pending_wip, dialog.get_value("wip_bin_row"));
				if (current && candidates.includes(current.row_name)) matched_row = current;
			}
			if (!matched_row) {
				dialog.cfg_held_wip_scan = { value, classification };
				const numbers = candidates.map((row_name) =>
					pending_wip.findIndex((candidate) => candidate.row_name === row_name) + 1
				).filter((number) => number > 0);
				frappe.show_alert({
					message: __("Tag {0} matches material rows {1}. Scan CFG:SELECT:n to choose; this tag is held and will continue automatically.",
						[classification.handling_unit_id || value, numbers.join(", ")]),
					indicator: "orange",
				}, 8);
				return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
			}
			return route_classified_wip_scan(
				dialog, value, classification, pending_wip, matched_row
			);
		}
		const actual_quantity = /^CFG:QTY:MATERIAL:([+]?\d+(?:\.\d+)?)$/i.exec(command);
		if (actual_quantity) {
			const value = actual_quantity[1];
			await dialog.set_value("input_qty", value.startsWith("+") ? Number(dialog.get_value("input_qty") || 0)+Number(value) : Number(value));
			return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(),80);
		}
		const pending_inputs = (dialog.cfg_trace_plan?.rows || []).filter((row) =>
			row.direction === "Input" && row.tagging_available && row.remaining_qty > 0.000001);
		const pending_outputs = (dialog.cfg_trace_plan?.rows || []).filter((row) =>
			row.direction === "Output" && row.tagging_available && row.remaining_qty > 0.000001);
		let scan_direction = pending_inputs.length ? "Input" : "Output";
		if (pending_inputs.length && pending_outputs.length) {
			const response = await frappe.call({
				method: "cfg_kanban.services.production_trace.classify_trace_scan",
				args: { stock_entry: dialog.cfg_trace_plan.stock_entry, scan_value: value,
					operator_session_token: state.session_token,
					kanban_card: state.context.card.name },
			});
			scan_direction = response.message?.direction;
		}
		if (scan_direction === "Input" && pending_inputs.length) {
			await dialog.set_value("input_scan", value);
			return dialog.get_field("allocate_input").$input.trigger("click");
		}
		if (scan_direction === "Output" && pending_outputs.length) {
			await dialog.set_value("output_scan", value);
			return stage_operator_output_tag(
				dialog, dialog.cfg_trace_plan.stock_entry, dialog.cfg_trace_reload,
				pending_outputs
			);
		}
		frappe.show_alert({ message: __("No physical tag is required at the current material stage."), indicator: "orange" });
		window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
	}

	async function arm_operator_wip_quantity(dialog, row, qty, force_consumption = false) {
		if (!row || !["Load", "Consume"].includes(row.wip_bin_action)) {
			frappe.throw(__("Select a pending WIP material row before scanning its quantity."));
		}
		const consuming = force_consumption || row.wip_bin_action === "Consume";
		const loose = !consuming && row.wip_bin_mode === "Loose Multi-Item";
		if (!(qty > 0) || qty > Number(row.wip_bin_remaining_qty) + 0.000001) {
			frappe.throw(__("Material quantity must be above zero and no more than the remaining {0} {1}.",
				[row.wip_bin_remaining_qty, row.stock_uom]));
		}
		if (!consuming && !loose && !row.allow_supervisor_partial_exception) {
			frappe.throw(__("This Standard Quantity WIP Bin Pool does not allow partial-bin exceptions. Scan the bin without a Material Quantity command."));
		}
		if (!loose && (!consuming || row.require_full_bin_consumption) &&
			!dialog.cfg_trace_plan?.can_approve_partial_wip_bin) {
			frappe.throw(__("Switch to a Supervisor QR with Override permission before setting a partial-bin quantity."));
		}
		dialog.cfg_pending_wip_qty = qty;
		dialog.cfg_wip_partial_qty = qty;
		await dialog.set_value("wip_partial_qty", qty);
		if (Math.abs(qty - Number(row.wip_bin_remaining_qty)) < 0.000001 &&
			!dialog.get_value("wip_partial_reason")) {
			await dialog.set_value("wip_partial_reason",
				__("Final ERP material row remainder does not fill the standard WIP bin"));
		}
		frappe.show_alert({ message: consuming
			? __("Actual consumption {0} {1} armed for {2}. Scan its Ready WIP Bin.",
				[qty, row.stock_uom, row.item_code])
			: loose
				? __("Loose WIP load {0} {1} armed for {2}. Scan its source tag when required, then the Loose WIP Bin.",
					[qty, row.stock_uom, row.item_code])
				: __("Partial Standard WIP quantity {0} {1} armed for {2}. Confirm the exception reason, then scan the required tag(s).",
					[qty, row.stock_uom, row.item_code]), indicator: loose ? "blue" : "orange" });
	}

	async function select_operator_wip_row(dialog, rows, row) {
		const index = rows.findIndex((candidate) => candidate.row_name === row.row_name);
		if (index < 0) frappe.throw(__("The matched WIP material row is no longer pending."));
		const option = operator_wip_row_option(row, index);
		if (dialog.get_value("wip_bin_row") !== option) {
			dialog.cfg_setting_wip_row = true;
			try {
				await dialog.set_value("wip_bin_row", option);
			} finally {
				dialog.cfg_setting_wip_row = false;
			}
		}
		if (dialog.cfg_pending_wip_qty) {
			await arm_operator_wip_quantity(
				dialog, row, dialog.cfg_pending_wip_qty,
				dialog.cfg_trace_plan?.purpose === "Material Consumption for Manufacture"
			);
		}
		await refresh_wip_partial_controls(
			dialog, rows,
			dialog.cfg_trace_plan?.purpose === "Material Consumption for Manufacture"
		);
	}

	async function route_classified_wip_scan(dialog, value, classification, rows, row) {
		await select_operator_wip_row(dialog, rows, row);
		// A unique physical identity match is as authoritative as a numbered Select scan.
		// This also lets an Optional-tag row accept No Source after its bin selected the row.
		dialog.cfg_wip_row_explicit = true;
		if (classification.scan_kind === "Source Stock Tag") {
			if (dialog.cfg_trace_plan?.purpose === "Material Consumption for Manufacture" ||
				row.wip_bin_action === "Consume") {
				frappe.throw(__("Consumption requires the Ready WIP Bin tag, not its original source Stock Tag."));
			}
			if (row.tag_policy === "No Physical Tag") {
				frappe.throw(__("Item {0} uses ERP-only source stock; scan No Source, then the WIP Bin.", [row.item_code]));
			}
			dialog.cfg_wip_erp_only = false;
			await dialog.set_value("wip_source_scan", value);
			const held_bin = dialog.cfg_pending_wip_bin_scan;
			if (held_bin && (held_bin.classification?.candidate_rows || []).includes(row.row_name)) {
				dialog.cfg_pending_wip_bin_scan = null;
				return route_classified_wip_scan(
					dialog, held_bin.value, held_bin.classification, rows, row
				);
			}
			frappe.show_alert({
				message: __("Source tag {0} matched {1}. Now scan its {2} WIP Bin.",
					[classification.handling_unit_id || value, row.item_code,
						row.wip_bin_mode === "Loose Multi-Item" ? "Loose" : "Standard Quantity"]),
				indicator: "blue",
			});
			return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
		}
		if (classification.scan_kind !== "WIP Bin") {
			frappe.throw(__(classification.message || "The scanned reusable container is not a WIP Bin."));
		}
		const consuming = dialog.cfg_trace_plan?.purpose ===
			"Material Consumption for Manufacture" || row.wip_bin_action === "Consume";
		if (!consuming && row.wip_bin_mode === "Loose Multi-Item" &&
			!Number(dialog.get_value("wip_partial_qty") || dialog.cfg_wip_partial_qty || 0)) {
			frappe.throw(__("Scan Material Quantity before loading a Loose Multi-Item WIP Bin."));
		}
		if (!consuming && row.tag_policy === "No Physical Tag") {
			dialog.cfg_wip_erp_only = true;
		}
		if (!consuming && !dialog.cfg_wip_erp_only && !dialog.get_value("wip_source_scan")) {
			dialog.cfg_pending_wip_bin_scan = { value, classification };
			frappe.show_alert({
				message: row.tag_required
					? __("{0} WIP Bin recognized for {1}. Scan the required source Stock Tag next; the bin scan is held.",
						[classification.bin_mode, row.item_code])
					: __("{0} WIP Bin recognized for {1}. Scan its source Stock Tag, or scan No Source for ERP-only stock; the bin scan is held.",
						[classification.bin_mode, row.item_code]),
				indicator: "blue",
			});
			return window.setTimeout(() => dialog.get_field("trace_scan").set_focus(), 80);
		}
		await dialog.set_value("wip_bin_scan", value);
		return allocate_operator_wip_bin(
			dialog, dialog.cfg_trace_plan.stock_entry, dialog.cfg_trace_reload,
			Boolean(Number(dialog.get_value("wip_partial_qty") || dialog.cfg_wip_partial_qty || 0))
		);
	}

	function operator_trace_row_option(row) {
		return `${row.row_name} :: ${row.item_code} :: ${row.remaining_qty} ${row.stock_uom}`;
	}

	function operator_wip_row_option(row, index) {
		const prefix = index === undefined ? "" : `${index + 1}. `;
		return `${prefix}${row.row_name} :: ${row.item_code} :: ${row.wip_bin_remaining_qty} ${row.stock_uom} remaining`;
	}

	function operator_wip_row(rows, value) {
		const normalized = String(value || "").replace(/^\d+\.\s*/, "");
		const name = operator_trace_row_name(normalized);
		return rows.find((row) => row.row_name === name);
	}

	function operator_wip_scanner_instruction(dialog, rows) {
		const row = operator_wip_row(rows, dialog.get_value("wip_bin_row")) || rows[0];
		if (!row) return __("Select a WIP material row.");
		if (dialog.cfg_trace_plan?.purpose === "Material Consumption for Manufacture" ||
			row.wip_bin_action === "Consume") {
			return __("Scan the READY reusable WIP Bin. Its Item, Warehouse, UOM, Batch, and exact ERP consumption row are resolved automatically. ERPNext stock changes only after submission.");
		}
		if (row.tag_policy === "No Physical Tag" || dialog.cfg_wip_erp_only) {
			return row.wip_bin_mode === "Loose Multi-Item"
				? __(`WIP row: ${row.item_code}. Scan an authorized LOOSE WIP Bin. It may already contain other allowed material for this Job Card.`)
				: __(`WIP row: ${row.item_code}. Scan an EMPTY reusable WIP Bin. ERPNext stock remains authoritative.`);
		}
		if (row.wip_bin_mode === "Loose Multi-Item") {
			return dialog.get_value("wip_source_scan")
				? __(`Source captured for ${row.item_code}. Now scan an authorized LOOSE WIP Bin for this Job Card.`)
				: __(`WIP row: ${row.item_code}. Scan its source Stock Tag, then scan an authorized LOOSE WIP Bin. Scan No Source only when this row allows optional tags.`);
		}
		return dialog.get_value("wip_source_scan")
			? __(`Source captured for ${row.item_code}. Now scan an EMPTY reusable WIP Bin.`)
			: __(`WIP row: ${row.item_code}. Scan its source Stock Tag, then scan the EMPTY reusable WIP Bin. Scan No Source only when this row allows optional tags.`);
	}

	async function allocate_operator_wip_bin(dialog, stock_entry, reload, partial = false) {
		const rows = (dialog.cfg_trace_plan?.rows || []).filter((row) =>
			row.direction === "Input" && row.wip_bin_required && row.wip_bin_remaining_qty > 0.000001);
		const row = operator_wip_row(rows, dialog.get_value("wip_bin_row")) || rows[0];
		if (!row) {
			frappe.throw(__("No pending WIP material row is available. Refresh the card before scanning again."));
		}
		const consuming = dialog.cfg_trace_plan?.purpose ===
			"Material Consumption for Manufacture" || row.wip_bin_action === "Consume";
		const method = consuming
			? "cfg_kanban.services.wip_bin_loads.allocate_consumption_bin"
			: "cfg_kanban.services.wip_bin_loads.allocate_transfer_bin";
		const args = {
			stock_entry, item_row: consuming ? null : row.row_name,
			reusable_bin_scan: dialog.get_value("wip_bin_scan"),
			operator_session_token: state.session_token, kanban_card: state.context.card.name,
			event_token: frappe.utils.get_random(24),
		};
		if (!consuming) {
			args.source_scan = dialog.cfg_wip_erp_only ? null : dialog.get_value("wip_source_scan");
		}
		if (partial) {
			args.actual_qty = Number(dialog.get_value("wip_partial_qty") || dialog.cfg_wip_partial_qty || 0);
			args.exception_reason = String(dialog.get_value("wip_partial_reason") || "").trim();
			const loose = !consuming && row.wip_bin_mode === "Loose Multi-Item";
			if (!args.actual_qty || (!loose && !args.exception_reason)) {
				frappe.throw(consuming
					? __("Enter the actual consumed quantity and adjustment reason.")
					: __("Enter the approved partial-bin quantity and supervisor exception reason."));
			}
		}
		const response = await frappe.call({ method, args, freeze: true,
			freeze_message: consuming ? __("Binding Ready WIP Bin to ERP consumption...")
				: __("Reserving source material and WIP Bin...") });
		const result = response.message || {};
		frappe.show_alert({ message: consuming
			? __("Ready WIP Bin linked to {0}: prepared {1}, consume {2}, return {3} {4}. ERP stock changes only after submission.",
				[result.item_code || row.item_code, result.prepared_qty || result.actual_qty || 0,
					result.consumed_qty || result.actual_qty || 0, result.return_qty || 0,
					result.stock_uom || row.stock_uom])
			: partial
				? __("Supervisor partial-bin exception recorded; ERP stock moves only after Stock Entry submission.")
				: __("WIP Bin allocated {0} / {1} {2}; ERP stock moves only after Stock Entry submission.",
					[result.actual_qty || 0, result.standard_qty || 0,
						result.stock_uom || row.stock_uom]), indicator: "green" });
		dialog.cfg_wip_erp_only = false;
		dialog.cfg_wip_row_explicit = false;
		dialog.cfg_pending_wip_qty = null;
		dialog.cfg_held_wip_scan = null;
		dialog.cfg_pending_wip_bin_scan = null;
		dialog.cfg_wip_partial_qty = 0;
		await dialog.set_value("wip_source_scan", "");
		await dialog.set_value("wip_bin_scan", "");
		await dialog.set_value("wip_partial_qty", 0);
		await dialog.set_value("wip_partial_reason", "");
		await reload();
	}

	function operator_trace_row_name(value) {
		return String(value || "").replace(/^\d+\.\s*/, "").split(" :: ")[0].trim();
	}

	function operator_trace_row(rows, value) {
		const name = operator_trace_row_name(value);
		return rows.find((row) => row.row_name === name);
	}

	async function stage_operator_output_tag(dialog, stock_entry, reload, candidates = null) {
		const outputs = candidates || (dialog.cfg_trace_plan?.rows || []).filter((row) =>
			row.direction === "Output" && row.tagging_available && row.remaining_qty > 0.000001);
		const row = operator_trace_row(outputs, dialog.get_value("output_row")) || outputs[0];
		if (!row) frappe.throw(__("No remaining ERP output row is available for this tag."));
		const option = operator_trace_row_option(row);
		if (dialog.get_value("output_row") !== option) await dialog.set_value("output_row", option);
		await frappe.call({ method: "cfg_kanban.services.production_trace.stage_output_tag", args: {
			stock_entry, item_row: row.row_name,
			scan_value: dialog.get_value("output_scan"), qty: dialog.get_value("output_qty"),
			handling_unit_type: dialog.get_value("handling_unit_type"),
			serial_numbers: dialog.get_value("output_serial_numbers"),
			operator_session_token: state.session_token, kanban_card: state.context.card.name,
		}, freeze: true, freeze_message: __("Staging production output tag...") });
		frappe.show_alert({ message: __("Output identity staged pending ERP submission"), indicator: "green" });
		await dialog.set_value("output_scan", "");
		await reload();
	}

	function operator_trace_summary(plan) {
		const e = frappe.utils.escape_html;
		const rows = (plan.rows || []).map((row) => `<tr><td>${e(row.direction)}</td>
			<td>${e(row.item_code)}</td><td>${e(row.batch_no || "-")}</td><td>${e(row.warehouse || "-")}</td>
			<td>${e(row.wip_bin_required ? __(`WIP Bin · ${row.tag_policy}`) : row.tag_policy)}</td>
			<td>${e(row.wip_bin_required ? row.wip_bin_allocated_qty : row.traced_qty)} / ${e(row.stock_qty)} ${e(row.stock_uom)}</td></tr>`).join("");
		return `<div class="alert alert-info"><strong>${e(plan.stock_entry)}</strong> · ${e(plan.purpose)} · ${e(plan.company)}<br>
			${__("Material Trace")}: ${e(plan.trace || __("Not created"))} · ${e(plan.trace_status)}</div>
			<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>
			<th>${__("Stage")}</th><th>${__("Item")}</th><th>${__("Batch")}</th><th>${__("Warehouse")}</th>
			<th>${__("Tag Policy")}</th><th>${__("Traced / ERP Qty")}</th></tr></thead><tbody>${rows}</tbody></table></div>
			<p class="text-muted">${__("No Physical Tag rows continue through normal ERPNext stock without operator scanning. ERPNext submission confirms every staged movement.")}</p>`;
	}

	function operator_trace_lines(plan) {
		const wip_loads = (plan.rows || []).flatMap((row) => (row.wip_bin_loads || []).map((load) => ({ ...load, item_code: row.item_code })));
		if (!(plan.lines || []).length && !wip_loads.length) return `<p class="text-muted">${__("No production tags or WIP Bins staged.")}</p>`;
		const e = frappe.utils.escape_html;
		const trace_rows = (plan.lines || []).map((line) => `<tr><td>${e(line.direction)}</td><td>${e(line.item_code)}</td>
			<td>${e(line.physical_container || line.handling_unit || line.pending_tag_code || "-")}</td><td>${e(line.qty)} ${e(line.stock_uom)}${line.serial_count ? `<br><small>${e(line.serial_count)} ${__("serials")}</small>` : ""}</td>
			<td>${e(line.status)}</td><td>${line.can_cancel ? `<button type="button" class="btn btn-xs btn-danger" data-cancel-operator-trace-line="${e(line.name)}">${__("Release Loaded Material")}</button>` : ""}</td></tr>`).join("");
		const consumption_plan = plan.purpose === "Material Consumption for Manufacture";
		const wip_rows = wip_loads.map((load) => {
			const quantity = consumption_plan
				? `<strong>${__("Prepared")}: ${e(load.actual_qty)} ${e(load.stock_uom)}</strong><br>
					<span class="text-success">${__("Actual Used")}: ${e(load.consumed_qty || 0)} ${e(load.stock_uom)}</span><br>
					<span class="text-warning">${__("Unused Return")}: ${e(load.return_qty || 0)} ${e(load.stock_uom)}</span>`
				: `${e(load.actual_qty)} ${e(load.stock_uom)}`;
			const consumption_reason = consumption_plan && load.consumption_reason
				? `<br><small>${__("Reason")}: ${e(load.consumption_reason)}</small>` : "";
			return `<tr><td>${consumption_plan ? __("WIP Bin Consumption") : __("WIP Bin")}${load.partial_exception ? `<br><span class="indicator-pill orange">${__("Supervisor Partial Exception")}</span>` : ""}</td><td>${e(load.item_code)}</td>
			<td>${e(load.reusable_bin)}${load.partial_exception ? `<br><small>${e(load.exception_reason || "")}</small><br><small>${e(load.approved_by_operator || load.approved_by || "")}</small>` : ""}${consumption_reason}</td><td>${quantity}</td><td>${e(load.status)}</td>
			<td>${["Transfer Draft", "Consumption Draft"].includes(load.status) ? `<button type="button" class="btn btn-xs btn-danger" data-cancel-wip-bin-load="${e(load.name)}" data-wip-bin-status="${e(load.status)}">${__("Cancel Loaded Material")}</button>` : ""}</td></tr>`;
		}).join("");
		return `<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr>
			<th>${__("Direction")}</th><th>${__("Item")}</th><th>${__("Tag")}</th><th>${__("Quantity")}</th>
			<th>${__("Status")}</th><th></th></tr></thead><tbody>${trace_rows}${wip_rows}</tbody></table></div>`;
	}

	function render_process_tasks(tasks) {
		if (!tasks.length) return;
		const e = frappe.utils.escape_html;
		const $section = $(`<div><h4>${__("Production Process Tasks")}</h4></div>`).appendTo($root);
		tasks.forEach((task) => {
			const reuse = task.reused_from_task
				? `<div class="text-success"><small>${__("Valid completion reused from")}: ${e(task.reused_from_task)}</small></div>` : "";
			const qc = task.qc_controlled ? `<div><small>${__("QC")}: <strong>${e(task.qc_result || "Pending")}</strong>${task.sample_id ? ` · ${__("Sample")}: ${e(task.sample_id)}` : ""}</small></div>` : "";
			const $row = $(`<div class="frappe-card p-3 mb-2" data-live-focus="task:${e(task.name)}"><div class="row align-items-center">
				<div class="col-md-4"><strong>${e(task.sequence)}. ${e(task.task_name)}</strong><br>
					<small>${e(task.task_type || "")} · ${e(task.trigger_point || "")}</small>
					${task.linked_operation ? `<div class="text-muted">${__("Operation")}: ${e(task.linked_operation)}</div>` : ""}${qc}${reuse}</div>
				<div class="col-md-2"><span class="indicator-pill ${indicator(task.status)}">${e(task.status)}</span></div>
				<div class="col-md-3">${task.workstation ? `${__("Workstation")}: ${e(task.workstation)}` : ""}
					${task.valid_until ? `<br><small>${__("Valid until")}: ${e(task.valid_until)}</small>` : ""}</div>
				<div class="col-md-3 text-right cfg-task-actions"></div>
			</div></div>`).appendTo($section);
			const $buttons = $row.find(".cfg-task-actions");
			if ((!task.resource_cycle||task.can_operate_resource_qc) && task.status === "Ready" && state.operator.permissions.task_start) {
				add_action($buttons, __("Start Task"), "btn-primary", () => process_task_dialog(task, "Start"));
			}
			if ((!task.resource_cycle||task.can_operate_resource_qc) && (!task.resource_cycle||task.status!=="Ready") && ["Ready", "In Progress"].includes(task.status) && state.operator.permissions.task_complete) {
				add_action($buttons, __("Complete Task"), "btn-success", () => process_task_dialog(task, "Complete"));
			}
			if ((!task.resource_cycle||task.can_operate_resource_qc) && task.status === "Awaiting Verification" && state.operator.permissions.task_verify) {
				add_action($buttons, __("Verify Task"), "btn-warning", () => process_task_dialog(task, "Verify"));
			}
			if ((!task.resource_cycle||task.can_operate_resource_qc) && task.status === "Blocked" && task.qc_controlled && state.operator.permissions.task_verify) {
				add_action($buttons, __("Authorise Retest"), "btn-warning", () => authorize_qc_retest(task));
			}
		});
	}

	async function authorize_qc_retest(task,resourceScan=null) {
        if(task.resource_cycle){
            if(!resourceScan){const data=await frappe.call({method:'cfg_kanban.api.process_task.get_task_form',args:{task_name:task.name,capture_on:'Verify',operator_session_token:state.session_token}});resourceScan='CFG:RESOURCE:'+data.message.production_context.production_resource;}
            const fields=[{fieldname:'reason',label:__('Retest Reason / Corrective Action'),fieldtype:'Small Text',reqd:1},
                {fieldname:'qc_scanner_guide',fieldtype:'HTML'},{fieldname:'scanner_command',label:__('Scanner Input'),fieldtype:'Data'}];
            const dialog=new frappe.ui.Dialog({title:__('Authorise Controlled Occupancy QC Retest'),fields,primary_action_label:__('Authorise'),primary_action:async values=>{
                try{await frappe.call({method:'cfg_kanban.api.process_task.authorize_retest',args:{task_name:task.name,reason:values.reason,operator_session_token:state.session_token},freeze:true});dialog.hide();if(resourceScan)await open_production_resource(resourceScan);}
                finally{if(dialog.$wrapper.is(':visible'))dialog.get_field('scanner_command').set_focus();}
            }});dialog.show();bind_resource_qc_scanner(dialog,fields);return;
        }
		frappe.prompt([{ fieldname: "reason", label: __("Retest Reason / Corrective Action"), fieldtype: "Small Text", reqd: 1 }],
			async (values) => {
				await frappe.call({ method: "cfg_kanban.api.process_task.authorize_retest", args: {
					task_name: task.name, reason: values.reason, operator_session_token: state.session_token,
				}, freeze: true });
				await load_card(state.context.card.qr_code);
			}, __("Authorise Controlled QC Retest"), __("Authorise"));
	}

	async function process_task_dialog(task, action) {
		const response = await frappe.call({ method: "cfg_kanban.api.process_task.get_task_form", args: {
			task_name: task.name, capture_on: action, operator_session_token: state.session_token,
		} });
		const details = response.message.task;
		const context = response.message.production_context || {};
		const definitions = response.message.fields || [];
		const initial_media = response.message.media || [];
		const checklist = (details.checklist || "").split("\n").map((item) => item.trim()).filter(Boolean);
		const fields = [
			{ fieldtype: "HTML", options: `<div class="alert alert-info"><strong>${frappe.utils.escape_html(details.task_name)}</strong><br>
				${__("Item")}: <b>${frappe.utils.escape_html(context.item_code || "-")}</b> · ${__("Batch")}: <b>${frappe.utils.escape_html(context.batch_no || "-")}</b><br>
				${__("Cycle")}: ${frappe.utils.escape_html(context.cycle || "-")} · ${__("Work Order")}: ${frappe.utils.escape_html(context.work_order || "-")} · ${__("Operation")}: ${frappe.utils.escape_html(context.operation || "-")}</div>` },
			...(details.qc_controlled && action === "Complete" ? [
				{ fieldname: "sample_id", label: __("Sample ID"), fieldtype: "Data", reqd: 1, default: details.sample_id || details.name },
				{ fieldname: "qc_result", label: __("QC Result"), fieldtype: "Select", reqd: 1,
					options: details.allow_conditional_release ? "Pass\nFail\nConditional Release" : "Pass\nFail" },
				{ fieldname: "qc_reference", fieldtype: "HTML", options: `<p><b>${__("Test Method")}</b>: ${frappe.utils.escape_html(details.test_method || "-")}<br><b>${__("Specification")}</b>: ${frappe.utils.escape_html(details.specification_reference || "-")}</p>` },
				{ fieldname: "qc_disposition_notes", label: __("QC Disposition / Hold Notes"), fieldtype: "Small Text" },
			] : []),
			...checklist.map((item, index) => ({ fieldname: `check_${index}`, label: item, fieldtype: "Check",
				reqd: action === "Complete" })),
			...definitions.map(dialog_field),
			{ fieldtype: "Section Break", label: __("Private QC / Process Evidence") },
			{ fieldname: "process_media", fieldtype: "HTML", options: process_media_html(initial_media, action !== "Verify", details.status === "In Progress") },
			{ fieldname: "notes", label: __("Notes"), fieldtype: "Small Text" },
		];
        if(details.resource_cycle)fields.push({fieldname:'qc_scanner_guide',fieldtype:'HTML'},
            {fieldname:'scanner_command',label:__('Scan a field choice and value, Confirm or Cancel'),fieldtype:'Data'});
		const method = { Start: "start", Complete: "complete", Verify: "verify" }[action];
		const dialog = new frappe.ui.Dialog({ title: __(`${action} Process Task`), fields,
			primary_action_label: __(action), primary_action: async (values) => {
				const dynamic_values = visible_dynamic_definitions(definitions, values).map((definition) => ({ field_key: definition.field_key,
					label: definition.label, field_type: definition.field_type,
					value: values[`dynamic_${definition.field_key}`], unit: definition.unit }));
				const checklist_results = checklist.map((item, index) => ({ item, completed: values[`check_${index}`] ? 1 : 0 }));
				const args = {
					task_name: task.name, operator_session_token: state.session_token,
					values: dynamic_values, notes: values.notes,
				};
				if (details.qc_controlled && action === "Complete") Object.assign(args, {
					sample_id: values.sample_id, qc_result: values.qc_result,
					qc_disposition_notes: values.qc_disposition_notes,
				});
				if (action === "Complete") args.checklist_results = checklist_results;
                try{
                    await frappe.call({ method: `cfg_kanban.api.process_task.${method}`, args, freeze: true });
                    dialog.hide();
                    if(details.resource_cycle)await open_production_resource('CFG:RESOURCE:'+context.production_resource);
                    else await load_card(state.context.card.qr_code);
                }finally{if(details.resource_cycle&&dialog.$wrapper.is(':visible'))dialog.get_field('scanner_command').set_focus();}
			} });
		dialog.show();
		configure_dynamic_visibility(dialog, definitions);
		bind_process_media(dialog, task, action, initial_media);
        if(details.resource_cycle)bind_resource_qc_scanner(dialog,fields);
	}

    function bind_resource_qc_scanner(dialog,fields){
        let page=0,selected=null;
        const rows=()=>fields.filter(f=>f.fieldname&&f.fieldname!=='scanner_command'&&!f.read_only&&
            ['Data','Small Text','Text','Long Text','Float','Int','Check','Select','Link','Date','Datetime','Time'].includes(f.fieldtype)&&!dialog.get_field(f.fieldname)?.df?.hidden);
        const paint=()=>{
            const all=rows();page=Math.max(0,Math.min(page,Math.max(0,Math.ceil(all.length/10)-1)));
            const e=frappe.utils.escape_html;
            dialog.get_field('qc_scanner_guide').$wrapper.html(`<div class="alert alert-info">${__('Scanner ready: select a field, then scan its value. Checkboxes accept 1/0; QC Result accepts Pass/Fail or permitted Conditional Release. Confirm submits; Cancel exits. Next/Previous Material Choices pages fields.')}<br>${all.slice(page*10,page*10+10).map((f,i)=>`${i+1}. ${e(f.label)}${selected===f.fieldname?' ←':''}`).join(' · ')}</div>`);
        };
        dialog.cfg_require_prefixed_selection=true;
        dialog.cfg_numbered_selection_handler=index=>{const f=rows()[page*10+index];if(index>=0&&index<10&&f)selected=f.fieldname;paint();};
        dialog.cfg_raw_scanner_handler=async value=>{
            if(/^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.test(value)){page+=value.toUpperCase().includes(':NEXT_')?1:-1;paint();return;}
            const f=rows().find(f=>f.fieldname===selected);if(!f)return frappe.throw(__('Select the numbered visible field before scanning its value.'));
            if(/^CFG:/i.test(value))return frappe.throw(__('Scan a field value, Confirm or Cancel.'));
            let actual=value;
            if(f.fieldtype==='Check'){
                if(!/^(1|0|yes|no|true|false)$/i.test(value))return frappe.throw(__('Scan 1 or 0 for this checklist item.'));
                actual=/^(1|yes|true)$/i.test(value)?1:0;
            }else if(['Float','Int'].includes(f.fieldtype)){
                actual=Number(value);if(!Number.isFinite(actual)||f.fieldtype==='Int'&&!Number.isInteger(actual))return frappe.throw(__('Scan a valid numeric field value.'));
            }else if(f.fieldtype==='Select'){
                const choices=Array.isArray(f.options)?f.options:String(f.options||'').split('\n');
                actual=choices.find(x=>String(x.value??x).toLowerCase()===String(value).toLowerCase());
                if(actual===undefined)return frappe.throw(__('Scan one of the displayed allowed choices.'));
                actual=actual.value??actual;
            }
            await dialog.set_value(f.fieldname,actual);paint();
        };
        dialog.cfg_quantity_handler=async(qty,additive)=>{
            const f=rows().find(f=>f.fieldname===selected);if(!f||!['Float','Int'].includes(f.fieldtype))return frappe.throw(__('Select a numeric QC field before scanning its quantity.'));
            return dialog.cfg_raw_scanner_handler(String((additive?Number(dialog.get_value(selected)||0):0)+qty));
        };
        paint();bind_confirmation_scanner(dialog,true);
    }

	function process_media_html(rows, can_upload, can_camera) {
		return `<div class="cfg-task-media-evidence">${can_upload ? `<div class="cfg-media-actions">
			${can_camera ? `<label class="btn btn-primary cfg-process-camera-picker">${__("Take Timestamped Photo")}
				<input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" hidden></label>` : ""}
			<label class="btn btn-default cfg-process-file-picker">${__("Upload Photo / PDF / File")}
				<input type="file" accept="image/jpeg,image/png,image/webp,video/mp4,application/pdf" multiple hidden></label></div>
			<small class="text-muted">${can_camera ? __("Camera photos receive server time and device geolocation. Uploaded files remain unchanged.") : __("Start the task to enable timestamped camera capture. Existing files can still be uploaded.")}</small>` : ""}
			<div class="cfg-process-media-status mt-2"></div><div class="cfg-process-media-list mt-2">${process_media_rows(rows)}</div></div>`;
	}

	function process_media_rows(rows) {
		const e = frappe.utils.escape_html;
		if (!rows.length) return `<div class="text-muted">${__("No private evidence attached yet.")}</div>`;
		return rows.map((row) => `<div class="cfg-process-media-row" data-id="${e(row.media_id)}">
			<strong>${e(row.original_filename)}</strong><span><span class="indicator-pill green">${e(row.status)}</span>
			<button type="button" class="btn btn-default btn-sm cfg-open-process-media">${__("Open")}</button>
			<button type="button" class="btn btn-danger btn-sm cfg-remove-process-media">${__("Remove")}</button></span></div>`).join("");
	}

	function bind_process_media(dialog, task, action, initial_rows) {
		const $field = dialog.get_field("process_media").$wrapper;
		let rows = initial_rows || [];
		const refresh = () => {
			$field.find(".cfg-process-media-list").html(process_media_rows(rows));
			$field.find(".cfg-open-process-media").off("click").on("click", async function () {
				const response = await frappe.call({ method: "cfg_kanban.api.media.create_process_task_view_url", args: {
					task_name: task.name, media_id: $(this).closest(".cfg-process-media-row").data("id"), operator_session_token: state.session_token,
				} });
				window.open(response.message.url, "_blank", "noopener");
			});
			$field.find(".cfg-remove-process-media").off("click").on("click", function () {
				const media_id = $(this).closest(".cfg-process-media-row").data("id");
				frappe.confirm(__("Remove this accidental attachment? The audit record will be retained."), async () => {
					await frappe.call({ method: "cfg_kanban.api.media.archive_process_task_media", args: {
						task_name: task.name, media_id, operator_session_token: state.session_token,
					}, freeze: true });
					rows = rows.filter((row) => row.media_id !== media_id);
					refresh();
				});
			});
		};
		refresh();
		if (action === "Verify") return;
		const handle_upload = async (input, camera_capture) => {
			let files = Array.from(input.files || []);
			const $status = $field.find(".cfg-process-media-status");
			try {
				let capture_timestamp = null;
				let geotag = null;
				if (camera_capture) {
					geotag = await process_execution_geotag();
					const stamp = await frappe.call({ method: "cfg_kanban.api.media.get_process_task_camera_stamp", args: {
						task_name: task.name, operator_session_token: state.session_token,
					} });
					capture_timestamp = stamp.message.captured_at;
					files = [await stamp_process_photo(files[0], capture_timestamp, task.name, geotag)];
				}
				for (const file of files) {
					$status.html(`<div class="alert alert-info">${__("Uploading {0}", [frappe.utils.escape_html(file.name)])}</div>`);
					const auth = await frappe.call({ method: "cfg_kanban.api.media.create_process_task_upload_url", args: {
						task_name: task.name, original_filename: file.name, content_type: file.type,
						size_bytes: file.size, idempotency_key: frappe.utils.get_random(32),
						operator_session_token: state.session_token,
						capture_source: camera_capture ? "timestamped-camera" : "file-upload",
						capture_timestamp,
						latitude: geotag && geotag.latitude, longitude: geotag && geotag.longitude,
						location_accuracy: geotag && geotag.accuracy,
					} });
					if (!auth.message.already_available) {
						const upload = auth.message;
						const form = new FormData();
						Object.entries(upload.fields || {}).forEach(([key, value]) => form.append(key, value));
						form.append("file", file);
						const result = await fetch(upload.url, { method: upload.method, body: form });
						if (!result.ok) throw new Error(__("Private media upload failed with HTTP {0}", [result.status]));
						await frappe.call({ method: "cfg_kanban.api.media.confirm_process_task_upload", args: {
							task_name: task.name, media_id: upload.media_id, confirmation_token: upload.confirmation_token,
							operator_session_token: state.session_token,
						} });
					}
				}
				const response = await frappe.call({ method: "cfg_kanban.api.media.list_process_task_media", args: {
					task_name: task.name, operator_session_token: state.session_token,
				} });
				rows = response.message || [];
				refresh();
				$status.html(`<div class="alert alert-success">${__("Evidence uploaded and verified")}</div>`);
			} catch (error) {
				$status.html(`<div class="alert alert-danger">${frappe.utils.escape_html(error.message || __("Media upload failed"))}</div>`);
			} finally { input.value = ""; }
		};
		$field.find(".cfg-process-camera-picker input").on("change", function () { handle_upload(this, true); });
		$field.find(".cfg-process-file-picker input").on("change", function () { handle_upload(this, false); });
	}

	function process_execution_geotag() {
		if (!navigator.geolocation) return Promise.reject(new Error(__("This device does not provide geolocation.")));
		return new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(
			(position) => resolve({ latitude: position.coords.latitude, longitude: position.coords.longitude,
				accuracy: position.coords.accuracy }),
			() => reject(new Error(__("Location permission is required for timestamped task photos. Use Upload File for existing evidence."))),
			{ enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
		));
	}

	async function stamp_process_photo(file, captured_at, task_name, geotag) {
		const bitmap = await load_process_bitmap(file);
		const canvas = document.createElement("canvas");
		canvas.width = bitmap.width; canvas.height = bitmap.height;
		const context = canvas.getContext("2d");
		context.drawImage(bitmap, 0, 0);
		const font_size = Math.max(24, Math.round(canvas.width * 0.027));
		const padding = Math.round(font_size * 0.7);
		context.fillStyle = "rgba(0,0,0,0.72)";
		context.fillRect(0, canvas.height - font_size * 3.4, canvas.width, font_size * 3.4);
		context.fillStyle = "#fff"; context.font = `bold ${font_size}px Arial`;
		context.fillText(`${captured_at} · ${task_name}`, padding, canvas.height - font_size * 1.55);
		context.font = `${Math.round(font_size * 0.65)}px Arial`;
		context.fillText(`GPS ${geotag.latitude.toFixed(6)}, ${geotag.longitude.toFixed(6)} · ±${Math.round(geotag.accuracy)}m`, padding, canvas.height - font_size * 0.75);
		context.fillText("CFG Kanban execution capture · server time + device geolocation", padding, canvas.height - font_size * 0.18);
		const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
		if (bitmap.close) bitmap.close();
		if (!blob) throw new Error(__("The camera photo could not be timestamped."));
		const base = String(file.name || "photo").replace(/\.[^.]+$/, "");
		return new File([blob], `${base}-timestamped.jpg`, { type: "image/jpeg", lastModified: Date.now() });
	}

	async function load_process_bitmap(file) {
		if (window.createImageBitmap) return createImageBitmap(file);
		return new Promise((resolve, reject) => {
			const image = new Image();
			const url = URL.createObjectURL(file);
			image.onload = () => { URL.revokeObjectURL(url); resolve(image); };
			image.onerror = () => { URL.revokeObjectURL(url); reject(new Error(__("The selected image could not be read."))); };
			image.src = url;
		});
	}

	function render_summaries(summaries) {
		if (!summaries.length) return;
		const e = frappe.utils.escape_html;
		const $section = $(`<div><h4>${__("Operation Results")}</h4></div>`).appendTo($root);
		summaries.forEach((row) => $section.append(`<div class="frappe-card p-3 mb-2">
			<div class="row"><div class="col-md-3"><strong>${e(row.sequence)}. ${e(row.operation)}</strong><br><small>${e(row.execution_mode)}</small></div>
			<div class="col-md-2"><span class="indicator-pill ${indicator(row.status)}">${e(row.status)}</span></div>
			<div class="col-md-2">${__("Lanes")}: ${e(row.completed_execution_count || 0)} / ${e(row.execution_count || 0)}<br>${__("Allocated")}: ${e(row.allocated_qty || 0)}</div>
			<div class="col-md-3">${__("Combined Good")}: ${e(row.good_qty || 0)} / ${e(row.target_qty || 0)}<br>${__("Reject")}: ${e(row.reject_qty || 0)}</div>
			<div class="col-md-2">${__("Released")}: ${e(row.released_qty || 0)}<br>${__("Input")}: ${e(row.input_available_qty || 0)}</div></div>
		</div>`));
	}

	async function consume_card(scanner_mode = false) {
		if (!state.context || !state.context.card) {
			return scanner_command_message(__("Scan a Kanban card first."));
		}
		const card = state.context.card;
		if (state.context.cycle || card.current_state !== "Available" ||
			!state.operator.permissions.consume) {
			return scanner_command_message(__("The selected Card is not available for activation by this operator."));
		}
		if (["Process Kanban", "Station Kanban"].includes(card.card_type)) {
			return propose_runtime_selection(card, scanner_mode);
		}
		const response = await frappe.call({
			method: "cfg_kanban.api.scan.scan",
			args: { token: card.qr_code, action: "consume", event_token: frappe.utils.get_random(16),
				operator_session_token: state.session_token },
			freeze: true,
			freeze_message: __("Creating Kanban signal..."),
		});
		if (response.message?.purchase_execution) window.cfg_purchase_feedback.show(response.message, {modal:false});
		else frappe.show_alert({ message: __("Kanban signal created"), indicator: "green" });
		await load_card(card.qr_code);
	}

	async function propose_runtime_selection(card, scanner_mode = false, crew_first = false,
		crew_initial_command = null) {
		const response = await frappe.call({
			method: "cfg_kanban.api.operator.preview_runtime_selection",
			args: { card_name: card.name, operator_session_token: state.session_token }, freeze: true,
			freeze_message: __("Finding eligible production work..."),
		});
		let proposal = response.message;
		const candidate_options = proposal.candidates.map((candidate) => ({
			label: candidate.label, value: candidate.job_card,
		}));
		const numbered_candidates = `<div class="alert alert-info"><strong>${__("Scanner choices")}</strong><br>${
			candidate_options.map((candidate, index) => `${index + 1}. ${frappe.utils.escape_html(candidate.label)}`).join("<br>")
		}</div>`;
		let dialog;
		const proposal_html = (value) => `<div class="mb-3">
			<b>${__("Item")}</b>: ${frappe.utils.escape_html(value.item_code || card.item_code)}<br>
			<b>${__("Recommendation Basis")}</b>: ${frappe.utils.escape_html(value.selection_basis || "-")}
			${value.selection_basis === "Supervisor Dispatch Queue" ? ` · ${__("Queue")} #${value.selection_rank}` : ""}<br>
			<b>${__("Work Order")}</b>: ${document_link("work-order", value.work_order)} · ${frappe.utils.escape_html(value.work_order_status)}<br>
			<b>${__("Job Card")}</b>: ${document_link("job-card", value.job_card)} · ${frappe.utils.escape_html(value.job_card_status)}
			${value.is_recommended ? `<span class="indicator-pill green ml-2">${__("Recommended")}</span>` : `<span class="indicator-pill orange ml-2">${__("Override")}</span>`}<br>
			<b>${__("Operation / Workstation")}</b>: ${frappe.utils.escape_html(value.operation)} / ${frappe.utils.escape_html(value.workstation || "-")}<hr>
			<b>${__("Nominal Card Qty")}</b>: ${value.nominal_qty}<br>
			<b>${__("Remaining Job Card Demand")}</b>: ${value.remaining_job_card_qty}<br>
			<b>${__("Available Input")}</b>: ${value.available_input_qty}<br>
			<h4>${__("Effective Cycle Qty")}: ${value.effective_cycle_qty}</h4>
			${value.short_cycle_reason ? `<div class="text-warning"><b>${__("Short cycle")}</b>: ${frappe.utils.escape_html(value.short_cycle_reason)}</div>` : ""}</div>`;
		const refresh_runtime_crew = async () => {
			const job_card = dialog.get_value("selected_job_card") || proposal.job_card;
			const response = await frappe.call({ method: "cfg_kanban.api.operator.get_runtime_crew_panel", args: {
				card_name: card.name, job_card, operator_session_token: state.session_token,
			} });
			dialog.cfg_runtime_crew_panel = response.message;
			const panel = response.message;
			const colour = !panel.configured ? "blue" : panel.allowed ? "green" : "red";
			const label = !panel.configured ? __("No crew restriction") : panel.allowed ? __("Crew ready") : __("Crew setup required");
			const detail = (panel.findings || []).map((row) => frappe.utils.escape_html(row.message || row.code)).join("<br>");
			dialog.get_field("crew_readiness").$wrapper.html(`<div class="alert alert-${colour === "green" ? "success" : colour === "red" ? "danger" : "info"} py-2">
				<strong>${label}</strong> · ${frappe.utils.escape_html(panel.execution.workstation || "-")}<br>
				<small>${detail || __("This selected work can continue without a configured crew policy.")}</small></div>`);
			return panel;
		};
		const open_runtime_crew = async (initial_command = null) => {
			const job_card = dialog.get_value("selected_job_card") || proposal.job_card;
			await open_crew_control(
				{ name: null }, initial_command,
				{ runtime: { card_name: card.name, job_card }, return_dialog: dialog,
					on_close: refresh_runtime_crew }
			);
		};
		dialog = new frappe.ui.Dialog({
			title: __("Confirm Runtime Allocation"),
			fields: [
				{ fieldname: "numbered_candidates", fieldtype: "HTML", options: numbered_candidates },
				{ fieldname: "selected_job_card", label: __("Eligible Work Order / Job Card"), fieldtype: "Select",
					options: candidate_options, default: proposal.recommended_job_card, reqd: 1,
					description: __("An audited supervisor dispatch sequence for this workstation is selected first. Otherwise the Operation Profile runtime rule applies. Only item-, operation-, company-, status-, input-, and workstation-eligible choices are listed."),
					onchange: async () => {
						if (!dialog) return;
						const selected = dialog.get_value("selected_job_card");
						if (!selected) return;
						const changed = await frappe.call({ method: "cfg_kanban.api.operator.preview_runtime_selection",
							args: { card_name: card.name, job_card: selected,
								operator_session_token: state.session_token } });
						proposal = changed.message;
						dialog.fields_dict.proposal_html.$wrapper.html(proposal_html(proposal));
						dialog.set_df_property("override_reason", "reqd", !proposal.is_recommended);
						dialog.set_df_property("override_reason", "hidden", proposal.is_recommended);
						await refresh_runtime_crew();
					},
				},
				{ fieldname: "proposal_html", fieldtype: "HTML", options: proposal_html(proposal) },
				{ fieldname: "crew_readiness", fieldtype: "HTML" },
				{ fieldname: "override_reason", label: __("Override Reason"), fieldtype: "Small Text", hidden: 1,
					description: __("Required when the operator chooses a different eligible option from the system recommendation.") },
				{ fieldname: "confirmation", label: __("Operator Confirmation / Notes"), fieldtype: "Small Text", reqd: 1,
					default: __("Operator confirmed runtime allocation from the Kanban panel"),
					description: proposal.short_cycle ? __("Confirm that the reduced quantity and reason are understood.") : __("Confirm the proposed Work Order, Job Card, and quantity.") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan a numbered choice, Crew Controls, Confirm / Submit, or Cancel. Crew action labels remain active inside Crew Controls.") },
			],
			primary_action_label: __("Confirm and Allocate"),
			primary_action: async (values) => {
				const crew = await refresh_runtime_crew();
				if (crew.configured && !crew.allowed) {
					frappe.show_alert({ message: __("Set the required Workstation Crew before allocating this Card."), indicator: "orange" });
					return window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
				}
				await frappe.call({ method: "cfg_kanban.api.operator.confirm_runtime_selection", args: {
					card_name: card.name, job_card: values.selected_job_card,
					confirmation: values.confirmation, override_reason: values.override_reason,
					operator_session_token: state.session_token,
				}, freeze: true, freeze_message: __("Allocating production work...") });
				dialog.hide();
				await load_card(card.qr_code);
			},
		});
		dialog.show();
		const $crew = $(`<button class="btn btn-default mr-2">${__("Crew Controls")}</button>`);
		$crew.on("click", () => open_runtime_crew());
		dialog.get_primary_btn().before($crew);
		dialog.cfg_raw_scanner_handler = async (raw_value) => {
			const command = String(raw_value || "").trim().toUpperCase();
			if (command === "CFG:CMD:CREW" || command.startsWith("CFG:CMD:CREW_")) {
				return open_runtime_crew(command === "CFG:CMD:CREW" ? null : command);
			}
			frappe.show_alert({ message: __("Scan a Crew command, Confirm / Submit, Cancel, or a numbered choice."), indicator: "orange" });
		};
		bind_confirmation_scanner(dialog, true,
			candidate_options.map((row) => row.value), "selected_job_card");
		await refresh_runtime_crew();
		if (crew_first && candidate_options.length === 1) {
			await open_runtime_crew(crew_initial_command);
		}
	}

	function render_job_role_coverage(role_coverage) {
		if (!role_coverage?.configured) return;
		const e = frappe.utils.escape_html;
		const colour = role_coverage.status === "Compliant" ? "green" :
			role_coverage.status === "Attention" ? "red" : "orange";
		const rows = (role_coverage.requirements || []).map((row) => {
			const people = (row.assignments || [])
				.map((assignment) => assignment.employee_name || assignment.employee)
				.join(", ") || __("Awaiting eligible active assignment");
			return `<div class="col-md-6 mb-2"><strong>${e(row.assignment_type)}</strong>
				<span class="indicator-pill ${row.missing_count ? "orange" : "green"}">${e(row.assigned_count)} / ${e(row.required_count)}</span>
				<br><small>${e(people)}</small></div>`;
		}).join("");
		$(`<div class="frappe-card p-3 mb-3" data-live-focus="job-role-coverage">
			<div class="d-flex justify-content-between align-items-center mb-2">
				<strong>${__("Job Role Coverage")}</strong>
				<span class="indicator-pill ${colour}">${e(role_coverage.status)}</span>
			</div>
			<div class="text-muted mb-2">${e(role_coverage.summary || "")}</div>
			<div class="row">${rows}</div>
			<small class="text-muted">${__("Advisory visibility only in P07-0B1; missing coverage does not block production actions.")}</small>
		</div>`).appendTo($root);
	}

	function render_executions(executions) {
		if (!executions.length) return;
		const e = frappe.utils.escape_html;
		const $section = $(`<div><div class="d-flex justify-content-between align-items-center mb-2">
			<h4 class="mb-0">${__("Job Card Execution Lanes")}</h4><div class="cfg-correction-actions"></div></div></div>`).appendTo($root);
		add_action($section.find(".cfg-correction-actions"), __("Report Correction"), "btn-warning",
			() => correction_request_dialog(crew_execution_context().name));
		const correction_requests = state.context?.correction_requests || [];
		if (correction_requests.length) {
			const latest = correction_requests[0];
			const colour = latest.status === "Resolved" ? "green" : latest.status === "Rejected" ? "grey" :
				latest.status === "ERP Correction Required" ? "red" : "orange";
			$section.append(`<div class="alert alert-${colour === "green" ? "success" : colour === "red" ? "danger" : "warning"} py-2 mb-3">
				<strong>${__("Latest Correction Request")}: ${e(latest.name)}</strong> ·
				<span class="indicator-pill ${colour}">${e(latest.status)}</span><br>
				<small>${e(latest.correction_category)} · ${e(latest.reason)}</small></div>`);
		}
		const ownership = state.context?.job_ownership;
		if (ownership?.enabled) {
			const colour = ownership.owner ? "green" : ownership.eligible_to_accept ? "orange" : "red";
			const owner_text = ownership.owner
				? `${ownership.owner_name || ownership.owner} · ${ownership.required_job_code}`
				: ownership.eligible_to_accept
					? `${__("You are eligible to accept ownership")} · ${ownership.required_job_code}`
					: `${__("Eligible operator required")} · ${ownership.required_job_code}`;
			const $ownership_banner = $(`<div class="alert alert-${colour === "green" ? "success" : colour === "orange" ? "warning" : "danger"} py-2 mb-3">
				<strong>${__("Cycle Operator-in-Charge")}</strong><br>${e(owner_text)}
				${ownership.owner ? `<br><small>${__("Other authorized operators may still participate as assistants, trainers, or supervisors without replacing the owner.")}</small>` : ""}
			</div>`).appendTo($section);
			if (!ownership.owner && ownership.eligible_to_accept && state.operator.permissions.start) {
				add_action($ownership_banner, __("Accept Ownership"), "btn-primary mt-2", async () => {
					await frappe.call({
						method: "cfg_kanban.api.operator.accept_job_ownership",
						args: { execution_name: executions[0].name,
							operator_session_token: state.session_token },
						freeze: true,
						freeze_message: __("Accepting Cycle ownership..."),
					});
					frappe.show_alert({ message: __("Cycle ownership accepted"), indicator: "green" });
					await load_card(state.context.card.qr_code);
				});
			}
			if (ownership.owner && ownership.transfer?.available && ownership.transfer_execution) {
				add_action($ownership_banner, __("Transfer Owner"), "btn-warning mt-2", () =>
					open_job_ownership_transfer(ownership.transfer_execution));
			} else if (ownership.owner && ownership.transfer && !ownership.transfer.available) {
				$ownership_banner.append(`<br><small class="text-muted">${e(ownership.transfer.reason || __("Controlled ownership transfer is not configured for this Cycle snapshot."))}</small>`);
			}
		}
		executions.forEach((row) => {
			const certificate = row.certificate_control || {};
			const crew = row.crew || {};
			const crew_colour = crew.compliance_status === "Compliant" ? "green" :
				crew.compliance_status === "Hold" ? "red" : crew.session ? "blue" : "grey";
			const crew_text = crew.session
				? `${crew.main_employee_name || crew.main_employee || __("Crew active")} · ${__("Active")}: ${crew.active_count || 0} · ${__("Break")}: ${crew.break_count || 0}`
				: __("No active workstation crew");
			const $row = $(`<div class="frappe-card p-3 mb-2" data-live-focus="execution:${e(row.name)}">
				<div class="row align-items-center">
				<div class="col-md-3"><strong>${e(row.sequence)}.${e(row.lane_sequence || 1)} ${e(row.operation)}</strong><div class="text-muted">${e(row.workstation || "")}</div>
					<small>${__("Job Card")}: ${document_link("job-card", row.job_card)}</small>
					${status_line(row.job_card_status, row.job_card_docstatus)}
					<small>${__("ERP completed")}: ${e(row.job_card_completed_qty || 0)} / ${e(row.job_card_target_qty || 0)}</small>
					${(row.good_qty || 0) > (row.job_card_completed_qty || 0) ? `<div class="text-warning"><small>${__("Kanban progress is awaiting ERP Job Card entry")}</small></div>` : ""}</div>
				<div class="col-md-2"><span class="indicator-pill ${indicator(row.status)}">${e(row.status)}</span></div>
				<div class="col-md-3">${__("Allocated")}: ${e(row.allocated_qty || row.target_qty || 0)}<br>${__("Good")}: ${e(row.good_qty || 0)}<br>${__("Released")}: ${e(row.released_qty || 0)}<br><small>${__("Completion")}: ${e(row.completion_rule || "Full Qty")}</small></div>
				<div class="col-md-4 text-right cfg-execution-actions"></div>
				</div></div>`).appendTo($section);
			if (certificate.enabled) {
				const certificate_colour = certificate.gate_status === "Passed" ? "green" :
					certificate.gate_status === "Failed" ? "red" : "orange";
				$row.append(`<div class="mt-2 px-2 py-1 border rounded">
					<small><strong>${__("Process Certificate")}</strong> ·
					<span class="indicator-pill ${certificate_colour}">${e(certificate.gate_status || "Pending")}</span>
					${certificate.result_certificate_set ? ` · ${document_link("cfg-process-certificate-set", certificate.result_certificate_set)}` :
						` · ${__("Scan certified material through the normal Material Run when required.")}`}</small>
				</div>`);
			}
			$(`<div class="cfg-execution-crew-strip ${crew_colour}">
				<div><strong>${__("Workstation Crew")}</strong><span>${e(crew_text)}</span></div>
				<div><span class="indicator-pill ${crew_colour}">${e(crew.compliance_status || __("Not Checked"))}</span>
				<button class="btn btn-sm btn-default cfg-open-crew">${__("Crew Controls")}</button></div>
			</div>`).appendTo($row).find(".cfg-open-crew").on("click", () => open_crew_control(row));
			const $buttons = $row.find(".cfg-execution-actions");
			if (["Optional", "Required Before Progress"].includes(row.material_run_control)) {
				if (row.material_run?.status === "Open") {
					$row.append(`<div class="mt-2 alert alert-info py-2"><strong>${__("Material Run")}: ${e(row.material_run.name)}</strong> · ${__("Run")} ${e(row.material_run.run_number)}
						${row.material_run.output_serial_boundary ? ` · ${__("Boundary")}: ${e(row.material_run.output_serial_boundary)}` : ""}${row.material_run.printed_expiry ? ` · ${__("Printed Expiry")}: ${e(row.material_run.printed_expiry)}` : ""}</div>`);
					add_action($buttons, __("Cancel Material Run"), "btn-warning", () => cancel_open_material_run(row.name));
				} else if (["Ready", "In Progress", "Paused"].includes(row.status) && state.operator.permissions.report_progress) {
					add_action($buttons, __("Start Material Run"), "btn-info", () => open_material_run_dialog(row.name));
					if (state.operator.permissions.override) {
						add_action($buttons, __("Approve WO FEFO Override"), "btn-warning", () => open_material_rotation_override(false));
						add_action($buttons, __("Revoke WO FEFO Override"), "btn-default", () => open_material_rotation_override(true));
					}
				}
			}
			if (row.job_card && state.operator.permissions.override) {
				add_action($buttons, __("Approve WO Yield / Quantity"), "btn-warning", () => open_work_order_yield_override(false));
				add_action($buttons, __("Revoke WO Yield / Quantity"), "btn-default", () => open_work_order_yield_override(true));
				add_action($buttons, __("Correct Material Use"), "btn-default", open_material_use_correction);
                add_action($buttons, __("Recover Material Run"), "btn-default", open_material_run_recovery);
			}
			if (row.status === "Ready" && state.operator.permissions.start) {
				if (ownership?.enabled && !ownership.owner && !ownership.eligible_to_accept) {
					$(`<button class="btn btn-sm btn-warning ml-1" disabled>${__("Job Code Required")}</button>`).appendTo($buttons);
				} else {
					const start_label = ownership?.enabled && !ownership.owner
						? __("Accept Ownership and Start") : __("Start");
					add_action($buttons, start_label, "btn-primary", () => job_action(row, "start"));
				}
			}
			if (["Ready", "In Progress", "Paused"].includes(row.status) && state.operator.permissions.report_progress) add_action($buttons, __("Report Progress"), "btn-default", () => progress_dialog(row));
            if (row.job_card_completion_balance?.loss_qty > 0) {
                const balance = row.job_card_completion_balance;
                if (balance.ready) $buttons.before(`<div class="alert alert-success"><strong>${e(balance.good_qty)} ${__("Good")} + ${e(balance.loss_qty)} ${__("Recorded reject / loss")} = ${e(balance.target_qty)} ${__("Target")}</strong><br>${__("Accounted for. Complete the Job Card; finished-stock receipt remains separate.")}</div>`);
                else if (Number(row.processed_qty || 0) >= Number(row.target_qty || 0)) $buttons.before(`<div class="alert alert-warning"><strong>${__("Review completion quantities")}</strong><br>${e(balance.reason || __("Review recorded reject evidence before completion."))}</div>`);
            }

			if (row.status === "In Progress" && !row.runtime_allocation && state.operator.permissions.complete) add_action($buttons, __("Complete"), "btn-default", () => job_action(row, "complete"));
			if (row.runtime_allocation && row.job_card_needs_submit && state.operator.permissions.complete) {
				add_action($buttons, __("Complete Job Card"), "btn-primary", () => job_action(row, "complete"));
			}
			if (row.runtime_allocation && runtime_cycle_has_closable_progress(row) && row.can_close_runtime_cycle && state.operator.permissions.complete) {
				const close_label = row.close_requires_supervisor_approval
					? __("Supervisor Pass & Close Operation") : __("Close Operation Cycle");
				const close_class = row.close_requires_supervisor_approval ? "btn-warning" : "btn-success";
				add_action($buttons, close_label, close_class, () => close_runtime_cycle(row));
				if (row.wip_bin_erp_posting_pending) {
					$row.append(`<div class="mt-2 alert alert-warning py-2"><small>${__("Operation use is recorded for this Job Card. Its ERP consumption {0} remains pending, but it does not prevent the next operation from starting after this Job Card reaches its progress target.", [(row.wip_bin_pending_entries || []).join(", ")])}</small></div>`);
				}
			}
			if (row.runtime_allocation && runtime_cycle_has_closable_progress(row) && !row.can_close_runtime_cycle) {
				const $blocked = $("<button class='btn btn-sm btn-warning ml-1'>" + __("ERP Update Required") + "</button>").appendTo($buttons);
				$blocked.on("click", () => frappe.msgprint({ title: __("Cannot Close Operation Cycle"),
					message: e(row.close_block_reason || __("ERP operation evidence is not ready.")), indicator: "orange" }));
				$row.append(`<div class="mt-2 text-warning"><small>${e(row.close_block_reason || __("ERP operation evidence is not ready."))}</small></div>`);
			}
		});
	}

	function crew_execution_context() {
		const executions = state.context?.executions || [];
		if (!executions.length) return null;
		const focus = String(state.current_live_focus?.key || "");
		if (focus.startsWith("execution:")) {
			const name = focus.slice(10);
			const focused = executions.find((row) => row.name === name);
			if (focused) return focused;
		}
		return executions.find((row) => ["In Progress", "Blocked", "Paused"].includes(row.status)) ||
			executions.find((row) => row.status === "Ready") || executions[0];
	}

	function open_context_crew_control(initial_command) {
		const row = crew_execution_context();
		if (!row && ["Process Kanban", "Station Kanban"].includes(state.context?.card?.card_type) &&
			!state.context?.cycle) {
			return propose_runtime_selection(state.context.card, true, true, initial_command);
		}
		if (!row && state.context?.workstation_queue_card) {
			return open_workstation_queue_crew(initial_command);
		}
		if (!row) return scanner_command_message(__("Scan a production, operation, or Workstation Queue Card with eligible work first."));
		return open_crew_control(row, initial_command);
	}

	function open_workstation_queue_crew(initial_command) {
		const queue = state.context?.workstation_queue || {};
		const active = (queue.active || []).filter((row) => row.process_execution);
		const candidates = active.length ? active : (queue.queue || []).filter((row) => row.process_execution);
		if (!candidates.length) {
			return scanner_command_message(__("No eligible workstation execution is available for Crew Controls."));
		}
		if (candidates.length === 1) {
			return open_crew_control({ name: candidates[0].process_execution }, initial_command);
		}
		return scanner_selection_dialog(
			__("Select Workstation Work for Crew Controls"),
			candidates.slice(0, 10).map((row) => ({
				value: row.process_execution,
				label: `${row.operation || "-"} · ${row.work_order || "-"} · ${row.job_card || "-"}`,
			})),
			__("Open Crew Controls"),
			(choice) => open_crew_control({ name: choice.value }, initial_command),
		);
	}

	async function get_crew_panel(row, options = {}) {
		if (options.runtime) {
			return frappe.call({
				method: "cfg_kanban.api.operator.get_runtime_crew_panel",
				args: { ...options.runtime, operator_session_token: state.session_token },
			});
		}
		return frappe.call({
			method: "cfg_kanban.api.operator.get_execution_crew_panel",
			args: { execution_name: row.name, operator_session_token: state.session_token },
		});
	}

	async function open_crew_control(row, initial_command, options = {}) {
		const response = await get_crew_panel(row, options);
		const panel = response.message;
		const templates = panel.templates || [];
		const template_options = [{ label: __("No template"), value: "" }].concat(
			templates.map((template) => ({
				label: `${template.template_name || template.template_code} · R${template.revision || 1}`,
				value: template.name,
			}))
		);
		let dialog;
		dialog = new frappe.ui.Dialog({
			title: __("Workstation Crew: {0}", [panel.execution.workstation]),
			fields: [
				{ fieldname: "crew_status", fieldtype: "HTML" },
				{ fieldname: "crew_template", label: __("Expected Crew Template"), fieldtype: "Select",
					options: template_options, default: template_options.length === 2 ? template_options[1].value : "",
					description: __("Optional expected roster snapshot. Every person must still scan to join.") },
				{ fieldname: "reason", label: __("Reason / Crew Note"), fieldtype: "Small Text",
					default: __("Crew action from Production Operator Panel") },
				{ fieldname: "crew_actions", fieldtype: "HTML" },
				{ fieldname: "scanner_command", label: __("Crew Scanner Input"), fieldtype: "Data",
					description: __("Scan a Crew command, then scan the employee's normal operator QR when requested.") },
			],
			primary_action_label: __("Refresh Crew"),
			primary_action: async () => {
				const active = state.active_crew_dialog;
				if (active?.pending_close) return close_crew_from_dialog(dialog);
				if (!active?.panel?.crew) return open_crew_from_dialog(dialog);
				await refresh_crew_dialog(dialog);
			},
		});
		state.active_crew_dialog = { dialog, row, panel, options, pending_action: null,
			pending_open: false, pending_close: false };
		dialog.onhide = async () => {
			if (state.active_crew_dialog?.dialog === dialog) state.active_crew_dialog = null;
			if (options.return_dialog?.$wrapper?.is(":visible")) {
				if (typeof options.on_close === "function") await options.on_close();
				state.active_command_dialog = options.return_dialog;
				return window.setTimeout(() => options.return_dialog.get_field("scanner_command")?.set_focus(), 80);
			}
			if (state.context?.card?.qr_code) await load_card(state.context.card.qr_code);
			else focus_scanner();
		};
		dialog.show();
		render_crew_dialog(dialog);
		dialog.cfg_raw_scanner_handler = (value) => handle_crew_dialog_scan(dialog, value);
		bind_confirmation_scanner(
			dialog, true, template_options.map((option) => option.value), "crew_template"
		);
		if (initial_command) await handle_crew_dialog_scan(dialog, initial_command);
	}

	function render_crew_dialog(dialog) {
		const active = state.active_crew_dialog;
		if (!active || active.dialog !== dialog) return;
		const panel = active.panel;
		const crew = panel.crew;
		const members = crew?.members || [];
		const e = frappe.utils.escape_html;
		const findings = (panel.findings || []).map((row) => `<li>${e(row.message || row.code)}</li>`).join("");
		const member_rows = members.length ? members.map((row) => {
			const qualifications = (row.qualifications || []).map((qualification) => {
				const level = qualification.actual_level || __("None");
				const tone = qualification.meets_requirement ? "green" : "red";
				const level_html = /^L[0-4]$/.test(level)
					? `<span class="indicator-pill ${tone}" style="font-size:11px;font-weight:800;padding:1px 6px">${e(level)}</span>`
					: `<small class="text-danger" style="font-size:9px;font-weight:600">${e(level)}</small>`;
				const approvals = [];
				if (qualification.requires_independent_authorization) {
					approvals.push(qualification.independent_authorized ? __("Independent approved") : __("Independent approval missing"));
				}
				if (qualification.requires_supervisor_authorization) {
					approvals.push(qualification.supervisor_authorized ? __("Supervision approved") : __("Supervision approval missing"));
				}
				const approval_text = approvals.length ? ` · ${e(approvals.join(" · "))}` : "";
				return `<div class="mb-1" style="line-height:1.1">
					${level_html}
					<small class="text-muted" style="font-size:9px">${e(qualification.skill_name || qualification.skill)} · ${e(qualification.participation_role)} · ${__("min")} ${e(qualification.minimum_level || "L0")}${approval_text}</small></div>`;
			}).join("") || `<span class="text-muted">${__("No applicable policy skill")}</span>`;
			return `<tr>
			<td>${e(row.employee_name || row.employee)}</td><td>${e(row.crew_role)}</td>
			<td>${e(row.work_category)}</td><td>${qualifications}</td><td><span class="indicator-pill ${row.status === "Active" ? "green" : "orange"}">${e(row.status)}</span></td>
		</tr>`;
		}).join("") : `<tr><td colspan="5" class="text-muted">${__("No scanned crew members")}</td></tr>`;
		const policy = panel.configured
			? `${e(panel.policy.crew_mode || __("Configured"))} · ${__("Minimum direct")}: ${e(panel.policy.minimum_direct_workers || 0)}`
			: __("No crew requirement configured; attendance can still be recorded.");
		const status_html = `<div class="cfg-crew-dialog-status ${panel.allowed ? "is-compliant" : "is-hold"}">
			<div><strong>${e(panel.execution.operation)}</strong><span>${e(panel.execution.workstation)} · ${e(panel.execution.job_card || "-")}</span></div>
			<div><span class="indicator-pill ${panel.allowed ? "green" : "red"}">${panel.allowed ? __("Compliant") : __("Crew Hold")}</span></div>
			<p>${policy}</p>${findings ? `<ul>${findings}</ul>` : ""}
			<div class="table-responsive"><table class="table table-bordered table-sm"><thead><tr><th>${__("Employee")}</th><th>${__("Role")}</th><th>${__("Work")}</th><th>${__("Role Qualification")}</th><th>${__("Presence")}</th></tr></thead><tbody>${member_rows}</tbody></table></div>
		</div>`;
		dialog.get_field("crew_status").df.options = status_html;
		dialog.get_field("crew_status").refresh();

		const instruction = active.pending_action
			? __("Now scan the employee operator QR for: {0}", [crew_action_label(active.pending_action)])
			: active.pending_open
				? __("Scan Confirm / Submit to open this Workstation Crew, or scan Cancel.")
			: active.pending_close
				? __("Scan Confirm / Submit to close the whole Crew Session, or scan Cancel.")
				: __("Choose an action below or scan a Crew command label.");
		const disabled = crew && !panel.can_manage ? " disabled" : "";
		const actions = crew ? `<div class="cfg-crew-scan-instruction">${instruction}</div>
			<div class="cfg-crew-actions">
				<button class="btn btn-primary" data-crew-action="join_direct"${disabled}>${__("Join Direct")}</button>
				<button class="btn btn-primary" data-crew-action="direct_senior"${disabled}>${__("Join / Set Direct Senior")}</button>
				<button class="btn btn-info" data-crew-action="join_oversight"${disabled}>${__("Join Oversight")}</button>
				<button class="btn btn-default" data-crew-action="join_temp"${disabled}>${__("Join Temporary")}</button>
				<button class="btn btn-warning" data-crew-action="break"${disabled}>${__("Start Break")}</button>
				<button class="btn btn-success" data-crew-action="resume"${disabled}>${__("Resume")}</button>
				<button class="btn btn-default" data-crew-action="leave"${disabled}>${__("Leave")}</button>
				<button class="btn btn-default" data-crew-action="main"${disabled}>${__("Make Main")}</button>
				<button class="btn btn-default" data-crew-action="context"${disabled}>${__("Use This Operation")}</button>
				<button class="btn btn-danger" data-crew-action="close"${disabled}>${__("Close Crew")}</button>
			</div>` : `<div class="cfg-crew-scan-instruction">${instruction}</div>
			<button class="btn btn-primary btn-lg btn-block" data-crew-action="open">${__("Open Crew Session")}</button>`;
		dialog.get_field("crew_actions").df.options = actions;
		dialog.get_field("crew_actions").refresh();
		dialog.get_field("crew_actions").$wrapper.find("[data-crew-action]").on("click", function () {
			select_crew_action(dialog, $(this).data("crew-action"));
		});
		dialog.get_primary_btn().text(
			active.pending_close ? __("Confirm Close Crew") : active.pending_open ? __("Confirm Open Crew") :
				crew ? __("Refresh Crew") : __("Open Crew Session")
		);
		window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
	}

	function crew_action_label(action) {
		return ({ join_direct: __("Join Direct"), join_oversight: __("Join Oversight"),
			direct_senior: __("Join / Set Direct Senior"), join_temp: __("Join Temporary"), break: __("Start Break"), resume: __("Resume"),
			leave: __("Leave"), main: __("Change Main Operator") })[action] || action;
	}

	async function select_crew_action(dialog, action) {
		const active = state.active_crew_dialog;
		if (!active || active.dialog !== dialog) return;
		active.pending_action = null;
		active.pending_open = false;
		active.pending_close = false;
		if (action === "open") return open_crew_from_dialog(dialog);
		if (action === "context") return set_crew_context_from_dialog(dialog);
		if (action === "close") {
			active.pending_close = true;
			render_crew_dialog(dialog);
			return;
		}
		active.pending_action = action;
		render_crew_dialog(dialog);
	}

	async function handle_crew_dialog_scan(dialog, raw_value) {
		const active = state.active_crew_dialog;
		if (!active || active.dialog !== dialog) return;
		const value = String(raw_value || "").trim();
		const command = value.toUpperCase();
		await dialog.set_value("scanner_command", "");
		const command_actions = {
			"CFG:CMD:CREW_JOIN": "join_direct", "CFG:CMD:CREW_JOIN_OVERSIGHT": "join_oversight",
			"CFG:CMD:CREW_JOIN_SENIOR": "direct_senior",
			"CFG:CMD:CREW_JOIN_TEMP": "join_temp", "CFG:CMD:CREW_BREAK": "break",
			"CFG:CMD:CREW_RESUME": "resume", "CFG:CMD:CREW_LEAVE": "leave",
			"CFG:CMD:CREW_MAIN": "main", "CFG:CMD:CREW_CONTEXT": "context",
			"CFG:CMD:CREW_CLOSE": "close",
		};
		if (command === "CFG:CMD:CREW") return render_crew_dialog(dialog);
		if (command === "CFG:CMD:CREW_OPEN") {
			active.pending_action = null;
			active.pending_open = true;
			active.pending_close = false;
			return render_crew_dialog(dialog);
		}
		if (command_actions[command]) return select_crew_action(dialog, command_actions[command]);
		if (["CFG:CMD:CANCEL", "CFG:CMD:DISMISS"].includes(command)) return dialog.hide();
		if (command === "CFG:CMD:CONFIRM") {
			if (active.pending_close) return close_crew_from_dialog(dialog);
			if (active.pending_open) return open_crew_from_dialog(dialog);
			if (!active.panel.crew) return open_crew_from_dialog(dialog);
			return refresh_crew_dialog(dialog);
		}
		if (!active.pending_action) {
			frappe.show_alert({ message: __("Scan a Crew action command before scanning an employee QR."), indicator: "orange" });
			return render_crew_dialog(dialog);
		}
		return run_scanned_crew_member_action(dialog, operator_token_from_scan(value));
	}

	async function open_crew_from_dialog(dialog) {
		const active = state.active_crew_dialog;
		const values = dialog.get_values(true) || {};
		const method = active.options.runtime
			? "cfg_kanban.api.operator.open_runtime_crew_session"
			: "cfg_kanban.api.operator.open_execution_crew_session";
		const scope_args = active.options.runtime
			? active.options.runtime
			: { execution_name: active.row.name };
		await frappe.call({ method, args: {
			...scope_args, crew_template: values.crew_template || null,
			notes: values.reason, operator_session_token: state.session_token,
		}, freeze: true, freeze_message: __("Opening workstation crew...") });
		await refresh_crew_dialog(dialog);
	}

	async function set_crew_context_from_dialog(dialog) {
		const active = state.active_crew_dialog;
		await frappe.call({ method: "cfg_kanban.services.crew_registry.set_crew_operation_context", args: {
			crew_session: active.panel.crew.name, operation: active.panel.execution.operation,
			reason: dialog.get_value("reason"), operator_session_token: state.session_token,
		}, freeze: true });
		await refresh_crew_dialog(dialog);
	}

	async function close_crew_from_dialog(dialog) {
		const active = state.active_crew_dialog;
		await frappe.call({ method: "cfg_kanban.services.crew_registry.close_workstation_crew_session", args: {
			crew_session: active.panel.crew.name,
			reason: dialog.get_value("reason") || __("Closed from Production Operator Panel"),
			operator_session_token: state.session_token,
		}, freeze: true, freeze_message: __("Closing workstation crew...") });
		active.pending_close = false;
		await refresh_crew_dialog(dialog);
	}

	async function run_scanned_crew_member_action(dialog, member_token) {
		const active = state.active_crew_dialog;
		const action = active.pending_action;
		const args = { crew_session: active.panel.crew.name, member_qr_token: member_token,
			operator_session_token: state.session_token, reason: dialog.get_value("reason") };
		let method;
		if (action === "direct_senior") {
			method = "cfg_kanban.services.crew_registry.assign_direct_senior";
		} else if (["join_direct", "join_oversight", "join_temp"].includes(action)) {
			method = "cfg_kanban.services.crew_registry.join_crew_member";
			args.crew_role = action === "join_temp" ? "Temporary Support" :
				action === "join_oversight" ? "Senior / Overseer" : "Supporting Operator";
			args.work_category = action === "join_oversight" ? "Oversight Only" : "Direct Participation";
		} else {
			method = ({ break: "break_crew_member", resume: "resume_crew_member",
				leave: "leave_crew_member", main: "change_main_operator" })[action];
			method = `cfg_kanban.services.crew_registry.${method}`;
		}
		await frappe.call({ method, args, freeze: true, freeze_message: __("Updating workstation crew...") });
		active.pending_action = null;
		frappe.show_alert({ message: __("Crew updated"), indicator: "green" });
		await refresh_crew_dialog(dialog);
	}

	async function refresh_crew_dialog(dialog) {
		const active = state.active_crew_dialog;
		if (!active || active.dialog !== dialog) return;
		const response = await get_crew_panel(active.row, active.options);
		active.panel = response.message;
		active.pending_action = null;
		active.pending_open = false;
		active.pending_close = false;
		render_crew_dialog(dialog);
	}

	function close_runtime_cycle(row) {
		const e = frappe.utils.escape_html;
		const approval = row.close_approval || {};
		const requires_supervisor = Boolean(row.close_requires_supervisor_approval);
		let supervisor_approval_token = null;
		const approval_reason = __("Supervisor reviewed and authorized Cycle closure on behalf of the assigned operator-in-charge.");
		const supervisor_fields = requires_supervisor ? [
			{ fieldname: "supervisor_pass_help", fieldtype: "HTML", options:
				`<div class="alert alert-warning"><strong>${__("Exact-action supervisor pass required")}</strong><br>
				${__("Assigned operator-in-charge")}: ${e(approval.cycle_owner_name || approval.cycle_owner || "-")}<br>
				${__("Scan an eligible supervisor or verifier credential below. This approves only this Cycle-close attempt and does not switch the active operator.")}</div>` },
			{ fieldname: "supervisor_reason", label: __("Supervisor Approval Reason"),
				fieldtype: "Small Text", reqd: 1, default: approval_reason },
			{ fieldname: "supervisor_pin", label: __("Supervisor PIN, if required"),
				fieldtype: "Password" },
			{ fieldname: "supervisor_pass_status", fieldtype: "HTML", options:
				`<div class="text-muted">${__("Awaiting eligible supervisor credential scan")}</div>` },
		] : [];
		const dialog = new frappe.ui.Dialog({
			title: __("Close Operation Cycle"),
			fields: [
				{ fieldname: "closure_summary", fieldtype: "HTML", options:
					`<div class="alert alert-warning"><strong>${__("Operation allocation closure")}</strong><br>
					${__("Operation")}: ${e(row.operation || "-")}<br>
					${__("Job Card")}: ${e(row.job_card || "-")}<br>
					${__("Processed")}: ${e(row.processed_qty || 0)} / ${e(row.target_qty || 0)}<br>
					${__("Completion rule")}: ${e(row.completion_rule || "Full Qty")}<br>
					${row.completion_rule === "Operator Complete" && Number(row.processed_qty || 0) < Number(row.target_qty || 0)
						? `<strong>${__("Partial close: unfulfilled demand returns to the same Job Card queue.")}</strong><br>` : ""}
					${__("Only this operation allocation and reusable Card will close. The main production Cycle, Work Order, and remaining Job Card demand stay open.")}</div>` },
				{ fieldname: "notes", label: __("Completion Notes"), fieldtype: "Small Text" },
				...supervisor_fields,
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: requires_supervisor
						? __("First scan the supervisor credential. After approval, scan Confirm / Submit to close, or scan Cancel.")
						: __("Scan Confirm / Submit to close and release the Card, or scan Cancel.") },
			],
			primary_action_label: requires_supervisor
				? __("Use Supervisor Pass and Close Operation") : __("Close Operation and Release Card"),
			primary_action: async (values) => {
				if (requires_supervisor && !supervisor_approval_token) {
					frappe.show_alert({ message: __("Scan an eligible supervisor credential first"), indicator: "orange" });
					return window.setTimeout(() => dialog.get_field("scanner_command").set_focus(), 80);
				}
				const response = await frappe.call({ method: "cfg_kanban.api.operator.complete_runtime_cycle", args: {
					execution_name: row.name, notes: values.notes,
					operator_session_token: state.session_token,
					supervisor_approval_token,
				}, freeze: true, freeze_message: __("Closing Operation Cycle...") });
				dialog.hide();
				const result = response.message;
				frappe.show_alert({ message: result.partial_close
					? __("Partial Operation Cycle closed; {0} returned to the Job Card queue", [result.unfulfilled_qty])
					: result.wip_bin_erp_posting_pending
					? __("Operation closed; ERP WIP-bin consumption remains pending in {0}", [(result.wip_bin_pending_entries || []).join(", ")])
					: result.job_card_target_reached
					? __("Operation Cycle completed and ERPNext Job Card submitted")
					: __("Operation Cycle completed; reusable card is available for the remaining Job Card demand"), indicator: "green" });
				await load_card(state.context.card.qr_code);
			},
		});
		dialog.show();
		if (requires_supervisor) {
			dialog.cfg_raw_scanner_handler = async (credential) => {
				const reason = String(dialog.get_value("supervisor_reason") || "").trim();
				if (!reason) {
					frappe.show_alert({ message: __("Enter the supervisor approval reason before scanning"), indicator: "orange" });
					return;
				}
				const response = await frappe.call({
					method: "cfg_kanban.api.operator.approve_supervisor_action",
					args: {
						action_code: "CLOSE_CYCLE_ON_BEHALF",
						execution_name: row.name,
						supervisor_qr_token: operator_token_from_scan(credential),
						supervisor_pin: dialog.get_value("supervisor_pin"),
						reason,
						operator_session_token: state.session_token,
					},
					freeze: true,
					freeze_message: __("Validating exact-action supervisor pass..."),
				});
				supervisor_approval_token = response.message.approval_token;
				const status = dialog.get_field("supervisor_pass_status");
				status.$wrapper.html(`<div class="alert alert-success py-2 mb-2">
					<strong>${__("Supervisor pass approved")}</strong><br>
					${e(response.message.approved_by_name || response.message.approved_by_employee)} ·
					${__("valid for this close attempt until")} ${e(response.message.expires_on)}</div>`);
				frappe.show_alert({ message: __("Supervisor pass accepted. Scan Confirm / Submit to close."), indicator: "green" });
			};
		}
		bind_confirmation_scanner(dialog, true);
	}

	function transfer_context_job_ownership() {
		const ownership = state.context?.job_ownership;
		if (!ownership?.owner || !ownership.transfer?.available || !ownership.transfer_execution) {
			frappe.show_alert({
				message: ownership?.transfer?.reason || __("Ownership transfer is not available for this Card"),
				indicator: "orange",
			});
			return focus_scanner();
		}
		open_job_ownership_transfer(ownership.transfer_execution);
	}

	function open_job_ownership_transfer(execution_name) {
		const e = frappe.utils.escape_html;
		const ownership = state.context?.job_ownership || {};
		let replacement_token = null;
		let supervisor_approval_token = null;
		let scan_stage = "replacement";
		const dialog = new frappe.ui.Dialog({
			title: __("Transfer Cycle Ownership"),
			fields: [
				{ fieldname: "transfer_warning", fieldtype: "HTML", options:
					`<div class="alert alert-warning"><strong>${__("Controlled ownership transfer")}</strong><br>
					${__("Current operator-in-charge")}: ${e(ownership.owner_name || ownership.owner || "-")}<br>
					${__("The existing assignment will be ended, not overwritten. ERPNext documents and production quantities are unchanged.")}</div>` },
				{ fieldname: "reason", label: __("Transfer Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "replacement_pin", label: __("Replacement Operator PIN, if required"), fieldtype: "Password" },
				{ fieldname: "supervisor_pin", label: __("Supervisor PIN, if required"), fieldtype: "Password" },
				{ fieldname: "transfer_scan_status", fieldtype: "HTML", options:
					`<div class="alert alert-info py-2 mb-2"><strong>${__("Step 1 of 2")}</strong><br>${__("Scan the replacement operator credential.")}</div>` },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan replacement operator, then approving supervisor, then Confirm / Submit. Scan Cancel to leave without changing ownership.") },
			],
			primary_action_label: __("Transfer Ownership"),
			primary_action: async (values) => {
				if (!replacement_token) {
					frappe.show_alert({ message: __("Scan the replacement operator credential first"), indicator: "orange" });
					return;
				}
				if (!supervisor_approval_token) {
					frappe.show_alert({ message: __("Scan an eligible approving supervisor credential"), indicator: "orange" });
					return;
				}
				const response = await frappe.call({
					method: "cfg_kanban.api.operator.transfer_job_ownership",
					args: {
						execution_name,
						replacement_qr_token: replacement_token,
						replacement_pin: values.replacement_pin,
						reason: String(values.reason || "").trim(),
						supervisor_approval_token,
						operator_session_token: state.session_token,
					},
					freeze: true,
					freeze_message: __("Transferring Cycle ownership..."),
				});
				dialog.hide();
				frappe.show_alert({
					message: __("Ownership transferred to {0}", [response.message.new_owner_name || response.message.new_owner]),
					indicator: "green",
				});
				await load_card(state.context.card.qr_code);
			},
		});
		dialog.show();
		dialog.cfg_raw_scanner_handler = async (credential) => {
			const reason = String(dialog.get_value("reason") || "").trim();
			if (!reason) {
				frappe.show_alert({ message: __("Enter the transfer reason before scanning"), indicator: "orange" });
				return;
			}
			if (scan_stage === "replacement") {
				replacement_token = operator_token_from_scan(credential);
				try {
					const response = await frappe.call({
						method: "cfg_kanban.api.operator.preview_job_ownership_transfer",
						args: {
							execution_name,
							replacement_qr_token: replacement_token,
							replacement_pin: dialog.get_value("replacement_pin"),
							operator_session_token: state.session_token,
						},
					});
					scan_stage = "supervisor";
					dialog.get_field("transfer_scan_status").$wrapper.html(
						`<div class="alert alert-info py-2 mb-2"><strong>${__("Replacement")}: ${e(response.message.employee_name || response.message.employee)}</strong><br>${__("Step 2 of 2: scan the eligible approving supervisor credential.")}</div>`
					);
					frappe.show_alert({ message: __("Replacement operator accepted. Scan supervisor approval."), indicator: "blue" });
				} catch (error) {
					replacement_token = null;
					throw error;
				}
				return;
			}
			const response = await frappe.call({
				method: "cfg_kanban.api.operator.approve_supervisor_action",
				args: {
					action_code: "TRANSFER_CYCLE_OWNERSHIP",
					execution_name,
					supervisor_qr_token: operator_token_from_scan(credential),
					supervisor_pin: dialog.get_value("supervisor_pin"),
					subject_qr_token: replacement_token,
					subject_pin: dialog.get_value("replacement_pin"),
					reason,
					operator_session_token: state.session_token,
				},
				freeze: true,
				freeze_message: __("Validating ownership-transfer supervisor pass..."),
			});
			supervisor_approval_token = response.message.approval_token;
			scan_stage = "approved";
			dialog.get_field("transfer_scan_status").$wrapper.html(
				`<div class="alert alert-success py-2 mb-2"><strong>${__("Transfer approved")}</strong><br>${__("Replacement")}: ${e(response.message.subject_name || response.message.subject_employee)}<br>${__("Approved by")}: ${e(response.message.approved_by_name || response.message.approved_by_employee)}<br>${__("Scan Confirm / Submit to transfer ownership.")}</div>`
			);
			frappe.show_alert({ message: __("Supervisor pass accepted. Scan Confirm / Submit."), indicator: "green" });
		};
		bind_confirmation_scanner(dialog, true);
	}

	function correction_request_dialog(execution_name) {
		const scopes = {
			"Cycle Status": ["Current Cycle"],
			"Operation Progress": ["Current Operation / Execution"],
			"Ownership": ["Current Ownership"],
			"Participation": ["My Participation"],
			"Material / ERP Record": ["Work Order", "Job Card"],
			"Other": ["Current Cycle", "Current Operation / Execution", "Work Order", "Job Card", "Current Ownership", "My Participation"],
		};
		let dialog;
		dialog = new frappe.ui.Dialog({
			title: __("Report a Correction for Supervisor Review"),
			fields: [
				{ fieldname: "boundary", fieldtype: "HTML", options:
					`<div class="alert alert-info"><strong>${__("Audit-safe request only")}</strong><br>${__("This request does not rewrite progress, ownership, participation, Job Cards, Work Orders, or Stock Entries. A supervisor must review it separately.")}</div>` },
				{ fieldname: "correction_category", label: __("Correction Category"), fieldtype: "Select",
					options: Object.keys(scopes), default: "Operation Progress", reqd: 1,
					onchange: async () => {
						if (!dialog) return;
						const choices = scopes[dialog.get_value("correction_category")] || [];
						dialog.set_df_property("affected_scope", "options", choices);
						await dialog.set_value("affected_scope", choices[0] || "");
					} },
				{ fieldname: "affected_scope", label: __("Affected Record"), fieldtype: "Select",
					options: scopes["Operation Progress"], default: "Current Operation / Execution", reqd: 1 },
				{ fieldname: "reason", label: __("What is incorrect?"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "requested_change", label: __("What should be reviewed or corrected?"), fieldtype: "Text", reqd: 1 },
				{ fieldname: "evidence_notes", label: __("Evidence / Reference Notes"), fieldtype: "Small Text",
					description: __("Optional factual reference only. Existing source records remain unchanged.") },
				{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
					description: __("Scan Confirm / Submit to create the request, or Cancel to leave without a request.") },
			],
			primary_action_label: __("Submit Correction Request"),
			primary_action: async (values) => {
				const response = await frappe.call({
					method: "cfg_kanban.api.operator.submit_correction_request",
					args: {
						execution_name,
						correction_category: values.correction_category,
						affected_scope: values.affected_scope,
						reason: values.reason,
						requested_change: values.requested_change,
						evidence_notes: values.evidence_notes,
						event_token: frappe.utils.get_random(24),
						operator_session_token: state.session_token,
					},
					freeze: true,
					freeze_message: __("Recording correction request..."),
				});
				dialog.hide();
				frappe.show_alert({ message: __("Correction Request {0} recorded", [response.message.name]), indicator: "green" });
				await load_card(state.context.card.qr_code || state.context.card.card_number);
			},
		});
		dialog.show();
		bind_confirmation_scanner(dialog, true);
	}

	function document_link(route, name) {
		if (!name) return `<span class="text-muted">${__("Not assigned")}</span>`;
		return `<a href="/app/${route}/${encodeURIComponent(name)}">${frappe.utils.escape_html(name)}</a>`;
	}

	function status_line(status, docstatus) {
		if (!status) return "";
		const e = frappe.utils.escape_html;
		const draft_note = docstatus === 0 ? ` · ${__("Draft")}` : "";
		return `<div class="mt-1"><span class="indicator-pill ${indicator(status)}">${e(status)}${draft_note}</span></div>`;
	}

	function add_action($parent, label, cls, fn) {
		$("<button class='btn btn-sm " + cls + " ml-1'>" + label + "</button>").appendTo($parent).on("click", fn);
	}

	async function job_action(row, action) {
        try {
            await frappe.call({ method: "cfg_kanban.api.operator.run_job_card_action",
                args: { execution_name: row.name, action, event_token: frappe.utils.get_random(16),
                    operator_session_token: state.session_token }, freeze: true });
            frappe.show_alert({ message: __("Job Card updated"), indicator: "green" });
            await load_card(state.context.card.qr_code);
        } catch (error) {
            scanner_command_message(material_run_error_message(error));
        } finally {
            restore_scanner_focus();
        }
    }

	function progress_feedback(active, tone, title, detail = "") {
		active.feedback = {tone,title,detail:String(detail || "")};
		active.refresh?.();
	}

	function progress_visible_checks(active) {
		const values = Object.fromEntries((active.definitions || []).map(item=>["dynamic_"+item.field_key,active.dialog.get_value("dynamic_"+item.field_key)]));
		return visible_dynamic_definitions(active.definitions || [], values);
	}

	function progress_check_issues(active) {
		return progress_visible_checks(active).flatMap(definition=>{
			const value = active.dialog.get_value("dynamic_"+definition.field_key), blank = value === null || value === undefined || value === "";
			let message = "";
			if (Number(definition.mandatory) && (blank || (definition.field_type === "Check" && !Number(value)))) message = __("{0} is required",[definition.label]);
			else if (!blank && ["Int","Float"].includes(definition.field_type)) {
				const numeric = Number(value);
				if (!Number.isFinite(numeric) || (definition.min_value != null && definition.min_value !== "" && numeric < Number(definition.min_value)) || (definition.max_value != null && definition.max_value !== "" && numeric > Number(definition.max_value))) message = definition.validation_message || __("Check {0}",[definition.label]);
			} else if (!blank && definition.field_type === "Select" && definition.options && !String(definition.options).split(/\r?\n/).includes(String(value))) message = definition.validation_message || __("Check {0}",[definition.label]);
			return message ? [{definition,message}] : [];
		});
	}

	function progress_coach_state(active) {
		const good = active.dialog.get_value("good_qty"), reject = active.dialog.get_value("reject_qty");
		const issues = progress_check_issues(active), totals = {good:good ?? "",reject:reject ?? 0};
		const feedback = active.feedback || {tone:"info",title:__("Ready to report"),detail:active.row.operation};
		let next = {kind:"confirm",title:__("Scan Confirm"),detail:__("Required checks, material use and ERP rules are rechecked on submission.")};
		if (active.submitting) return {feedback:{tone:"checking",title:__("Validating progress"),detail:__("Wait for the confirmed result.")},next:{kind:"wait",title:__("Wait for result"),detail:active.row.operation},ready:false,totals};
		if (active.uncertain) return {feedback,next:{kind:"cancel",title:__("Cancel and refresh Card"),detail:__("Check recorded progress before reporting again.")},ready:false,totals};
		if (active.capture_field) {
			const definition = progress_visible_checks(active).find(item=>item.field_key === active.capture_field);
			if (definition) next = {kind:definition.field_type === "Select" ? "choice" : "quantity",title:definition.field_type === "Check" ? __("Scan Yes or No") : definition.field_type === "Select" ? __("Select check value") : __("Scan check value"),detail:definition.label};
		} else if (active.scan_mode === "checks") next = {kind:"choice",title:__("Select operation check"),detail:__("Scan a numbered Select label.")};
		else if (active.scan_mode === "materials") {
			const material = (active.dialog.get_value("actual_materials") || [])[active.material_index];
			next = material ? {kind:"quantity",title:__("Scan material quantity"),detail:`${material.item_code} · ${material.stock_uom}`} : {kind:"choice",title:__("Select material"),detail:__("Scan a numbered Select label.")};
		} else if (!active.quantity_touched && !(Number(good) > 0 || Number(reject) > 0)) next = {kind:"quantity",title:__("Scan progress quantity"),detail:__("Use Good / Reject quantity labels.")};
		else if (good === null || good === undefined || good === "" || !Number.isFinite(Number(good)) || Number(good) < 0 || !Number.isFinite(Number(reject || 0)) || Number(reject || 0) < 0) next = {kind:"quantity",title:__("Check progress quantity"),detail:__("Good and Reject quantities must be finite and non-negative.")};
		else if (issues.length) next = {kind:"choice",title:__("Complete operation check"),detail:issues[0].definition.label + " · CFG:CMD:PROGRESS_CHECKS"};
		return {feedback,next,totals,ready:next.kind === "confirm"};
	}

	function refresh_progress_coach(active) {
		if (!active || !active.dialog) return;
		active.refresh_visibility?.();
		if (active.capture_field && !progress_visible_checks(active).some(item=>item.field_key === active.capture_field)) active.capture_field = null;
		const view = progress_coach_state(active);
		active.coach?.render(view);
		const e = frappe.utils.escape_html, status = active.dialog.get_field("progress_validation");
		const detail = active.feedback?.tone === "error" ? `<div class="alert alert-danger">${e(active.feedback.title)}<br>${e(active.feedback.detail)}</div>` : "";
		if (status && active.detail_html !== detail) {status.$wrapper.html(detail);active.detail_html=detail;}
		const guide = active.dialog.get_field("progress_check_guide");
		if (!guide) return;
		let choices = [], heading = "";
		if (active.scan_mode === "checks" && active.capture_field) {
			const definition = progress_visible_checks(active).find(item=>item.field_key === active.capture_field);
			if (definition?.field_type === "Select") {heading=definition.label;choices=String(definition.options || "").split(/\r?\n/).filter(Boolean).slice((active.option_page || 0)*10,(active.option_page || 0)*10+10);}
			else if (definition?.field_type === "Check") {heading=definition.label;choices=[__("Yes — CFG:CMD:PROGRESS_YES"),__("No — CFG:CMD:PROGRESS_NO")];}
			else if (definition) heading = definition.label + " · " + (["Date","Datetime"].includes(definition.field_type) ? __("Scan ISO date/time") : __("Scan the field value"));
		} else if (active.scan_mode === "checks") {
			heading=__("Operation checks — scan Select 1–10; Next/Previous Material Choices page this list.");
			choices=progress_visible_checks(active).filter(item=>!Number(item.read_only)).slice((active.check_page || 0)*10,(active.check_page || 0)*10+10).map(item=>item.label);
		}
		const html = heading ? `<div class="alert alert-info"><strong>${e(heading)}</strong>${choices.map((label,index)=>`<br>${index+1}. ${e(label)}`).join("")}</div>` : "";
		if (active.check_html !== html) {guide.$wrapper.html(html);active.check_html=html;}
	}

	function mount_progress_coach(active, same_owner) {
		const controller = mount_material_run_coach(active.dialog, same_owner);
		if (!controller) return null;
		const modal = active.dialog.$wrapper[0], coach = modal.querySelector(".cfg-material-run-coach"), doc = modal.ownerDocument;
		modal.classList.add("cfg-report-progress-coach-modal");
		const totals = doc.createElement("div");totals.className="cfg-progress-coach-totals";
		for (const [key,label] of [["good",__("Good")],["reject",__("Reject")]]) {
			const item=doc.createElement("span"), name=doc.createElement("span"), value=doc.createElement("b");
			name.textContent=label;value.dataset.quantity=key;item.append(name,value);totals.append(item);
		}
		coach.prepend(totals);
		return {focus:controller.focus,scroll:controller.scroll,destroy:controller.destroy,render(view) {
			controller.render(view);
			for (const key of ["good","reject"]) totals.querySelector(`[data-quantity="${key}"]`).textContent=String(view.totals[key] === "" ? "—" : view.totals[key]);
		}};
	}

	function progress_scan_value(definition, raw) {
		const value=String(raw).trim();
		if (definition.field_type === "Check") {
			if (/^(1|yes|true)$/i.test(value)) return 1;
			if (/^(0|no|false)$/i.test(value)) return 0;
			throw new Error(__("Scan Yes or No for this check."));
		}
		if (["Int","Float"].includes(definition.field_type)) {
			const numeric=Number(value);
			if (!value || !Number.isFinite(numeric) || (definition.field_type === "Int" && !Number.isInteger(numeric))) throw new Error(__("Scan a finite number for this check."));
			return numeric;
		}
		if (["Date","Datetime"].includes(definition.field_type)) {
			const match=/^(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$/.exec(value);
			const date=match && new Date(match[1]+"T00:00:00Z");
			if (!match || !Number.isFinite(date.getTime()) || date.toISOString().slice(0,10) !== match[1] || (definition.field_type === "Date" && match[2]) || (definition.field_type === "Datetime" && (!match[2] || Number(match[2])>23 || Number(match[3])>59 || Number(match[4] || 0)>59))) throw new Error(__("Scan an ISO date (YYYY-MM-DD) or date/time required by this field."));
			return definition.field_type === "Date" ? match[1] : `${match[1]} ${match[2]}:${match[3]}:${match[4] || "00"}`;
		}
		if (definition.field_type === "Select" && !String(definition.options || "").split(/\r?\n/).includes(value)) throw new Error(__("Choose a listed value for this check."));
		return value;
	}

	async function handle_progress_check_scan(active, value) {
		const definitions=progress_visible_checks(active).filter(item=>!Number(item.read_only));
		const selected=/^CFG:SELECT:([1-9]|10)$/i.exec(value), page=/^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/i.exec(value);
		let definition=definitions.find(item=>item.field_key === active.capture_field), entered=value;
		if (page) {
			const key=definition?.field_type === "Select" ? "option_page" : "check_page";
			const count=key === "option_page" ? String(definition.options || "").split(/\r?\n/).filter(Boolean).length : definitions.length;
			active[key]=Math.max(0,Math.min(Math.max(0,Math.ceil(count/10)-1),(active[key] || 0)+(page[1].toUpperCase() === "NEXT" ? 1 : -1)));
			if (key === "check_page") active.capture_field=null;
			return active.refresh?.();
		}
		if (!definition) {
			if (!selected) throw new Error(__("Select the exact operation check before scanning its value."));
			definition=definitions[(active.check_page || 0)*10+Number(selected[1])-1];
			if (!definition) throw new Error(__("That operation check is not available."));
			active.capture_field=definition.field_key;active.option_page=0;
			return progress_feedback(active,"info",__("Operation check selected"),definition.label);
		}
		if (selected) {
			if (definition.field_type === "Select") entered=String(definition.options || "").split(/\r?\n/).filter(Boolean)[(active.option_page || 0)*10+Number(selected[1])-1];
			else if (definition.field_type === "Check" && Number(selected[1])<=2) entered=Number(selected[1]) === 1 ? "1" : "0";
			else throw new Error(__("Scan this check's value, or reopen Operation Checks to choose another field."));
			if (entered === undefined) throw new Error(__("That check value is not available."));
		}
		if (value.toUpperCase() === "CFG:CMD:PROGRESS_YES" || value.toUpperCase() === "CFG:CMD:PROGRESS_NO") {
			if (definition.field_type !== "Check") throw new Error(__("Yes / No applies only to the selected checkbox."));
			entered=value.toUpperCase().endsWith("_YES") ? "1" : "0";
		}
		const field=active.dialog.get_field("dynamic_"+definition.field_key);
		if (!field || field.df.read_only) throw new Error(__("This operation check is read-only."));
		await active.dialog.set_value("dynamic_"+definition.field_key,progress_scan_value(definition,entered));
		active.capture_field=null;active.scan_mode="normal";
		const issue=progress_check_issues(active).find(item=>item.definition.field_key === definition.field_key);
		progress_feedback(active,issue ? "error" : "success",issue ? __("Check needs correction") : __("Check value captured"),issue?.message || definition.label);
	}

	function progress_check_command(command) {
		const active=state.active_progress_dialog;
		if (!active?.dialog?.$wrapper?.is(":visible")) return scanner_command_message(__("Open Report Progress before scanning operation-check commands."));
		return handle_progress_scan(active,command);
	}

	function progress_scan_is_local(active,value) {
		return /^CFG:SELECT:|^CFG:QTY:(GOOD|REJECT|MATERIAL):|^CFG:CMD:(CONFIRM|CANCEL|DISMISS|SCROLL_(UP|DOWN|TOP|BOTTOM)|PROGRESS_(CHECKS|MATERIALS|YES|NO)|(NEXT|PREVIOUS)_MATERIALS)$/i.test(value) || (Boolean(active.capture_field) && !/^CFG:(CMD|QTY):/i.test(value));
	}

	function progress_is_foreground(active) {
		const modal=active.dialog.$wrapper?.[0];
		if (!modal?.ownerDocument) return true;
		return Array.from(modal.ownerDocument.querySelectorAll(".modal")).filter(element=>element.getClientRects().length).at(-1) === modal;
	}

	function progress_scan_input(active,raw) {
		if (!progress_is_foreground(active)) return;
		const value=String(raw || "").trim();
		if (progress_scan_is_local(active,value)) return handle_progress_scan(active,value);
		active.dialog.get_field("scanner_command").$input?.val("");
		active.dialog.set_value("scanner_command","");
		return process_scan(value);
	}

	function handle_progress_scan(active, raw) {
		if (!progress_is_foreground(active)) return Promise.resolve();
		const field=active.dialog.get_field("scanner_command"), value=String(raw || "").trim(), command=value.toUpperCase();
		field.$input?.val("");
		active.dialog.set_value("scanner_command","");
		if (state.active_progress_dialog !== active || !active.dialog.$wrapper.is(":visible")) return Promise.resolve();
		if (active.same_owner && !active.same_owner()) {active.dialog.hide();return Promise.resolve();}
		if (["CFG:CMD:CANCEL","CFG:CMD:DISMISS"].includes(command)) {active.dialog.hide();return Promise.resolve();}
		const scrolling=/^CFG:CMD:SCROLL_(UP|DOWN|TOP|BOTTOM)$/.exec(command);
		if (scrolling) {active.coach?.scroll(scrolling[1].toLowerCase());focus_progress_scanner();return Promise.resolve();}
		const next=(active.scan_queue || Promise.resolve()).catch(()=>{}).then(async()=>{
			if (state.active_progress_dialog !== active || !active.dialog.$wrapper.is(":visible")) return;
			if (active.same_owner && !active.same_owner()) {active.dialog.hide();return;}
			if (!value) return;
			if (active.submitting || active.uncertain) return;
			if (command === "CFG:CMD:CONFIRM") return submit_active_progress();
			if (command === "CFG:CMD:PROGRESS_CHECKS") {
				active.capture_field=null;active.check_page=0;
				if (!progress_visible_checks(active).some(item=>!Number(item.read_only))) {active.scan_mode="normal";return progress_feedback(active,"info",__("No editable operation checks"),__("Read-only and hidden checks are not scanner-editable."));}
				active.scan_mode="checks";return active.refresh?.();
			}
			if (command === "CFG:CMD:PROGRESS_MATERIALS") {active.scan_mode="materials";active.capture_field=null;return refresh_progress_material_guide(active);}
			if (/^CFG:QTY:(GOOD|REJECT):/.test(command)) {active.scan_mode="normal";active.capture_field=null;return apply_scanned_quantity(command);}
			if (/^CFG:QTY:MATERIAL:/.test(command)) {active.scan_mode="normal";active.capture_field=null;return handle_progress_material_quantity(active,command);}
			if (active.scan_mode === "checks") return handle_progress_check_scan(active,value);
			if (/^CFG:SELECT:|^CFG:CMD:(NEXT|PREVIOUS)_MATERIALS$/.test(command)) return handle_progress_material_quantity(active,command);
			throw new Error(__("Use a progress quantity label, choose an Operation Check, or scan Confirm / Cancel."));
		}).catch(error=>{progress_feedback(active,"error",__("Scan rejected"),material_run_error_message(error));}).finally(()=>{active.refresh?.();focus_progress_scanner();});
		active.scan_queue=next;return next;
	}

	async function progress_dialog(row) {
		const existing = state.active_progress_dialog;
		if (existing?.row?.name === row.name && existing.dialog.$wrapper.is(":visible") && (!existing.same_owner || existing.same_owner())) return focus_progress_scanner();
		const owner = {token:state.session_token,employee:state.operator?.employee,card:state.context?.card?.name,
			cycle:state.context?.cycle?.name,user:frappe.session?.user,route:frappe.get_route?.().join("/"),qr:state.context?.card?.qr_code || state.context?.card?.card_number};
		const same_scope = () => owner.token === state.session_token && owner.employee === state.operator?.employee && owner.card === state.context?.card?.name && owner.cycle === state.context?.cycle?.name && owner.user === frappe.session?.user && owner.route === frappe.get_route?.().join("/");
		const opening = state.progress_open_request = (state.progress_open_request || 0)+1;
		const response = await frappe.call({ method: "cfg_kanban.api.operator.get_execution_form",
			args: { execution_name: row.name, capture_on: "Progress",
				operator_session_token: state.session_token } });
		if (opening !== state.progress_open_request || !same_scope()) return;
		state.active_progress_dialog?.dialog.hide();
		const definitions = response.message.fields || [];
		const material_choices = response.message.material_choices || [];
		const fields = [
			{ fieldname: "scanner_command", label: __("Scanner Command"), fieldtype: "Data",
				description: __("Scan quantity command cards here; no keypad is required.") },
			{ fieldname: "progress_validation", fieldtype: "HTML" },
			{ fieldtype: "HTML", options: `<div class="alert alert-info py-2">
				<strong>${__("Hands-free examples")}</strong>: <code>CFG:QTY:GOOD:+1</code> ·
				<code>CFG:QTY:REJECT:+1</code> · <code>CFG:CMD:CONFIRM</code> · <code>CFG:CMD:CANCEL</code>
			</div>` },
			{ fieldname: "good_qty", label: __("Good Qty"), fieldtype: "Float", reqd: 1 },
			{ fieldname: "reject_qty", label: __("Reject Qty"), fieldtype: "Float", default: 0,
				read_only: !state.operator.permissions.report_reject },
			{ fieldname: "notes", label: __("Notes"), fieldtype: "Small Text" },
			...(material_choices.length ? [
				{ fieldname: "material_choices_guide", fieldtype: "HTML", options: `<div class="alert alert-info">${__("Actual material use: leave zero for BOM-based use. Otherwise select a numbered material and scan Material Quantity in its own stock UOM. Lower input for the reported output requires a Work Order yield approval.")}<br>${material_choices.map((item,index) => `${index+1}. ${frappe.utils.escape_html(item.item_code)} (${frappe.utils.escape_html(item.stock_uom)})`).join("<br>")}</div>` },
				{ fieldname: "actual_materials", fieldtype: "Table", label: __("Actual Material Used"), cannot_add_rows: true, cannot_delete_rows: true, in_place_edit: true,
					fields: [ { fieldname: "rule_row", fieldtype: "Data", hidden: 1 },
						{ fieldname: "item_code", fieldtype: "Data", label: __("Item"), read_only: 1, in_list_view: 1 },
						{ fieldname: "stock_uom", fieldtype: "Data", label: __("Stock UOM"), read_only: 1, in_list_view: 1 },
						{ fieldname: "qty", fieldtype: "Float", label: __("Actual Used Qty (0 = BOM)"), in_list_view: 1 } ], data: material_choices }
			] : []),
			{ fieldname: "progress_check_guide", fieldtype: "HTML" },
			{ fieldtype: "Section Break", label: __("Operation Checks") },
			...definitions.map(dialog_field),
		];
		let active;
		const dialog = new frappe.ui.Dialog({
			title: __("Report Progress: {0}", [row.operation]), fields,
			primary_action_label: __("Submit Progress"),
			primary_action: (values) => {
				if (active.submitting || active.uncertain || !active.same_owner()) return active.submit_promise;
				const issues = progress_check_issues(active);
				if (issues.length) {progress_feedback(active,"error",__("Complete operation checks"),issues[0].message);focus_progress_scanner();return;}
				const dynamic_values = visible_dynamic_definitions(definitions, values).map((definition) => ({
					field_key: definition.field_key, label: definition.label,
					field_type: definition.field_type, value: values[`dynamic_${definition.field_key}`], unit: definition.unit,
				}));
				active.submitting=true;active.freeze(true);active.refresh();
				active.submit_promise=(async()=>{
					let submitted;
					try {
						submitted = await frappe.call({ method: "cfg_kanban.api.operator.submit_progress", args: {
							execution_name: row.name, good_qty: values.good_qty, reject_qty: values.reject_qty,
							material_usage: Object.fromEntries((values.actual_materials || []).filter(item => Number(item.qty) > 0).map(item => [item.rule_row,Number(item.qty)])),
							notes: values.notes, values: dynamic_values, event_token: frappe.utils.get_random(16),
							operator_session_token: owner.token,
						}, silent:true, freeze:true });
					} catch(error) {
						active.uncertain=!(error?.exc_type || error?.responseJSON?.exc_type);
						progress_feedback(active,"error",active.uncertain ? __("Report outcome not confirmed") : __("Progress rejected"),material_run_error_message(error));
					} finally {
						active.submitting=false;
						if (!active.uncertain) active.freeze(false);
						if (dialog.$wrapper.is(":visible")) {active.refresh();focus_progress_scanner();}
					}
					if (!submitted) return;
					const current=active.same_owner();dialog.hide();if (!current) return;
					const deferred = submitted.message?.erp_result?.auto_submit_deferred;
					frappe.show_alert({ message: deferred
						? __("Progress recorded. Job Card auto-submit is waiting for the WIP-bin prerequisite.")
						: __("Progress recorded"), indicator: deferred ? "blue" : "green" }, 7);
					await load_card(owner.qr);
				})();
				return active.submit_promise;
			},
		});
		active = {dialog,row,definitions,material_page:0,material_index:material_choices.length === 1 ? 0 : null,
			scan_mode:"normal",quantity_touched:false,scan_queue:Promise.resolve(),submitting:false,uncertain:false};
		state.active_progress_dialog=active;
		active.same_owner = () => state.active_progress_dialog === active && same_scope();
		active.refresh = () => refresh_progress_coach(active);
		active.set_feedback = (tone,title,detail) => progress_feedback(active,tone,title,detail);
		const editable_fields=fields.filter(field=>field.fieldname && field.fieldname !== "scanner_command" && !["HTML","Button"].includes(field.fieldtype))
			.map(field=>({fieldname:field.fieldname,read_only:field.read_only || 0}));
		active.freeze = frozen => {
			for (const field of editable_fields) dialog.set_df_property(field.fieldname,"read_only",frozen ? 1 : (field.read_only || 0));
			dialog.get_primary_btn().prop?.("disabled",frozen);
		};
		dialog.onhide = () => {
			active.coach?.destroy();
			if (state.active_progress_dialog === active) state.active_progress_dialog=null;
			focus_scanner();
		};
		dialog.show();
		active.coach=mount_progress_coach(active,active.same_owner);
		active.refresh_visibility=configure_dynamic_visibility(dialog, definitions);
		refresh_progress_material_guide(active);
		const command_field = dialog.get_field("scanner_command");
		command_field.$input.attr({ autocomplete: "off", inputmode: "none" });
		command_field.$input.on("keydown.cfg_progress_scanner", (event) => {
			if (event.key !== "Enter" && event.key !== "Tab") return;
			event.preventDefault();
			progress_scan_input(active,command_field.$input.val());
		});
		dialog.$wrapper.on("change.cfg_progress_coach", "[data-fieldname] :input", event=>{
			if (active.submitting || active.uncertain || !active.same_owner()) return;
			const fieldname=event.target.closest("[data-fieldname]")?.dataset.fieldname;
			if (["good_qty","reject_qty"].includes(fieldname)) {active.quantity_touched=true;progress_feedback(active,"info",__("Quantity entered"),dialog.get_value(fieldname));}
			active.refresh();
		});
		active.refresh();focus_progress_scanner();
	}

	function dialog_field(definition) {
		const types = { Data: "Data", Int: "Int", Float: "Float", Check: "Check", Select: "Select",
			Date: "Date", Datetime: "Datetime", Text: "Small Text" };
		return { fieldname: `dynamic_${definition.field_key}`, label: definition.label,
			fieldtype: types[definition.field_type] || "Data", reqd: definition.mandatory,
			options: definition.options, default: definition.default_value, read_only: definition.read_only,
			description: definition.unit ? `${__("Unit")}: ${definition.unit}` : "" };
	}

	function configure_dynamic_visibility(dialog, definitions) {
		if (!definitions.length) return () => {};
		const refresh = () => {
			const values = {};
			definitions.forEach((definition) => {
				values[`dynamic_${definition.field_key}`] = dialog.get_value(`dynamic_${definition.field_key}`);
			});
			const visible = new Set(visible_dynamic_definitions(definitions, values).map((row) => row.field_key));
			definitions.forEach((definition) => {
				const fieldname = `dynamic_${definition.field_key}`;
				const field = dialog.get_field(fieldname);
				const is_visible = visible.has(definition.field_key);
				const hidden = !is_visible;
				const required = is_visible && Boolean(Number(definition.mandatory));
				if (Boolean(field.df.hidden) !== hidden) dialog.set_df_property(fieldname, "hidden", hidden);
				if (Boolean(field.df.reqd) !== required) dialog.set_df_property(fieldname, "reqd", required);
			});
		};
		dialog.$wrapper.off(".cfg_visible").on(
			"change.cfg_visible",
			"[data-fieldname^='dynamic_'] :input",
			refresh,
		);
		refresh();
		return refresh;
	}

	function visible_dynamic_definitions(definitions, dialog_values) {
		const rows = Object.fromEntries(definitions.map((row) => [row.field_key, row]));
		const values = Object.fromEntries(definitions.map((row) => [row.field_key,
			dialog_values[`dynamic_${row.field_key}`] ?? row.default_value]));
		const memo = {};
		const visible = (key, trail = []) => {
			if (Object.prototype.hasOwnProperty.call(memo, key)) return memo[key];
			if (trail.includes(key)) return false;
			const parsed = parse_visible_condition(rows[key].visible_condition);
			if (!parsed) return (memo[key] = true);
			let actual = values[parsed.field_key];
			if (rows[parsed.field_key] && !visible(parsed.field_key, [...trail, key])) actual = null;
			return (memo[key] = evaluate_visible_condition(parsed, actual));
		};
		return definitions.filter((row) => visible(row.field_key));
	}

	function parse_visible_condition(condition) {
		let expression = String(condition || "").trim();
		if (!expression) return null;
		expression = expression.replace(/^eval:\s*/i, "");
		const match = expression.match(/^(?:doc\.)?([A-Za-z][A-Za-z0-9_]*)(?:\s*(==|!=|=)\s*(.+))?$/);
		if (!match) return { invalid: true };
		let field_key = match[1];
		if (field_key.startsWith("dynamic_")) field_key = field_key.slice(8);
		return { field_key, operator: match[2] === "=" ? "==" : match[2], expected: parse_condition_value(match[3]) };
	}

	function parse_condition_value(value) {
		if (value === undefined) return undefined;
		const text = String(value).trim(); const lower = text.toLowerCase();
		if (["true", "yes", "on"].includes(lower)) return true;
		if (["false", "no", "off"].includes(lower)) return false;
		if (["none", "null"].includes(lower)) return null;
		if (/^-?(?:\d+\.?\d*|\.\d+)$/.test(text)) return Number(text);
		if ((text.startsWith("\"") && text.endsWith("\"")) || (text.startsWith("'") && text.endsWith("'"))) return text.slice(1, -1);
		return text;
	}

	function evaluate_visible_condition(parsed, actual) {
		if (!parsed || parsed.invalid) return false;
		if (!parsed.operator) return condition_truthy(actual);
		let equal;
		if (typeof parsed.expected === "boolean") equal = condition_truthy(actual) === parsed.expected;
		else if (typeof parsed.expected === "number") equal = Number(actual) === parsed.expected;
		else if (parsed.expected === null) equal = actual === null || actual === undefined || actual === "";
		else equal = String(actual ?? "") === String(parsed.expected);
		return parsed.operator === "==" ? equal : !equal;
	}

	function condition_truthy(value) {
		if (value === null || value === undefined || value === false || value === 0) return false;
		return !["", "0", "false", "no", "off", "none", "null"].includes(String(value).trim().toLowerCase());
	}

	async function show_timeline(cycle_name) {
		const response = await frappe.call({ method: "cfg_kanban.api.operator.get_cycle_timeline",
			args: { cycle_name, operator_session_token: state.session_token } });
		const e = frappe.utils.escape_html;
		const rows = response.message.events.map((event) => `<div class="mb-3">
			<strong>${e(event.event_type)}</strong> <span class="text-muted">${e(event.event_datetime)}</span>
			<div>${e(event.previous_state || "")} ${event.new_state ? "→ " + e(event.new_state) : ""}${event.qty ? " · " + e(event.qty) : ""}</div>
			${event.reference_name ? `<small>${e(event.reference_doctype)}: ${e(event.reference_name)}</small>` : ""}</div>`).join("");
		const dialog = new frappe.ui.Dialog({ title: __("Cycle Timeline: {0}", [cycle_name]), size: "large" });
		dialog.$body.html(rows || `<div class="text-muted">${__("No events recorded yet.")}</div>`);
		dialog.show();
	}

	function indicator(status) {
		if (["Available", "Ready", "Completed", "Produced"].includes(status)) return "green";
		if (["Blocked", "Failed", "Cancelled"].includes(status)) return "red";
		if (["In Progress", "In Production", "Production Released"].includes(status)) return "blue";
		return "orange";
	}

	frappe.pages["kanban-operator"].on_page_show = async () => {
        await restore_operator();
        const owner = frappe.route_options?.cfg_reservation_owner_card;
        if (owner && state.operator && state.session_token) {
            delete frappe.route_options.cfg_reservation_owner_card;
            await load_card(owner);
        }
    };
	load_console();
};
