/* One read-only renderer for Desk and the paired network display. No ERP writes. */
(function(root){
    'use strict';
    function el(tag,text,cls){var n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;}
    function stockCards(data,options){return options.network&&data.mode==='stock_balance'&&(data.columns.length>9||root.innerWidth<root.innerHeight);}
    function size(data,options){
        var wanted=Number(data.profile.page_rows)||8;
        if(!options.network)return wanted;
        var portrait=root.innerWidth<root.innerHeight,scale=Number(options.scale||100)/100;
        var available=root.innerHeight*.60;
        var font=Math.max(18,Math.min(64,root.innerWidth*.0155))*.92*.85*scale;
        if(stockCards(data,options)){
            var stockFont=(portrait?Math.max(20,Math.min(64,root.innerWidth*.023)):Math.max(18,Math.min(64,root.innerWidth*.0155)))*.92*.85*scale;
            var cardHeight=Math.ceil(data.columns.length/(portrait?2:4))*Math.max(80*scale,stockFont*3.6+root.innerHeight*.02)+stockFont*2;
            return Math.max(1,Math.min(wanted,Math.floor(available/cardHeight)));
        }
        if(data.mode==='service_task_floor'&&portrait)return Math.max(1,Math.min(wanted,Math.floor(available/((Math.ceil(data.columns.length/2)*80+100)*scale))));
        if(data.mode==='service_task_floor'&&scale>1.15)return Math.max(1,Math.min(wanted,Math.floor((available-Math.max(0,(data.warnings||[]).length-1)*font*6)/(font*6+root.innerHeight*.025))));
        return Math.max(1,Math.min(wanted,Math.floor(available/(portrait?340*scale:Math.max(90,font*5+root.innerHeight*.025)))));
    }
    function value(row,column){
        var v=row[column.key];
        if(column.kind==='stock_quantity'){
            if(v===null||v===undefined)return 'Unavailable';
            if(column.display_format==='Text')return String(v);
            var digits=column.display_format==='Whole Number'?0:column.display_format==='One Decimal'?1:column.precision??3;
            return new Intl.NumberFormat(undefined,{maximumFractionDigits:digits}).format(Number(v));
        }
        if(column.kind==='supply')return row.supply_mode==='Make to Order'?'In production: '+(row.in_making_qty===null?'—':row.in_making_qty+' '+row.uom):'Allocated ready: '+(row.ready_qty===null?'Unknown':row.ready_qty+' '+row.uom);
        if(column.kind==='percent'&&(v===null||v===undefined))return row.production_state||'—';
        if(column.key==='delivery_date'&&!v)return 'Missing date';
        if(v===null||v===undefined||v==='')return column.key==='evidence_count'?'Unknown':'—';
        if(column.display_format==='Text')return String(v);
        if(column.display_format==='Date Only'&&/^\d{4}-\d\d-\d\d/.test(String(v)))return String(v).slice(0,10);
        if((column.display_format==='Date and Time'||column.kind==='datetime')&&/^\d{4}-\d\d-\d\d/.test(String(v)))return String(v).replace('T',' ').slice(0,16);
        if(column.display_format==='Whole Number'||column.display_format==='One Decimal')return Number(v).toFixed(column.display_format==='One Decimal'?1:0)+(column.kind==='minutes'?' min':'');
        if(column.kind==='minutes')return Number(v).toFixed(1)+' min';
        if(column.kind==='quantity')return v===null||v===undefined?'—':String(v)+' '+row.uom;

        if(column.kind==='percent')return v===null||v===undefined?row.production_state||'—':Number(v).toFixed(1)+'%';
        if(column.key==='delivery_date')return (v||'Missing date')+(row.date_source==='Order fallback'?' (order)':'');
        return String(v);
    }
    function render(data,options){
        options=options||{};
        var stock=data.mode==='stock_balance';
        var per=size(data,options),pages=Math.max(1,Math.ceil(data.rows.length/per));
        var page=Math.max(0,Number(options.page)||0)%pages,rows=data.rows.slice(page*per,(page+1)*per);
        var service=data.mode==='service_task_floor';
        var section=el('section',undefined,'cfg-soq'+(stock?' cfg-stock-floor':service?' cfg-service-floor':'')+(options.network?' cfg-soq-network':'')+(stockCards(data,options)?' cfg-stock-cards':''));
        var header=el('div',undefined,'cfg-soq-heading');header.appendChild(el('h2',data.profile.title));
        header.appendChild(el('small',(stock?'Posted ERP On Hand · refreshed '+data.updated_at:service?data.profile.layout:'Sales Order item commitments')+' · '+data.today+' · Page '+(page+1)+'/'+pages));section.appendChild(header);
        if(data.profile.show_statistics){
            var stats=el('div',undefined,'cfg-soq-stats');
            (stock?['items','companies','warehouses'].concat(data.statistics.below_safety===undefined?[]:['below_safety']):service?['assigned','waiting','in_progress','awaiting_verification','correction_required','completed','cancelled','bypassed','overdue','due_soon','unassigned']:['Overdue','Due Today','Due Tomorrow','Upcoming','Missing Date','On Hold','Delivered']).forEach(function(k){
                if(k==='Delivered'&&!data.statistics[k])return;
                var count=el('span',((data.statistics_labels||{})[k]||k)+(stock?': ':service?' tasks: ':' lines: ')+Number(data.statistics[k]||0),'cfg-soq-count '+k.toLowerCase().replace(/\s/g,'-'));
                if(service){var colorKey={assigned:'waiting',awaiting_verification:'verification',correction_required:'correction'}[k]||k;count.style.borderColor=(data.profile.colors||{})[colorKey]||'#8198b855';}
                stats.appendChild(count);
            });section.appendChild(stats);
        }
        (data.warnings||[]).forEach(function(text){section.appendChild(el('p',text,'cfg-soq-warning'));});
        var table=el('table',undefined,'cfg-soq-table'),colgroup=el('colgroup'),total=data.columns.reduce(function(s,c){return s+c.weight;},0);
        data.columns.forEach(function(column){var col=el('col');col.style.width=(column.weight/total*100)+'%';colgroup.appendChild(col);});table.appendChild(colgroup);
        var head=el('thead'),tr=el('tr');data.columns.forEach(function(c){var th=el('th',c.label);if(c.alignment&&c.alignment!=='auto')th.style.textAlign=c.alignment;tr.appendChild(th);});head.appendChild(tr);table.appendChild(head);
        var body=el('tbody'),lastGroup=null;
        rows.forEach(function(row){
            var group=stock?'':service?row[data.group_by]||'':data.group_by==='Customer'?row.customer:row.delivery_date||'Missing Date';
            if(service&&data.group_by!=='None'&&group!==lastGroup){var summary=(data.groups||[]).find(function(g){return g.key===group;});
                var groupRow=el('tr',undefined,'cfg-service-group'),groupCell=el('td');groupCell.setAttribute('colspan',data.columns.length);
                groupCell.appendChild(el('strong',summary?summary.label:group||'Unassigned'));
                if(summary)groupCell.appendChild(el('small','Assigned '+summary.assigned+' · Waiting '+summary.waiting+' · In Progress '+summary.in_progress+' · Verification '+summary.awaiting_verification+' · Correction '+summary.correction_required+' · Completed '+summary.completed+' · Overdue '+summary.overdue+' · Follow-up '+summary.outstanding_supervision));
                groupRow.appendChild(groupCell);body.appendChild(groupRow);}
            var line=el('tr',undefined,'cfg-soq-row '+(stock?'cfg-stock-row':service?'cfg-service-row':row.due_band.toLowerCase().replace(/\s/g,'-')+(row.order_status==='On Hold'?' on-hold':'')));
            if(stock&&data.profile.highlight_safety&&row.below_safety)line.className+=' cfg-stock-below-safety';
            if(service){line.style.borderLeftColor=(data.profile.colors||{})[row.highlight]||'transparent';line.setAttribute('data-highlight',row.highlight);}
            line.setAttribute('data-line',row.name);
            if(data.group_by!=='None'&&group!==lastGroup){line.className+=' cfg-soq-group-start';lastGroup=group;}
            data.columns.forEach(function(column,index){
                var cell=el('td');cell.title=value(row,column);cell.setAttribute('data-label',column.label);if(column.alignment&&column.alignment!=='auto')cell.style.textAlign=column.alignment;
                if(stock&&column.company&&!options.network){
                    var button=el('button',value(row,column),'btn btn-link cfg-stock-drill');
                    button.type='button';button.setAttribute('data-company',column.company);button.setAttribute('data-item',row.item_code);
                    button.setAttribute('aria-label','Warehouse breakdown: '+row.item_code+' / '+column.company);
                    cell.appendChild(button);
                }else cell.appendChild(el('div',value(row,column),'cfg-soq-value'));
                if(stock&&column.key==='combined_on_hand')cell.className='cfg-stock-combined';
                if(stock&&index===0&&data.profile.highlight_safety&&row.below_safety)cell.appendChild(el('small','Below Safety Stock','cfg-stock-safety-note'));
                if(stock&&column.key==='safety_stock'&&row.safety_stock===0)cell.appendChild(el('small','No positive threshold','cfg-stock-safety-note'));
                if(column.kind==='supply'){
                    var hint=row.supply_mode==='Make to Order'?'Posted: '+row.posted_qty+' '+row.uom+' · Not started: '+row.planned_production_qty+' '+row.uom:
                        row.unallocated_qty===null?'Unallocated supply: '+(row.supply_note||'not verified'):'Shared unallocated (conservative): '+row.unallocated_qty+' '+row.uom+' · '+row.warehouse;
                    if(row.ready_qty===null&&row.allocation_note)hint=row.allocation_note+' · '+hint;
                    if(row.supply_mode==='Unknown')hint='Production access restricted · '+hint;
                    cell.appendChild(el('small',hint,'cfg-soq-supply-hint'));
                }
                if(index===0&&!stock){cell.appendChild(el('small',service?row.status+' · '+row.deadline+(row.has_assignment?'':' · Unassigned'):row.due_band+(row.order_status==='On Hold'?' · ON HOLD':''),'cfg-soq-due'));}
                if(column.kind==='percent'&&row[column.key]!==null&&row[column.key]!==undefined){
                    var progress=el('div',undefined,'cfg-soq-progress'),bar=el('i');bar.style.width=Math.max(0,Math.min(100,Number(row[column.key])||0))+'%';progress.appendChild(bar);cell.appendChild(progress);
                }
                line.appendChild(cell);
            });body.appendChild(line);
        });
        table.appendChild(body);section.appendChild(table);
        if(!rows.length)section.appendChild(el('p',stock?'No matching ERP stock Items in this reader’s permitted scope.':service?'No matching published Tasks in this reader’s permitted scope.':'No matching delivery lines in this reader’s permitted scope.','cfg-soq-empty'));
        section.appendChild(el('small',stock?'Posted ERP On Hand in saved non-Transit Warehouses · Stock UOM quantities · Warehouse totals include untagged stock · Reservations are not deducted · Safety Stock is the Item threshold, once against Combined On Hand · Display rounding does not change quantities; breakdown uses ERP precision':service?'Deadline indicators overlap lifecycle totals. Checklist counts are persisted evidence, not time-based completion. Actual Performing Operator means Started By. TV is read only.':'Shared unallocated repeats by Item / Warehouse; do not add across orders · Order UOM quantities · Dispatch rechecks stock/QC','cfg-soq-note'));
        return {element:section,page:page,pages:pages,pageSize:per};
    }
    root.CFGSalesDeliveryQueue={render:render,pageSize:size};
    root.CFGDashboardList=root.CFGSalesDeliveryQueue;
}(window));
