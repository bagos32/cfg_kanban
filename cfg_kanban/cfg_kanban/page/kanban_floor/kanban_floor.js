frappe.pages["kanban-floor"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Kanban Floor"), single_column: true });
	const state = { profile: null, timer: null, profiles: [], data: null, dragged: null, salesPage: 0, staleTimer: null, syncExpires: 0, loadSerial: 0, stockDialog: null,
        sequence: null, sequenceTimer: null, sequencePaused: false, sequenceTurned: 0, sequenceNeedsDwell: false, pageCount: 1, sourceProfile: null, visible: true, initialised: false };
	const profile_field = page.add_field({
		label: __("Display Profile"), fieldtype: "Select", fieldname: "profile",
		change: () => select_profile(profile_field.get_value()),
	});
	page.set_primary_action(__("Refresh"), () => load_dashboard(), "refresh");
	page.add_inner_button(__("Full Screen"), () => document.documentElement.requestFullscreen?.());
	const $root = $("<div class='cfg-floor mt-4'></div>").appendTo(page.main);

	async function initialise() {
		const response = await frappe.call({ method: "cfg_kanban.api.dashboard.get_profiles" });
		state.profiles = response.message || [];
		profile_field.df.options = state.profiles.map((row) => ({ label: row.profile_name, value: row.name }));
		profile_field.refresh();
		const requested = frappe.utils.get_url_arg("profile");
		const selected = state.profiles.find((row) => row.name === requested || row.profile_name === requested) || state.profiles[0];
		state.initialised = true;
		if (selected) {
			profile_field.set_value(selected.name);
			await select_profile(selected.name);
		} else {
			$root.html(`<div class="empty-state text-center p-5"><h4>${__("No active Dashboard Profile")}</h4>
				<p>${__("Create a CFG Kanban Dashboard Profile and select one or more workstations.")}</p></div>`);
		}
	}

	async function select_profile(name) {
		if (!name) return;
		if(state.profile!==name){state.profile=name;state.loadSerial++;state.sequence=null;state.sequencePaused=false;state.sequenceNeedsDwell=false;state.sourceProfile=null;clearTimeout(state.sequenceTimer);if(state.stockDialog){const old=state.stockDialog;state.stockDialog=null;old.hide();}clearTimeout(state.staleTimer);state.syncExpires=0;state.data=null;$root.empty();}
		state.profile = name; state.salesPage=0;
		history.replaceState(null, "", `${location.pathname}?profile=${encodeURIComponent(name)}`);
		await load_dashboard();
	}

	async function load_dashboard() {
		if (!state.profile || state.stockDialog || !state.visible) return;
		const serial=++state.loadSerial, requested_profile=state.profile, requested_at=performance.now();
		const args={profile_name:state.profile};
        if(state.sequence){args.sequence_position=state.sequence.index;args.sequence_version=state.sequence.version;}
		let response;
        try { response = await frappe.call({
			method: "cfg_kanban.api.dashboard.get_dashboard", args,
			freeze: !state.timer&&!state.sequence, freeze_message: __("Loading Kanban Floor..."),
		}); } catch(error) {
            if(state.profile!==requested_profile||serial!==state.loadSerial)return;
            dashboard_error();return;
        }
		if (state.profile!==requested_profile||serial!==state.loadSerial) return;
        const sequence=response.message.mode==='profile_sequence'?response.message.sequence:null;
        if(sequence)response.message=response.message.dashboard;
		if (["sales_order_delivery", "service_task_floor", "process_synchronization", "stock_balance"].includes(response.message.mode)) {
            try { await frappe.require("cfg_sales_delivery_queue.bundle.js"); }
            catch(error){
                if(state.profile!==requested_profile||serial!==state.loadSerial)return;
                dashboard_error(__('Dashboard display could not load. Refresh to retry.'));return;
            }
            if(state.profile!==requested_profile||serial!==state.loadSerial)return;
            clearTimeout(state.staleTimer);
            apply_snapshot(response.message,sequence);
            if(state.sequence||['process_synchronization','stock_balance'].includes(state.data.mode)){
                state.syncExpires=requested_at+(Number(state.data.profile.stale_seconds)||(state.sequence?Math.min(300,Math.max(30,2*Number(state.data.profile.refresh_interval_seconds||30))):12))*1000-Number(state.data.data_age_seconds||0)*1000;
                if(!check_sync_age()){schedule(5);return;}
                state.staleTimer=setTimeout(check_sync_age,Math.max(0,state.syncExpires-performance.now()));
            }else state.syncExpires=0;
            render_sales();
            schedule(response.message.profile.refresh_interval_seconds||30);return;
        }
		if (response.message.mode === "logistics") {
			try{await frappe.require("/assets/cfg_kanban/js/logistics_floor.js");}catch(error){if(state.profile===requested_profile&&serial===state.loadSerial)dashboard_error();return;}
			if (state.profile!==requested_profile||serial!==state.loadSerial) return;
			apply_snapshot(response.message,sequence);
			try{$root.html(window.cfg_logistics_floor.render(response.message,frappe.utils.escape_html));}catch(error){dashboard_error();return;}
            sequence_rendered(1,requested_at);
			schedule(response.message.profile.refresh_interval_seconds || 30);
			return;
		}
        clearTimeout(state.staleTimer);
        apply_snapshot(response.message,sequence);
        state.syncExpires=requested_at+Math.min(300,Math.max(30,2*Number(response.message.profile.refresh_interval_seconds||30)))*1000;
        if(!check_sync_age()){schedule(10);return;}
        state.staleTimer=setTimeout(check_sync_age,Math.max(0,state.syncExpires-performance.now()));
		try{render(response.message);}catch(error){dashboard_error();return;}
        sequence_rendered(1,requested_at);
		schedule(response.message.profile.refresh_interval_seconds || 30);
	}

    function apply_snapshot(data,sequence){
        const previous=state.sequence;
        if(sequence){
            if(!previous||previous.version!==sequence.version||previous.current_profile!==sequence.current_profile||previous.index!==sequence.index){
                state.salesPage=0;state.sequenceNeedsDwell=true;
            }else if(!state.data)state.sequenceNeedsDwell=true;
            state.sequence=sequence;state.sourceProfile=sequence.current_profile;
        }else{
            state.sequence=null;state.sequenceNeedsDwell=false;state.sourceProfile=state.profile;clearTimeout(state.sequenceTimer);
        }
        state.data=data;
    }

    function check_sync_age(){
        if(state.syncExpires && performance.now()>=state.syncExpires){
            const stock=state.data?.mode==='stock_balance',sync=state.data?.mode==='process_synchronization';state.data=null;clearTimeout(state.sequenceTimer);$root.empty().addClass('cfg-stock-unavailable').text(__(stock?'Stock data stale · balances cleared. Refresh to reconnect.':sync?'Data Stale · resource readiness cleared. Reconnecting…':'Dashboard data stale · values cleared. Refresh to reconnect.'));if(state.stockDialog)state.stockDialog.get_field('stock_detail').$wrapper.empty().text(__('Stock snapshot expired. Close and refresh the board.'));return false;
        }
        return true;
    }
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){check_sync_age();if(state.sequence){state.sequenceTurned=performance.now();if(state.data)arm_sequence();else load_dashboard();}}else clearTimeout(state.sequenceTimer);});

    function render_sales(){
        if(!state.data||!check_sync_age())return;
        let queue;
        try{
            queue=window.CFGDashboardList.render(state.data,{page:state.salesPage});
            // A fresh result may have fewer pages. Finish its last current page
            // instead of wrapping back to page one on every refresh.
            if(state.sequence&&state.salesPage>=queue.pages)queue=window.CFGDashboardList.render(state.data,{page:Math.max(0,queue.pages-1)});
        }catch(error){dashboard_error();return;}
        state.salesPage=queue.page;$root.empty().removeClass("cfg-supervisor cfg-stock-unavailable");$root[0].appendChild(queue.element);
        const nav=$("<div class='d-flex my-3' style='gap:8px'></div>").appendTo($root);
        $("<button class='btn btn-default btn-sm'></button>").text(__("Previous Page")).prop('disabled',queue.page===0).appendTo(nav).on('click',()=>{state.salesPage--;state.sequenceTurned=performance.now();render_sales();});
        $("<button class='btn btn-default btn-sm'></button>").text(__("Next Page")).prop('disabled',queue.page+1>=queue.pages).appendTo(nav).on('click',()=>{state.salesPage++;state.sequenceTurned=performance.now();render_sales();});
        sequence_rendered(queue.pages);
    }

    function dashboard_error(message){
        clearTimeout(state.staleTimer);clearTimeout(state.sequenceTimer);state.data=null;
        $root.empty().text(message||__(state.sequence?'Profile Sequence paused: could not refresh the selected Profile. Review access or configuration, then Refresh.':'Dashboard list could not refresh. Review access or profile scope, then Refresh.'));
        schedule(30);
    }

    function sequence_rendered(pages,requested_at){
        if(!state.sequence)return;
        if(state.sequenceNeedsDwell){state.sequenceTurned=performance.now();state.sequenceNeedsDwell=false;}
        state.pageCount=Math.max(1,pages);
        if(requested_at!==undefined){
            clearTimeout(state.staleTimer);
            const age=Math.min(300,Math.max(30,2*Number(state.data.profile.refresh_interval_seconds||30)));
            state.syncExpires=requested_at+age*1000-Number(state.data.data_age_seconds||0)*1000;
            if(!check_sync_age())return;
            state.staleTimer=setTimeout(check_sync_age,Math.max(0,state.syncExpires-performance.now()));
        }
        sequence_controls();arm_sequence();
    }

    function sequence_controls(){
        if(!state.sequence||!state.data)return;
        $root.find('.cfg-sequence-controls').remove();
        const s=state.sequence,bar=$("<div class='cfg-sequence-controls d-flex align-items-center mb-3' style='gap:12px;flex-wrap:wrap'></div>").prependTo($root);
        $('<strong></strong>').text(s.title).appendTo(bar);
        $('<span></span>').text(__('Profile')+' '+(s.index+1)+'/'+s.entries.length+' · '+s.entries[s.index].title+' · '+__('Page')+' '+(state.salesPage+1)+'/'+state.pageCount+' · '+s.page_seconds+'s / '+__('page')).appendTo(bar);
        $("<button class='btn btn-default btn-sm cfg-sequence-pause'></button>").text(__(state.sequencePaused?'Resume Sequence':'Pause Sequence')).appendTo(bar).on('click',toggle_sequence);
    }

    function toggle_sequence(){
        state.sequencePaused=!state.sequencePaused;state.sequenceTurned=performance.now();sequence_controls();arm_sequence();
    }

    function sequence_blocked(){
        return !state.visible||document.hidden||Boolean(state.stockDialog)||Boolean($('.modal:visible').length);
    }

    function arm_sequence(){
        clearTimeout(state.sequenceTimer);
        if(!state.sequence||!state.data||state.sequencePaused||!state.visible||document.hidden)return;
        const wait=sequence_blocked()?1000:Math.max(0,Number(state.sequence.page_seconds)*1000-(performance.now()-state.sequenceTurned));
        state.sequenceTimer=setTimeout(advance_sequence,wait);
    }

    async function advance_sequence(){
        if(!state.sequence||state.sequencePaused||!state.visible||document.hidden)return;
        if(sequence_blocked()){state.sequenceTurned=performance.now();arm_sequence();return;}
        if(!state.data||!check_sync_age()){await load_dashboard();return;}
        if(performance.now()-state.sequenceTurned<state.sequence.page_seconds*1000){arm_sequence();return;}
        if(state.salesPage+1<state.pageCount){
            state.salesPage++;state.sequenceTurned=performance.now();render_sales();return;
        }
        state.sequence.index=(state.sequence.index+1)%state.sequence.entries.length;
        state.salesPage=0;state.data=null;state.loadSerial++;clearTimeout(state.staleTimer);clearTimeout(state.timer);state.timer=null;
        $root.empty().text(__('Loading next Dashboard Profile…'));
        await load_dashboard();
    }

    async function stock_details(item_code,company){
        const data=state.data,profile=state.profile,source_profile=state.sourceProfile||profile;
        if(!data||data.mode!=='stock_balance'||state.stockDialog||!check_sync_age())return;
        clearTimeout(state.timer);state.timer=null;
        clearTimeout(state.sequenceTimer);
        const dialog=new frappe.ui.Dialog({title:__('Stock Warehouse Breakdown'),fields:[{fieldname:'stock_detail',fieldtype:'HTML'}]});
        state.stockDialog=dialog;
        const body=dialog.get_field('stock_detail').$wrapper;
        body.empty().text(__('Checking current access and saved stock snapshot…'));
        dialog.$wrapper.one('hidden.bs.modal',()=>{if(state.stockDialog===dialog){state.stockDialog=null;state.sequenceTurned=performance.now();if(state.profile===profile)load_dashboard();}});
        dialog.show();
        try{
            const response=await frappe.call({method:'cfg_kanban.api.dashboard.get_stock_breakdown',type:'POST',
                args:{profile_name:source_profile,item_code,company,snapshot_token:data.snapshot_token}});
            if(state.stockDialog!==dialog||state.profile!==profile||state.data!==data||!check_sync_age())return;
            const detail=response.message,number=v=>new Intl.NumberFormat(undefined,{maximumFractionDigits:detail.quantity_precision??3}).format(Number(v));
            body.empty();$('<p></p>').text(detail.item_code+' · '+detail.company+' · '+detail.stock_uom).appendTo(body);
            $('<p class="text-muted"></p>').text(__('Snapshot')+': '+detail.updated_at).appendTo(body);
            const table=$('<table class="cfg-stock-detail"></table>').appendTo(body);
            const heading=$('<tr></tr>').appendTo(table);$('<th></th>').text(__('Warehouse')).appendTo(heading);$('<th></th>').text(__('On Hand')).appendTo(heading);
            for(const row of detail.warehouses){const tr=$('<tr></tr>').appendTo(table);$('<td></td>').text(row.warehouse).appendTo(tr);$('<td class="text-right"></td>').text(number(row.qty)).appendTo(tr);}
            const total=$('<tr></tr>').appendTo(table);$('<th></th>').text(__('Company total')).appendTo(total);$('<th class="text-right"></th>').text(number(detail.qty)+' '+detail.stock_uom).appendTo(total);
        }catch(error){
            if(state.stockDialog!==dialog||state.profile!==profile)return;
            body.empty().text(__('Warehouse breakdown unavailable. Close and refresh to review access or updated stock.'));
            clearTimeout(state.staleTimer);clearTimeout(state.sequenceTimer);state.data=null;$root.empty().addClass('cfg-stock-unavailable').text(__('Stock Balance unavailable. Refresh to review access or saved scope.'));
        }
    }
    $root.on('click','.cfg-stock-drill',function(){stock_details($(this).attr('data-item'),$(this).attr('data-company'));});

	function schedule(seconds) {
		if (state.timer) clearTimeout(state.timer);
		state.timer = setTimeout(load_dashboard, Math.max(state.data?.mode==='process_synchronization'?5:10, seconds) * 1000 * (state.data?.mode==='process_synchronization'?0.85+Math.random()*0.3:1));
	}

	function render(data) {
		const e = frappe.utils.escape_html;
		const profile = data.profile;
		state.data = data;
		$root.empty().attr("data-columns", profile.column_count || 3);
		$root.toggleClass("cfg-supervisor", Boolean(profile.can_control_dispatch));
		$root.append(`<div class="cfg-floor-head mb-3"><div><h2>${e(profile.profile_name)}</h2>
			<div class="text-muted">${e(profile.view_type)} · ${e(profile.access_mode)}${profile.description ? " · " + e(profile.description) : ""}</div></div>
			<div class="text-muted">${__("Live refresh")}: ${e(profile.refresh_interval_seconds)}s</div></div>`);
		if (profile.show_statistics) render_statistics(data.statistics);
		const $grid = $("<div class='cfg-station-grid'></div>").appendTo($root);
		(data.stations || []).forEach((station) => render_station($grid, station));
		if (!(data.stations || []).length) {
			$grid.html(`<div class="alert alert-warning">${__("No workstation is configured for this profile.")}</div>`);
		}
		$root.append(`<small class="text-muted">${e(data.sequence_source || "")}</small>`);
	}

	function render_statistics(values) {
		const cards = [
			[__("Running"), values.running, "blue"], [__("Ready"), values.ready, "green"],
			[__("Waiting"), values.waiting, "orange"], [__("Blocked"), values.blocked, "red"],
			[__("Urgent"), values.urgent, "purple"], [__("Good / Target"), `${values.good_qty} / ${values.target_qty}`, "gray"],
		];
		$root.append(`<div class="cfg-kpis mb-4">${cards.map((row) => `<div class="cfg-kpi ${row[2]}">
			<span>${row[0]}</span><strong>${row[1]}</strong></div>`).join("")}</div>`);
	}

	function render_station($grid, station) {
		const e = frappe.utils.escape_html;
		const current = station.current || [];
		const paused = station.paused || [];
		const queue = station.queue || [];
		const $station = $(`<section class="cfg-station frappe-card"><header><div><h3>${e(station.workstation)}</h3>
			<span class="indicator-pill ${indicator(station.state)}">${e(station.state)}</span></div>
			<small>${__("Queued")}: ${station.total_queued || queue.length}</small></header></section>`).appendTo($grid);
		const $body = $("<div class='cfg-station-body'></div>").appendTo($station);
		if (current.length) current.forEach((row) => $body.append(execution_card(row, true)));
		else if (!(station.followups || []).length) $body.append(`<div class="cfg-idle">${__("No active work")}</div>`);
		if (paused.length) {
			$body.append(`<div class="cfg-queue-title cfg-paused-title">${__("Paused Work")}</div>`);
			paused.forEach((row) => $body.append(execution_card(row, true)));
		}
		if ((station.followups || []).length) {
			$body.append(`<div class="cfg-queue-title">${__("Output next actions")} · ${station.followups.length}</div>`);
			station.followups.forEach(row => $body.append(output_followup_card(row)));
		}
		$body.append(`<div class="cfg-queue-title">${__("Upcoming Queue")}</div>`);
		if (queue.length) queue.forEach((row, index) => $body.append(execution_card(row, false, index + 1)));
		else $body.append(`<div class="text-muted p-3">${__("Queue empty")}</div>`);
	}

	function output_followup_card(row) {
		const e = frappe.utils.escape_html, tone = row.tone === "error" ? "error" : "warning";
		const qty = row.qty == null || !Number.isFinite(Number(row.qty)) ? __("Unavailable") : Number(row.qty).toLocaleString(undefined,{maximumFractionDigits:3});
		return `<article class="cfg-output-followup ${tone}"><div class="cfg-job-title"><strong>${e(row.item_code)}</strong><span class="indicator-pill ${tone === "error" ? "red" : "orange"}">${e(row.status)}</span></div>
			<strong class="cfg-output-quantity">${e(qty)} ${e(row.stock_uom || "")}</strong>
			<p class="cfg-output-next">${e(row.next_action)}</p>
			${row.reported_qty != null ? `<div class="text-muted small">${__("Final operation good")}: ${e(row.reported_qty)} · ${__("ERP received")}: ${e(row.received_qty)} · ${__("Declared pending ERP")}: ${e(row.pending_declared_qty)}</div>` : ""}
			<div class="text-muted small">${e(row.company || "")} · ${e(row.work_order || "")}<br>${e(row.reference || "")}${row.tag_code ? " · " + e(row.tag_code) : ""}</div></article>`;
	}

	function execution_card(row, active, position) {
		const e = frappe.utils.escape_html;
		const supervisor = Boolean(state.data?.profile?.can_control_dispatch);
		const controllable = supervisor && ["Not Ready", "Ready", "Waiting Input", "Blocked"].includes(row.status) && row.dispatch_queue;
		let controls = controllable ? `<div class="cfg-dispatch-controls">
			<button class="btn btn-xs btn-default cfg-move-up" title="${__("Move earlier")}">↑</button>
			<button class="btn btn-xs btn-default cfg-move-down" title="${__("Move later")}">↓</button>
			<button class="btn btn-xs ${row.expedite ? "btn-warning" : "btn-default"} cfg-expedite">${row.expedite ? __("Remove urgent") : __("Urgent")}</button>
		</div>` : "";
		if (supervisor && row.status === "In Progress") controls = `<div class="cfg-dispatch-controls"><button class="btn btn-xs btn-warning cfg-pause-give-way">${__("Pause and Give Way")}</button></div>`;
		if (supervisor && row.status === "Paused") controls = `<div class="cfg-dispatch-controls"><button class="btn btn-xs btn-primary cfg-resume-work">${__("Resume Paused Work")}</button></div>`;
		return `<div class="cfg-job ${active ? "active" : "queued"} ${row.expedite || row.effective_priority === "Urgent" ? "urgent" : ""}"
			data-execution="${e(row.name)}" data-workstation="${e(row.workstation)}" data-queue-entry="${e(row.dispatch_queue || "")}" data-expedite="${row.expedite ? 1 : 0}" ${controllable ? `draggable="true"` : ""}>
			<div class="cfg-job-title">${position ? `<b>${position}</b>` : ""}<span><strong>${e(row.item_code || "-")}</strong>
			<small>${e(row.item_name || "")}</small></span><span class="indicator-pill ${indicator(row.status)}">${e(row.status)}</span></div>
			<div class="cfg-progress"><i style="width:${e(row.progress_percent || 0)}%"></i></div>
			<div class="cfg-job-data"><span>${e(row.operation || "-")}</span><span>${e(row.good_qty || 0)} / ${e(row.target_qty || 0)}</span></div>
			<div class="cfg-job-data"><span>${e(row.work_order || "No Work Order")}</span><span>${e(row.job_card || "No Job Card")}</span></div>
			<div class="cfg-job-foot"><span class="priority-${(row.effective_priority || row.priority || "normal").toLowerCase()}">${e(row.effective_priority || row.priority || "Normal")}</span>
			<span>${e(row.sequence_source || "")}</span><span>${e(row.readiness || "")}</span></div>
			${row.status === "Paused" ? `<div class="cfg-pause-detail"><strong>${__("Reason")}</strong>: ${e(row.pause_reason || "-")}<br><strong>${__("WIP")}</strong>: ${e(row.wip_disposition || "-")}<br><strong>${__("Machine")}</strong>: ${e(row.machine_condition || "-")}<br><strong>${__("ERP timer")}</strong>: ${row.erp_timer_was_active ? __("Was active and has been stopped") : __("Not used; Kanban time-log posting continues")}<br><strong>${__("Expected resume")}</strong>: ${e(row.expected_resume_on || "Not set")}</div>` : ""}${controls}</div>`;
	}

	function request_reason(title, action) {
		if (state.timer) clearTimeout(state.timer);
		const dialog = frappe.prompt([{ fieldname: "reason", fieldtype: "Small Text", label: __("Supervisor Reason"), reqd: 1 }],
			(values) => action(values.reason), title, __("Confirm"));
		dialog.$wrapper.one("hidden.bs.modal", () => {
			if (!state.timer) schedule(state.data?.profile?.refresh_interval_seconds || 30);
		});
	}

	async function save_order($station, reason) {
		const workstation = $station.find(".cfg-job.queued[data-workstation]").first().attr("data-workstation");
		const ordered = $station.find(".cfg-job.queued[data-queue-entry]").map((_, node) => $(node).attr("data-queue-entry")).get();
		await frappe.call({ method: "cfg_kanban.services.dispatch.reorder_queue", args: {
			profile_name: state.profile, workstation, ordered_queue_entries: ordered, reason,
		}, freeze: true, freeze_message: __("Saving dispatch sequence...") });
		frappe.show_alert({ message: __("Dispatch sequence updated"), indicator: "green" });
		await load_dashboard();
	}

	$root.on("dragstart", ".cfg-job.queued[data-queue-entry]", function (event) {
		state.dragged = this;
		event.originalEvent.dataTransfer.effectAllowed = "move";
		event.originalEvent.dataTransfer.setData("text/plain", $(this).attr("data-queue-entry"));
		$(this).addClass("dragging");
	}).on("dragover", ".cfg-job.queued[data-queue-entry]", function (event) {
		if (!state.dragged || this === state.dragged || $(this).attr("data-workstation") !== $(state.dragged).attr("data-workstation")) return;
		event.preventDefault();
		const rect = this.getBoundingClientRect();
		$(this)[event.originalEvent.clientY < rect.top + rect.height / 2 ? "before" : "after"](state.dragged);
	}).on("drop", ".cfg-job.queued[data-queue-entry]", function (event) {
		event.preventDefault();
		const $station = $(this).closest(".cfg-station");
		request_reason(__("Confirm Dispatch Reorder"), (reason) => save_order($station, reason));
	}).on("dragend", ".cfg-job.queued[data-queue-entry]", function () {
		$(this).removeClass("dragging"); state.dragged = null;
	}).on("click", ".cfg-move-up,.cfg-move-down", function () {
		const $job = $(this).closest(".cfg-job");
		const $other = $(this).hasClass("cfg-move-up") ? $job.prevAll(".cfg-job.queued").first() : $job.nextAll(".cfg-job.queued").first();
		if (!$other.length) return;
		$(this).hasClass("cfg-move-up") ? $other.before($job) : $other.after($job);
		const $station = $job.closest(".cfg-station");
		request_reason(__("Confirm Dispatch Reorder"), (reason) => save_order($station, reason));
	}).on("click", ".cfg-expedite", function () {
		const $job = $(this).closest(".cfg-job");
		const enable = $job.attr("data-expedite") !== "1";
		request_reason(enable ? __("Mark as Urgent") : __("Remove Urgent Override"), async (reason) => {
			await frappe.call({ method: "cfg_kanban.services.dispatch.set_expedite", args: {
				profile_name: state.profile, queue_entry: $job.attr("data-queue-entry"), expedite: enable ? 1 : 0, reason,
			}, freeze: true, freeze_message: __("Updating dispatch priority...") });
			await load_dashboard();
		});
	}).on("click", ".cfg-pause-give-way", function () {
		show_pause_dialog($(this).closest(".cfg-job"));
	}).on("click", ".cfg-resume-work", function () {
		const execution = $(this).closest(".cfg-job").attr("data-execution");
		request_reason(__("Resume Paused Work"), async (reason) => {
			await frappe.call({ method: "cfg_kanban.services.dispatch.resume_paused_work", args: {
				profile_name: state.profile, execution_name: execution, reason,
				event_token: frappe.utils.get_random(16),
			}, freeze: true, freeze_message: __("Resuming paused work...") });
			await load_dashboard();
		});
	});

	function show_pause_dialog($job) {
		const workstation = $job.attr("data-workstation");
		const station = (state.data?.stations || []).find((row) => row.workstation === workstation);
		const candidates = (station?.queue || []).filter((row) => row.status === "Ready" && row.dispatch_queue);
		if (!candidates.length) {
			frappe.msgprint({ title: __("No Ready Replacement"), message: __("Mark the urgent replacement Ready before pausing current work."), indicator: "orange" });
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Pause and Give Way"),
			fields: [
				{ fieldname: "replacement", label: __("Urgent Replacement"), fieldtype: "Select", reqd: 1,
					options: candidates.map((row) => ({ label: `${row.item_code} · ${row.work_order || row.kanban_cycle} · ${row.operation}`, value: row.dispatch_queue })) },
				{ fieldname: "reason", label: __("Supervisor Reason"), fieldtype: "Small Text", reqd: 1 },
				{ fieldname: "wip_disposition", label: __("WIP Disposition"), fieldtype: "Select", reqd: 1,
					options: "Remains Safely at Workstation\nReturned to WIP Warehouse\nTransferred to Holding Location\nQuality Hold\nMust Be Consumed Before Interruption",
					description: __("This records the supervisor decision. Any physical ERPNext stock transfer must still be posted through its validated Stock Entry.") },
				{ fieldname: "machine_condition", label: __("Machine Condition"), fieldtype: "Select", reqd: 1,
					options: "Ready for Compatible Product\nCleaning Required\nFull Changeover Required\nMaintenance Check Required" },
				{ fieldname: "expected_resume_on", label: __("Expected Resume On"), fieldtype: "Datetime" },
			],
			primary_action_label: __("Pause and Promote Urgent Work"),
			primary_action: async (values) => {
				await frappe.call({ method: "cfg_kanban.services.dispatch.pause_and_give_way", args: {
					profile_name: state.profile, execution_name: $job.attr("data-execution"),
					replacement_queue_entry: values.replacement, reason: values.reason,
					wip_disposition: values.wip_disposition, machine_condition: values.machine_condition,
					expected_resume_on: values.expected_resume_on, event_token: frappe.utils.get_random(16),
				}, freeze: true, freeze_message: __("Pausing current work and promoting the urgent order...") });
				dialog.hide();
				await load_dashboard();
			},
		});
		dialog.show();
	}

	function indicator(status) {
		if (["Running", "In Progress"].includes(status)) return "blue";
		if (["Ready", "Completed"].includes(status)) return "green";
		if (["Blocked"].includes(status)) return "red";
		return "orange";
	}

    frappe.pages['kanban-floor'].on_page_hide=()=>{
        state.visible=false;state.loadSerial++;clearTimeout(state.timer);clearTimeout(state.sequenceTimer);clearTimeout(state.staleTimer);
        if(state.stockDialog){const old=state.stockDialog;state.stockDialog=null;old.hide();}
        if(state.sequence){state.data=null;$root.empty();}
    };
    frappe.pages['kanban-floor'].on_page_show=()=>{state.visible=true;state.sequenceTurned=performance.now();check_sync_age();if(state.initialised)return load_dashboard();};
	$(window).on("beforeunload.cfg-kanban-floor", () => {clearTimeout(state.timer);clearTimeout(state.staleTimer);clearTimeout(state.sequenceTimer);});
	initialise();
};
