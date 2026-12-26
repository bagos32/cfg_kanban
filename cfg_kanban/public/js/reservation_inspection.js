/* Exact reservation owners and recorded-use sources. Writes reuse controlled floor workflows. */
(function(root, factory) {
    const api = factory(root);
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.cfg_reservations = api;
})(typeof window === 'undefined' ? globalThis : window, function(root) {
    'use strict';
    const COMMANDS = ['RESERVATIONS','RESERVATION_SOURCE','RESERVATION_REFRESH','RESERVATION_NEXT',
        'RESERVATION_PREVIOUS','RESERVATION_REASON','RESERVATION_RELEASE','RESERVATION_RETRY',
        'RESERVATION_CONSUME_PENDING','RESERVATION_ALL','RESERVATION_OPEN_WORK'];
    const METHOD = 'cfg_kanban.services.reservation_inspection.';
    const references = ['work_order','job_card','cycle','card','process_execution','material_run','trace',
        'stock_entry','transfer_stock_entry','dispatch_plan','manifest','delivery_session','certificate_run','declaration','source_progress','source_code','source','bin','wip_warehouse'];
    function open(options) {
        const {frappe: f, token, employee, onClose=()=>{}, onOpenWork=()=>{}, notify=()=>{},
            translate: t=value=>value, storage=root.sessionStorage} = options;
        const openedToken=token(), openedEmployee=employee(), user=f.session?.user;
        if (!openedToken || !openedEmployee) {notify(t('Scan your operator QR before reviewing reservations.')); return null;}
        const storageKey='cfg-reservation-release-v1:'+user+':'+openedEmployee;
        let dialog, closed=false, busy=false, serial=0, page=0, data=null, preview=null, pending=null;
        let painting=false, initialising=true, armed=null, choices=[], selected=null, tail=Promise.resolve(), source=String(options.initialScan||'');
        let view='All', changed=false, message='', storageFailure=false;
        const same=()=>token()===openedToken && employee()===openedEmployee && f.session?.user===user;
        const alive=()=>!closed && same();
        const e=value=>f.utils.escape_html(String(value??''));
        function store(value) {
            if (!storage) throw Error(t('Browser storage is unavailable. Reopen with browser storage enabled before releasing.'));
            if (value) storage.setItem(storageKey,JSON.stringify(value)); else storage.removeItem(storageKey);
        }
        function focus(force=false) {
            root.setTimeout(()=>{
                if (!alive() || !dialog.$wrapper.is(':visible')) return;
                const jq=root.jQuery||root.$;
                if(typeof jq==='function'){
                    const top=jq('.modal:visible').last();
                    if(top.length&&!top.is(dialog.$wrapper))return;
                }
                const active=root.document?.activeElement;
                if (!force && active && dialog.$wrapper[0]?.contains?.(active) &&
                        ['INPUT','TEXTAREA','SELECT'].includes(active.tagName) && active!==dialog.get_field('scanner').$input?.[0]) return;
                dialog.get_field('scanner').set_focus();
            },80);
        }
        function tell(value) {message=t(value);if(alive()){paint();notify(message);}focus(true);}
        const request=async(method,args)=>{
            const response=await f.call({method:METHOD+method,args:{...args,operator_session_token:openedToken}});
            if(!same()){dialog.hide();throw Error('Operator changed');}
            return response.message;
        };
        const displayed=()=>choices.find(c=>c.value===dialog.get_value('selected'));
        function paint() {
            if(!alive()||painting)return;
            painting=true;
            try{
            choices=(data?.rows||[]).map(row=>({value:row.key,row,label:`${row.kind} · ${row.name} · ${row.quantity} ${row.stock_uom||''}`}));
            if(page>0)choices.push({value:'__previous__',label:t('Previous page')});
            if(data?.has_next)choices.push({value:'__next__',label:t('Next page')});
            dialog.set_df_property('selected','options',[{value:'',label:''},...choices.map(({value,label})=>({value,label}))]);
            const balances=(data?.balances||[]).map(b=>`<div class="frappe-card p-2 mb-2"><strong>${e(b.tag)} · ${e(b.item_code)} · ${e(b.warehouse)}</strong><br>${
                [['Posted tag stock',b.posted_qty],['Tag reserved',b.reserved_qty],['Material Run hold',b.material_hold],
                    ['Consume Pending (inside Material Run hold)',b.consume_pending],['After quantity holds',b.after_quantity_holds]]
                    .map(([label,qty])=>`${e(t(label))}: <strong>${e(qty)} ${e(b.stock_uom)}</strong>`).join(' · ')}<br><small>${e(t(b.note))}</small></div>`).join('');
            dialog.get_field('results').$wrapper.html(`${message?`<div class="alert alert-info" role="status">${e(message)}</div>`:''}${
                data?`<p><strong>${e(data.subject.label)}</strong> · ${e(data.subject.company)} · ${e(data.subject.work_order||'')}<br>${e(t('View'))}: ${e(t(view))} · ${e(t('Page'))} ${page+1} · ${data.total} ${e(t('matching records'))}</p>${balances}${
                    data.notices.map(n=>`<div class="text-warning">${e(t(n))}</div>`).join('')}<div class="alert alert-info">${choices.map((c,i)=>`${i+1}. ${e(c.label)}`).join('<br>')||e(t('No matching reservation or Consume Pending records.'))}</div>`:''}`);
            const row=selected;
            const details=row?`<div class="frappe-card p-3"><strong>${e(t(row.kind))} · ${e(row.name)}</strong><br>${e(row.item_code)} · ${e(row.quantity)} ${e(row.stock_uom)} · ${e(row.status)}<br>${
                references.filter(key=>row[key]).map(key=>`${e(t(key.replaceAll('_',' ')))}: <strong>${e(row[key])}</strong>`).join('<br>')}<br>${e(t(row.note))}</div>`:'';
            dialog.get_field('details').$wrapper.html(details);
            dialog.get_field('preview').$wrapper.html(preview?`<div class="alert alert-warning"><strong>${e(t('Review before release'))}: ${e(t(preview.action))}</strong><br>${
                preview.affected.map(r=>`${e(r.name)} · ${e(r.source)} · ${e(r.item_code)} · ${e(r.warehouse)} · ${e(t('Release'))} ${e(r.quantity)} ${e(r.stock_uom)}${r.used_qty!==undefined?' · '+e(t('Used retained'))+' '+e(r.used_qty):''}`).join('<br>')}<br>${e(t('Enter a reason, then Confirm. ERP Stock Entries are not submitted or deleted here.'))}</div>`:'');
            dialog.get_field('pending').$wrapper.html(pending?`<div class="alert alert-warning"><strong>${e(t('Retry original release'))}</strong><br>${e(pending.kind)} · ${e(pending.name)}<br>${e(t('The result was not confirmed. Confirm / Reservation Retry repeats only this original request.'))}</div>`:'');
            dialog.get_field('events').$wrapper.html(data?.events?.length?`<details><summary>${e(t('Recent reservation ledger events — history, not extra holds'))}</summary>${data.events.map(r=>`<p>${e(r.name)} · ${e(r.event_type)} · ${e(r.on)} · ${e(r.delta)} ${e(r.stock_uom)}${r.reference_name?' · '+e(r.reference_doctype)+' / '+e(r.reference_name):''}${r.details?' · '+e(Object.values(r.details).filter(Boolean).join(' · ')):''}</p>`).join('')}</details>`:'');
            dialog.set_df_property('release','hidden',row?.action?0:1);
            dialog.set_df_property('open_work','hidden',row?.owner_scan?0:1);
            dialog.set_df_property('retry','hidden',pending?0:1);
            dialog.set_df_property('selected','read_only',pending||busy?1:0);
            dialog.set_df_property('reason','read_only',pending||busy?1:0);
            dialog.set_df_property('source','read_only',pending||busy?1:0);
            if(busy)dialog.disable_primary_action();else dialog.enable_primary_action();
            }finally{painting=false;}
        }
        function editable() {
            if(!alive())return false;
            if(busy){tell('Wait for the current request to finish.');return false;}
            if(pending){tell('Retry the original release before changing its details.');return false;}
            return true;
        }
        async function load(reset=true) {
            if(!editable())return;
            if(reset)page=0;
            const value=String(dialog.get_value('source')||'').trim();
            source=value;selected=null;preview=null;data=null;armed=null;
            if(!source){tell('Scan a Card, bin or Stock Tag, then Refresh.');return;}
            const call=++serial;busy=true;void dialog.set_value('selected','');message=t('Reading reservation owners and pending consumption...');paint();
            try{
                const result=await request('inspect',{scan_value:source,page,view});
                if(!alive()||call!==serial)return;
                if(!result||!Array.isArray(result.rows)||result.rows.length>8||result.page!==page||!result.subject||!Array.isArray(result.balances))throw Error('Invalid reservation page');
                data=result;message='';if(!data.rows.length&&page>0){page=0;busy=false;return load(false);}paint();
            }catch(error){if(alive()&&call===serial){data=null;message=options.errorMessage?.(error,t('Could not read reservations. Refresh and check your current permissions.'))||t('Could not read reservations. Refresh and check your current permissions.');paint();}}
            finally{if(call===serial)busy=false;paint();focus(true);}
        }
        async function choose() {
            if(!editable())return;
            const choice=displayed();
            if(choice?.value==='__next__')return move(1);
            if(choice?.value==='__previous__')return move(-1);
            selected=choice?.row||null;preview=null;armed=null;message=selected?t('Review the exact owner below. Release is available only for supported unused/Draft reservations.'):t('Choose a displayed record with CFG:SELECT:1–10.');paint();focus(true);
        }
        async function move(step) {
            if(!editable())return;
            if(step>0&&!data?.has_next||step<0&&!page)return tell('No further reservation page in that direction.');
            page+=step;return load(false);
        }
        async function reviewRelease() {
            if(!editable())return;
            if(storageFailure)return tell('Unconfirmed release details could not be read. Review the original reservation with an administrator before attempting another release.');
            if(!selected?.action)return tell('Select a releasable Draft reservation or unused Material Run. Consume Pending requires settlement or controlled correction.');
            const row=selected;busy=true;preview=null;paint();
            try{
                const result=await request('preview_release',{scan_value:source,kind:row.action,name:row.action_name});
                if(!alive())return;
                if(!result?.expected||!Array.isArray(result.affected)||result.action!==row.action||result.name!==row.action_name)throw Error('Invalid release preview');
                preview=result;message=t('Review every affected quantity. Scan Reservation Reason, your reason, then Confirm.');paint();
            }catch(error){tell(options.errorMessage?.(error,t('Release review failed. Refresh the reservations.'))||'Release review failed. Refresh the reservations.');}
            finally{busy=false;paint();focus(true);}
        }
        async function confirm() {
            if(!alive()||busy)return;
            if(storageFailure&&preview)return tell('Browser release details need administrator review before another release.');
            if(!pending&&!preview)return choose();
            if(!pending){
                const reason=String(dialog.get_value('reason')||'').trim();
                if(!reason||reason.length>1000)return tell('Enter a release reason of up to 1000 characters.');
                pending={scan_value:source,kind:preview.action,name:preview.name,reason,expected:preview.expected,
                    event_token:options.nonce?.()||root.crypto?.randomUUID?.()};
                if(!pending.event_token){pending=null;return tell('A secure request token could not be created. Reopen the page.');}
                try{store(pending);}catch(error){pending=null;return tell(error.message);}
            }
            busy=true;paint();
            try{
                const outcome=await request('release',pending);
                if(!alive())return;
                if(!outcome || !(outcome.status==='Released' ||
                    (pending.kind==='Release unused Material Run' && outcome.material_run===pending.name &&
                        Number.isFinite(outcome.released_qty) && outcome.released_qty>=0))) {
                    throw Error(t('Release confirmation could not be verified. Retry the original request.'));
                }
                store(null);pending=null;preview=null;selected=null;changed=true;message=t('Reservation release confirmed. Recorded use remains intact.');notify(message);
                busy=false;await load();
            }catch(error){
                if(!alive())return;
                if(error?.exc_type||error?.responseJSON?.exc_type){store(null);pending=null;preview=null;}
                tell(options.errorMessage?.(error,pending?t('Release result is unknown. Retry the original request.'):t('Release was rejected. Refresh and review before retrying.'))||'Release was not confirmed. Retry the original request or Refresh after a rejection.');
            }finally{busy=false;paint();focus(true);}
        }
        async function command(raw) {
            if(!alive()){dialog.hide();return;}
            const text=String(raw||'').trim(),upper=text.toUpperCase();if(!text)return;
            if(upper==='CFG:CMD:CANCEL'){dialog.hide();return;}
            if(upper==='CFG:CMD:CONFIRM')return confirm();
            if(upper==='CFG:CMD:RESERVATION_RETRY')return pending?confirm():tell('There is no unconfirmed release to retry.');
            if(upper==='CFG:CMD:RESERVATION_RELEASE')return reviewRelease();
            if(upper==='CFG:CMD:RESERVATION_OPEN_WORK'){
                if(!editable()||!selected?.owner_scan)return tell('Select a record whose owning Card still has this active Cycle. Historical work remains identified by its original WO, Job Card and Cycle.');
                const row=selected;dialog.hide();return onOpenWork(row.owner_scan,row);
            }
            if(upper==='CFG:CMD:RESERVATION_REASON'){
                if(!editable())return;armed='reason';tell('Scan the release reason, then Confirm after reviewing the release.');return;
            }
            if(upper==='CFG:CMD:RESERVATION_SOURCE'){
                if(!editable())return;armed='source';tell('Scan the exact Card, bin or Stock Tag to inspect next.');return;
            }
            if(['CFG:CMD:RESERVATION_CONSUME_PENDING','CFG:CMD:RESERVATION_ALL'].includes(upper)){
                if(!editable())return;view=upper.endsWith('_ALL')?'All':'Consume Pending';return load();
            }
            if(['CFG:CMD:RESERVATIONS','CFG:CMD:RESERVATION_REFRESH'].includes(upper))return load();
            if(['CFG:CMD:RESERVATION_NEXT','CFG:CMD:NEXT_MATERIALS'].includes(upper))return move(1);
            if(['CFG:CMD:RESERVATION_PREVIOUS','CFG:CMD:PREVIOUS_MATERIALS'].includes(upper))return move(-1);
            const pick=upper.match(/^CFG:SELECT:(10|[1-9])$/);
            if(pick){if(!editable())return;const choice=choices[Number(pick[1])-1];if(!choice)return tell('Choose a displayed record number.');await dialog.set_value('selected',choice.value);return choose();}
            if(upper.startsWith('CFG:'))return tell('Use a reservation command, numbered choice, Confirm or Cancel.');
            if(!editable())return;
            if(armed==='reason'){armed=null;await dialog.set_value('reason',text);tell('Reason captured. Review the quantities, then Confirm.');return;}
            armed=null;await dialog.set_value('source',text);return load();
        }
        function submitScan(value) {
            // Cancel remains usable while a request is waiting on the network.
            // Its exact pending release is already retained for safe reopening.
            if(String(value||'').trim().toUpperCase()==='CFG:CMD:CANCEL'){
                dialog.hide();return Promise.resolve();
            }
            return queue(()=>command(value));
        }
        function queue(work){tail=tail.then(work).catch(error=>{if(alive())tell(error.message||'Reservation action failed.');}).finally(()=>focus(true));return tail;}
        const field=(name,label,type,extra={})=>({fieldname:name,label:t(label),fieldtype:type,...extra});
        dialog=new f.ui.Dialog({title:t('Reservations & Consume Pending'),size:'extra-large',fields:[
            field('source','Scanned Card / Bin / Stock Tag','Data',{default:source,onchange:()=>{if(initialising||pending||busy)return;data=null;preview=null;selected=null;paint();}}),
            field('refresh','Refresh Reservations','Button',{click:()=>queue(()=>load())}),
            field('consume_pending','Consume Pending Only','Button',{click:()=>queue(()=>command('CFG:CMD:RESERVATION_CONSUME_PENDING'))}),
            field('all','All Reservations','Button',{click:()=>queue(()=>command('CFG:CMD:RESERVATION_ALL'))}),
            field('results','','HTML'),field('selected','Select Reservation / Pending Use','Select',{options:[],onchange:()=>{if(!painting&&!initialising&&!busy&&!pending){selected=displayed()?.row||null;preview=null;paint();}}}),
            field('details','','HTML'),field('open_work','Open Owning Work Card','Button',{click:()=>queue(()=>command('CFG:CMD:RESERVATION_OPEN_WORK'))}),
            field('release','Review Release','Button',{click:()=>queue(()=>reviewRelease())}),field('preview','','HTML'),
            field('reason','Supervisor Release Reason','Small Text'),field('pending','','HTML'),
            field('retry','Retry Original Release','Button',{click:()=>queue(()=>confirm())}),field('events','','HTML'),
            field('help','','HTML',{options:`<div class="alert alert-success"><strong>${e(t('Scanner Ready'))}</strong><br>${e(t('Scan a Card/bin/tag or Select 1–10. Reservation Release reviews an unused/Draft hold; Reservation Reason arms the next reason scan. Confirm releases only after that review. Consume Pending keeps its original settlement/correction workflow. Next/Previous page; Cancel closes safely.'))}</div>`}),
            field('scanner','Scanner Input','Data')],primary_action_label:t('Select / Confirm Reviewed Release'),primary_action:()=>queue(()=>confirm())});
        dialog.onhide=()=>{if(closed)return;closed=true;serial++;data=null;selected=null;preview=null;onClose({changed});};
        dialog.show();initialising=false;
        const scanner=dialog.get_field('scanner');
        scanner.$input.attr({autocomplete:'off',inputmode:'none'}).on('keydown.cfg_reservations',event=>{
            if(!['Enter','Tab'].includes(event.key)||event.shiftKey||event.altKey||event.ctrlKey||event.metaKey||event.isComposing)return;
            const value=String(scanner.$input.val()||'').trim();if(!value&&event.key==='Tab')return;
            event.preventDefault();event.stopPropagation();scanner.$input.val('');void dialog.set_value('scanner','');if(value)submitScan(value);
        });
        try{
            const saved=storage?.getItem(storageKey);
            if(saved){const parsed=JSON.parse(saved);if(parsed&&typeof parsed.scan_value==='string'&&parsed.event_token&&parsed.expected&&parsed.kind&&parsed.name&&parsed.reason){pending=parsed;source=pending.scan_value;void dialog.set_value('source',source);message=t('An earlier release has an unconfirmed result. Retry its original request before changing the source.');}else{throw Error('Invalid retained release');}}
        }catch(_){storageFailure=true;message=t('Stored release details could not be read. Check browser storage before attempting a release.');}
        paint();const ready=pending?Promise.resolve():queue(()=>load());focus(true);
        return {dialog,ready,scan:submitScan,focus,close:()=>dialog.hide(),
            get visible(){return alive()&&dialog.$wrapper.is(':visible');}};
    }
    return {open,COMMANDS};
});
