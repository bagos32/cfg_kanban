frappe.pages["kanban-supervisor"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Kanban Supervisor Action Centre"),
		single_column: true,
	});
	const state = { busy: false, active: true, routePanel: null, dispatchPanel: null, dispatchCount: 0, data: null, timer: null, type: "All", priority: "All", search: "" };
	const type_field = page.add_field({
		label: __("Signal Type"), fieldtype: "Select", fieldname: "signal_type",
		options: ["All", "Production Replenishment", "Certificate Process", "Purchase Replenishment", "Transfer Replenishment", "Stock Withdrawal", "Dispatch Approval"],
		default: "All", change: () => { state.type = type_field.get_value() || "All"; filters_changed(); },
	});
	const priority_field = page.add_field({
		label: __("Priority"), fieldtype: "Select", fieldname: "priority",
		options: ["All", "Urgent", "High", "Normal", "Low"], default: "All",
		change: () => { state.priority = priority_field.get_value() || "All"; filters_changed(); },
	});
	const search_field = page.add_field({
		label: __("Find"), fieldtype: "Data", fieldname: "search",
		placeholder: __("Item, card, cycle, supplier, DPL, Trip, customer or warehouse"),
		change: () => { state.search = (search_field.get_value() || "").trim().toLowerCase(); filters_changed(); },
	});
	page.set_primary_action(__("Refresh"), () => load(true), "refresh");
    page.add_inner_button(__('Identify Supervisor'), identify_supervisor);
	const native_signal_list = page.add_inner_button(__("Open Signal List"), () => frappe.set_route("List", "CFG Kanban Signal"));
	const native_live_map = page.add_inner_button(__("Supervisor Live Map"), () => frappe.set_route("kanban-trip-monitor"));
	const native_floor = page.add_inner_button(__("Production Floor"), () => frappe.set_route("kanban-floor"));
	const $root = $("<div class='cfg-supervisor-centre mt-4'></div>").appendTo(page.main);

	const $dispatch = $("<div class='cfg-supervisor-dispatch mt-4'></div>").appendTo(page.main);
	const $shortClose = $("<div class='cfg-supervisor-short-close mt-4'></div>").appendTo(page.main);
	const $routes = $("<div class='cfg-supervisor-routes mt-4'></div>").appendTo(page.main);
	const routeReady=frappe.require(['/assets/cfg_kanban/js/production_short_close.js','/assets/cfg_kanban/js/supervisor_signal_client.js','/assets/cfg_kanban/js/driver_route_actions.js','/assets/cfg_kanban/js/delivery_action_scanner.js','/assets/cfg_kanban/js/dispatch_recovery.js','/assets/cfg_kanban/js/delivery_proof_tools.js','/assets/cfg_kanban/js/supervisor_route_changes.js','/assets/cfg_kanban/js/supervisor_dispatch_approvals.js']).then(()=>{
        state.shortClosePanel = window.cfg_production_short_close.supervisor({frappe,host:$shortClose,
            token:()=>localStorage.getItem('cfg_kanban_operator_session'),error:public_error,
            busy:value=>{state.busy=value;if(!value)schedule();}});
        state.signalClient = window.cfg_supervisor_signal_client.create({
            storage: localStorage, token: () => localStorage.getItem('cfg_kanban_operator_session'),
            owner: () => state.data?.operator?.employee || 'native', nonce: () => frappe.utils.get_random(32),
            active: () => state.active && frappe.get_route()?.[0] === 'kanban-supervisor',
            rpc: async (method, args) => (await frappe.call({method, args})).message,
            wait: ms => new Promise(resolve => setTimeout(resolve, ms)),
            onBusy: busy => {state.busy = busy; if (state.timer) clearTimeout(state.timer); state.timer = null; if (!busy) schedule();},
            message: message => $root.find('.cfg-supervisor-message').text(message).show(),
        });
		state.routePanel=window.cfg_supervisor_route_changes.bind({frappe,host:$routes,storage:localStorage,locks:navigator.locks,nonce:()=>crypto.randomUUID(),
		 active:()=>state.active&&frappe.get_route()?.[0]==='kanban-supervisor',error:error=>error.message||__('Route review failed; refresh and retry.'),
		 onBusy:()=>{if(state.timer)clearTimeout(state.timer);state.timer=null;},onIdle:()=>schedule(),refresh:()=>load(false)});
		state.dispatchPanel=window.cfg_supervisor_dispatch_approvals.bind({frappe,host:$dispatch,storage:localStorage,nonce:()=>crypto.randomUUID(),
		 active:()=>state.active&&frappe.get_route()?.[0]==='kanban-supervisor',
		 error:error=>{const body=error.responseJSON||error;try{const messages=JSON.parse(body._server_messages||'[]');if(messages.length)return JSON.parse(messages[0]).message;}catch(_){}return body.message||body.exception||__('Dispatch Approval failed; review permissions and retry.');},
		 onBusy:()=>{if(state.timer)clearTimeout(state.timer);state.timer=null;},onIdle:()=>schedule(),
		 onCount:count=>{state.dispatchCount=count;render();}});
		state.routePanel.update(state.data?.route_changes||[]);if(!state.active){state.routePanel.hide();state.dispatchPanel.hide();}return state.routePanel;
	});
	async function show(){state.active=true;const panel=await routeReady;panel.show();state.dispatchPanel?.show();await load(false);const name=frappe.route_options?.cfg_route_change_request;if(name){delete frappe.route_options.cfg_route_change_request;await panel.openName(name);}}
	frappe.pages['kanban-supervisor'].on_page_show=show;
	frappe.pages['kanban-supervisor'].on_page_hide=()=>{state.active=false;if(state.timer)clearTimeout(state.timer);state.timer=null;state.routePanel?.hide();state.dispatchPanel?.hide();};

	async function load(freeze = false) {
        if (state.busy || (!freeze && $('.modal:visible').length)) return schedule();
        const operatorToken = localStorage.getItem('cfg_kanban_operator_session');
		try {
			const [main] = await Promise.allSettled([frappe.call({
				method: "cfg_kanban.api.supervisor.get_action_centre",
				args: { limit: 200, operator_session_token: operatorToken || undefined }, freeze,
				freeze_message: __("Loading supervisor actions..."),
			}), state.dispatchPanel?.refresh(freeze), state.shortClosePanel?.refresh()]);
			if(!state.active || operatorToken !== localStorage.getItem('cfg_kanban_operator_session'))return;
			if(main.status==='rejected')throw main.reason;
			state.data = main.value.message || {};
			state.routePanel?.update(state.data.route_changes||[]);
			render();
        } catch (error) {
            if (state.active && operatorToken === localStorage.getItem('cfg_kanban_operator_session')) {
                $root.empty().append($('<div class="alert alert-warning"></div>').text(public_error(error)));
            }
		} finally {
			schedule();
		}
	}

	function schedule() {
		if (state.timer) clearTimeout(state.timer);
		state.timer = null;
		if(state.active&&!state.busy&&!state.routePanel?.busy()&&!state.dispatchPanel?.busy())state.timer = setTimeout(() => load(false), 30000);
	}

	function filters_changed() {
		render();
		$routes.toggle(state.type!=="Dispatch Approval");
		state.dispatchPanel?.setFilters({type:state.type,priority:state.priority,search:state.search});
	}

	function render() {
		if (!state.data) return;
		const counts = state.data.counts || {};
        const native = state.data.permission_mode !== 'Mirrored ERP Roles' && state.data.permissions?.can_approve_signals;
        for (const button of [native_signal_list, native_live_map, native_floor]) button?.toggle?.(Boolean(native));
        $root.empty();
        const e = frappe.utils.escape_html;
        $('<div class="alert alert-info cfg-supervisor-message"></div>').text(state.data.message || '').toggle(Boolean(state.data.message)).appendTo($root);
        if (state.data.operator) $(`<div class="mb-3"><strong>${e(state.data.operator.employee_name || state.data.operator.employee)}</strong> · ${e(state.data.operator.employee)} · ${__('Mirror')}</div>`).appendTo($root);
		$root.append(`<div class="cfg-supervisor-kpis">
			${kpi(__("Dispatch approvals (page)"), state.dispatchCount, "orange")}
			${kpi(__("Route requests"), counts.route_changes || 0, "blue")}
			${kpi(__("Signal approvals"), counts.signals || 0, "orange")}
			${kpi(__("Service verification"), counts.service_verifications || 0, "blue")}
			${kpi(__("Process verification"), counts.process_verifications || 0, "purple")}
			${kpi(__("Document recovery"), counts.action_recoveries || 0, "orange")}
			${kpi(__("Production cancellation"), counts.production_cancellations || 0, "red")}
			${kpi(__("Open exceptions"), counts.exceptions || 0, "red")}
		</div>`);
		if(state.type!=="Dispatch Approval"){
			render_signals();
			render_attention();
		}
	}

	function render_signals() {
		const signals = (state.data.signals || []).filter(matches_signal);
		const $section = section(__("Signal Approval Queue"),
			__("Review the operational context before releasing production, certificate, purchase, transfer, or withdrawal work."),
			signals.length, "orange").appendTo($root);
		const $grid = $("<div class='cfg-action-grid'></div>").appendTo($section);
		if (!signals.length) return empty($grid, __("No signals match the current filters."));
		signals.forEach((row) => $grid.append(signal_card(row)));
	}

	function signal_card(row) {
		const e = frappe.utils.escape_html;
		const purchase = row.signal_type === "Purchase Replenishment";
		const certificate_process = row.signal_type === "Certificate Process";
		const purchase_detail = purchase && row.purchase_uom
			? `<div><small>${__("Planned supplier order")}</small><strong>${number(row.purchase_replenishment_qty)} ${e(row.purchase_uom)}</strong>
			<small>1 ${e(row.purchase_uom)} = ${number(row.purchase_uom_conversion_factor || 1)} ${e(row.stock_uom || "")}</small>
			<small>${e(row.purchase_execution_mode || "Material Request Only")}</small></div>` : "";
		const threshold_detail = row.trigger_source === "Inventory Threshold"
			? `<div><small>${__("Threshold balance")}</small><strong>${number(row.observed_balance_qty)} ${e(row.stock_uom || "")}</strong>
			<small>${e(row.balance_source || "")} · ${__("reorder below {0}; target {1}", [number(row.reorder_point_qty), number(row.target_stock_qty)])}</small></div>` : "";
		const error = row.error_message ? `<div class="alert alert-danger cfg-inline-alert">${e(row.error_message)}</div>` : "";
		const blocked = row.cycle_blocked ? `<span class="indicator-pill red">${__("Cycle blocked")}</span>` : "";
		const can_act = state.data.permissions?.can_approve_signals;
		const can_approve_row = can_act && row.can_approve !== false && ["Waiting Approval", "Validated", "Failed"].includes(row.status);
		const action_label = row.status === "Failed" ? __("Retry {0}", [row.approval_action]) : __("Approve · {0}", [row.approval_action]);
		const reference_label = purchase ? __("Supplier") : certificate_process ? __("Operation") : __("BOM");
		const reference_value = purchase ? row.supplier : certificate_process ? row.certificate_process_operation : row.bom;
		const $card = $(`<article class="cfg-action-card signal-${purchase ? "purchase" : certificate_process ? "certificate" : "production"}" data-name="${e(row.name)}">
			<header><div><span class="indicator-pill ${priority_indicator(row.priority)}">${e(row.priority || "Normal")}</span>
			<span class="indicator-pill ${status_indicator(row.status)}">${e(row.status)}</span>${blocked}</div>
			<small>${e(relative_time(row.requested_on))}</small></header>
			<h3>${e(row.item_code)} <small>${e(row.item_name || "")}</small></h3>
			<div class="cfg-signal-type">${e(row.signal_type)} · ${e(row.trigger_source || __("Manual / legacy"))} · ${e(row.company || "")}</div>
			<div class="cfg-action-facts">
				<div><small>${__("Replenishment demand")}</small><strong>${number(row.requested_qty)} ${e(row.stock_uom || "")}</strong><small>${e(row.kanban_card || __("Digital signal"))}</small></div>
				${threshold_detail}
				${purchase_detail}
				<div><small>${e(reference_label)}</small><strong>${e(reference_value || "-")}</strong><small>${e(row.master_name || "")}</small></div>
				<div><small>${__("Destination")}</small><strong>${e(row.destination_warehouse || "-")}</strong><small>${e(row.source_warehouse || "")}</small></div>
			</div>
			<div class="cfg-action-links">${doc_link("CFG Kanban Signal", row.name)} · ${doc_link("CFG Kanban Cycle", row.kanban_cycle)}
			${row.erp_reference_name ? ` · ${doc_link(row.erp_reference_doctype, row.erp_reference_name)}` : ""}</div>
			${error}<footer><button class="btn btn-sm btn-default cfg-review">${__("Review Details")}</button>
			${can_act && row.can_cancel !== false ? `<button class="btn btn-sm btn-danger cfg-cancel">${__("Cancel")}</button>
			${can_approve_row ? `<button class="btn btn-sm btn-primary cfg-approve">${e(action_label)}</button>` : `<span class="text-danger">${__("Resolve the block before approval")}</span>`}` : `<span class="text-muted">${__("Read-only role")}</span>`}</footer>
		</article>`);
        $card.find('.cfg-review').on('click', () => {
            if (row.permission_mode === 'Mirrored ERP Roles') {
                frappe.msgprint({title: __('Signal review'), message: [row.name, row.company, row.master_name,
                    row.signal_type, row.status, row.approval_action, row.error_message].filter(Boolean).map(e).join('<br>')});
            } else frappe.set_route('Form', 'CFG Kanban Signal', row.name);
        });
		$card.find(".cfg-approve").on("click", () => approve_signal(row));
		$card.find(".cfg-cancel").on("click", () => cancel_signal(row));
		return $card;
	}

	function render_attention() {
		const service = state.data.service_verifications || [];
		const process = state.data.process_verifications || [];
		const recoveries = state.data.action_recoveries || [];
		const cancellations = state.data.production_cancellations || [];
		const exceptions = state.data.exceptions || [];
		const $area = $("<div class='cfg-attention-columns'></div>").appendTo($root);
		render_simple_queue($area, __("Service Verification"), service, "blue", (row) => ({
			title: row.task_name, subtitle: [row.task_category, row.location || row.asset || row.workstation].filter(Boolean).join(" · "),
			meta: `${row.completed_by || "-"} · ${relative_time(row.completed_on)}`,
			doctype: "CFG Kanban Task", route: "kanban-tasks", route_label: __("Open Service Panel"),
		}));
		render_simple_queue($area, __("Process / QC Verification"), process, "purple", (row) => ({
			title: row.task_name, subtitle: [row.item_code, row.batch_no, row.linked_operation].filter(Boolean).join(" · "),
			meta: `${row.kanban_cycle || "-"} · ${relative_time(row.completed_on)}`,
			doctype: "CFG Kanban Process Task", route: "kanban-operator", route_label: __("Open Production Panel"),
		}));
		render_simple_queue($area, __("Document Action Recovery"), recoveries, "orange", (row) => ({
			title: `${row.task_name || row.source_name} · ${row.state}`,
			subtitle: [row.target_doctype, row.target_name, row.last_error].filter(Boolean).join(" · "),
			meta: `${row.operator_employee || "-"} · ${relative_time(row.last_retry_at || row.created_at)} · ${__("Evidence")}: ${row.evidence_reference_count || 0}`,
			doctype: "CFG Kanban DocType Action Run", route: "kanban-tasks",
			route_label: __("Open Service Panel"),
		}));
		render_simple_queue($area, __("Controlled Production Cancellation"), cancellations, "red", (row) => ({
			title: `${row.kanban_cycle} · ${row.status}`,
			subtitle: [row.item_code, row.work_order, row.reason_category].filter(Boolean).join(" · "),
			meta: `${__("Blockers")}: ${row.blocking_count || 0} · ${relative_time(row.last_assessed_on || row.requested_on)}`,
			doctype: "CFG Kanban Production Cancellation",
		}));
		render_simple_queue($area, __("Exceptions"), exceptions, "red", (row) => ({
			title: `${row.severity} · ${row.exception_type}`, subtitle: row.message,
			meta: `${row.status} · ${relative_time(row.raised_on)}`,
			doctype: "CFG Kanban Exception",
		}));
	}

	function render_simple_queue($area, title, rows, color, mapper) {
		const e = frappe.utils.escape_html;
		const $section = $(`<section class="cfg-attention-queue ${color}"><header><h3>${e(title)}</h3>
			<span class="indicator-pill ${color}">${rows.length}</span></header><div class="cfg-attention-list"></div></section>`).appendTo($area);
		const $list = $section.find(".cfg-attention-list");
		if (!rows.length) return empty($list, __("Nothing waiting."));
		rows.slice(0, 20).forEach((row) => {
			const view = mapper(row);
			const $item = $(`<div class="cfg-attention-item"><strong>${e(view.title || row.name)}</strong>
				<small>${e(view.subtitle || "")}</small><span>${e(view.meta || "")}</span>
				<div><button class="btn btn-xs btn-default cfg-record">${__("Review")}</button>
				${view.route ? `<button class="btn btn-xs btn-primary cfg-panel">${e(view.route_label)}</button>` : ""}</div></div>`).appendTo($list);
            if (row.permission_mode === 'Mirrored ERP Roles') $item.find('.cfg-record').remove();
			$item.find(".cfg-record").on("click", () => frappe.set_route("Form", view.doctype, row.name));
			$item.find(".cfg-panel").on("click", () => frappe.set_route(view.route));
		});
	}

    function public_error(error) {
        const body = error.responseJSON || error;
        try {const entries = JSON.parse(body._server_messages || '[]'); if (entries.length) return JSON.parse(entries[0]).message;} catch (_) {}
        return body.message || body.exception || __('Supervisor request failed. Your operator login is retained.');
    }

    function identify_supervisor() {
        if (state.busy) return frappe.msgprint(__('Wait for the pending Supervisor request before changing identity.'));
        const dialog = new frappe.ui.Dialog({title: __('Identify Supervisor'), fields: [
            {fieldname: 'credential', label: __('Scan Supervisor QR'), fieldtype: 'Data', reqd: 1},
            {fieldname: 'pin', label: __('PIN if required'), fieldtype: 'Password'},
        ], primary_action_label: __('Sign in'), primary_action: async values => {
            let credential = values.credential;
            try {credential = new URLSearchParams(new URL(credential).hash.replace(/^#/, '')).get('operator') || credential;} catch (_) {}
            try {
                const response = await frappe.call({method: 'cfg_kanban.api.operator.login_operator', args: {
                    token: credential, pin: values.pin || '', station: localStorage.getItem('cfg_kanban_station') || ''}});
                localStorage.setItem('cfg_kanban_operator_session', response.message.session_token);
                dialog.hide();
                await load(true);
            } catch (error) {frappe.msgprint({title: __('Supervisor identification'), message: public_error(error), indicator: 'red'});}
        }});
        dialog.show();
        dialog.get_field('credential')?.set_focus();
    }

    async function signal_action(action, args) {
        try {
            await routeReady;
            return await state.signalClient.perform(action, args);
        } catch (error) {
            const body = error.responseJSON || error;
            let message = body.message || body.exception || __('Supervisor action failed; review and retry.');
            try {const entries = JSON.parse(body._server_messages || '[]'); if (entries.length) message = JSON.parse(entries[0]).message;} catch (_) {}
            frappe.msgprint({title: __('Supervisor action not completed'), message, indicator: 'red'});
            return null;
        }
    }

	async function approve_signal(row) {
		frappe.confirm(__("Approve {0} for {1} and {2}?", [row.name, row.item_code, row.approval_action]), async () => {
            const value = await signal_action('approve', {signal_name: row.name});
            if (!value) return;
			if (value.purchase_execution && state.data?.permission_mode === 'Mirrored ERP Roles') {
                const info = value.purchase_execution;
                frappe.msgprint({title: __('Purchase result'), indicator: info.attention_required ? 'orange' : 'green',
                    message: [info.status, info.material_request, info.purchase_order, info.attention_required ? __('The existing Cycle needs office review; do not trigger another replenishment.') : ''].filter(Boolean).map(frappe.utils.escape_html).join('<br>')});
            } else if (value.purchase_execution) window.cfg_purchase_feedback.show(value);
			else frappe.show_alert({ message: __("Signal approved"), indicator: "green" });
			await load(true);
		});
	}

	function cancel_signal(row) {
		const dialog = new frappe.ui.Dialog({
			title: __("Cancel and Roll Back {0}", [row.name]),
			fields: [{ fieldname: "reason", label: __("Supervisor reason"), fieldtype: "Small Text", reqd: 1 }],
			primary_action_label: __("Cancel Signal"),
			primary_action: async (values) => {
                const value = await signal_action('cancel', {signal_name: row.name, reason: values.reason});
                if (!value) return;
				dialog.hide();
				frappe.show_alert({ message: __("Signal cancelled"), indicator: "green" });
				await load(true);
			},
		});
		dialog.show();
	}

	function matches_signal(row) {
		if (state.type !== "All" && row.signal_type !== state.type) return false;
		if (state.priority !== "All" && row.priority !== state.priority) return false;
		if (!state.search) return true;
		return [row.name, row.item_code, row.item_name, row.kanban_card, row.kanban_cycle,
			row.supplier, row.source_warehouse, row.destination_warehouse, row.company]
			.some((value) => String(value || "").toLowerCase().includes(state.search));
	}

	function section(title, subtitle, count, color) {
		return $(`<section class="cfg-action-section"><div class="cfg-section-head"><div><h2>${frappe.utils.escape_html(title)}</h2>
			<small>${frappe.utils.escape_html(subtitle)}</small></div><span class="indicator-pill ${color}">${count}</span></div></section>`);
	}
	function empty($target, message) { $target.html(`<div class="cfg-empty">${frappe.utils.escape_html(message)}</div>`); }
	function kpi(label, value, color) { return `<div class="cfg-supervisor-kpi ${color}"><span>${label}</span><strong>${value}</strong></div>`; }
	function number(value) { return format_number(value || 0, null, 2); }
	function relative_time(value) {
		if (!value) return __("Time unavailable");
		try { return frappe.datetime.prettyDate(value); }
		catch (error) { return String(value); }
	}
	function priority_indicator(value) { return value === "Urgent" ? "red" : value === "High" ? "orange" : value === "Low" ? "grey" : "blue"; }
	function status_indicator(value) { return value === "Failed" || value === "Blocked" ? "red" : value === "Validated" ? "blue" : "orange"; }
	function doc_link(doctype, name) {
        if (state.data?.permission_mode === 'Mirrored ERP Roles') return frappe.utils.escape_html(name || '-');
		if (!doctype || !name) return "-";
		const route = String(doctype).trim().toLowerCase().replace(/\s+/g, "-");
		return `<a href="/app/${route}/${encodeURIComponent(name)}">${frappe.utils.escape_html(name)}</a>`;
	}

	frappe.router?.on?.('change',()=>{if(frappe.get_route()?.[0]!=='kanban-supervisor')frappe.pages['kanban-supervisor'].on_page_hide();});
	$(window).on("beforeunload.cfg-kanban-supervisor", () => state.timer && clearTimeout(state.timer));
	show();
};
