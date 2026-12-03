/* One read-only renderer for Desk and the paired network display. No ERP writes. */
(function(root){
    'use strict';
    function el(tag,text,cls){var n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;}
    function size(data,options){
        var wanted=Number(data.profile.page_rows)||8;
        if(!options.network)return wanted;
        var portrait=root.innerWidth<root.innerHeight,scale=Number(options.scale||100)/100;
        var available=root.innerHeight*.60;
        var font=Math.max(18,Math.min(64,root.innerWidth*.0155))*.92*.85*scale;
        return Math.max(1,Math.min(wanted,Math.floor(available/(portrait?340*scale:Math.max(90,font*5+root.innerHeight*.025)))));
    }
    function value(row,column){
        var v=row[column.key];
        if(column.kind==='quantity')return v===null||v===undefined?'—':String(v)+' '+row.uom;

        if(column.kind==='supply')return row.supply_mode==='Make to Order'?'In production: '+(row.in_making_qty===null?'—':row.in_making_qty+' '+row.uom):'Allocated ready: '+(row.ready_qty===null?'Unknown':row.ready_qty+' '+row.uom);
        if(column.kind==='percent')return v===null||v===undefined?row.production_state||'—':Number(v).toFixed(1)+'%';
        if(column.key==='delivery_date')return (v||'Missing date')+(row.date_source==='Order fallback'?' (order)':'');
        return v||'—';
    }
    function render(data,options){
        options=options||{};
        var per=size(data,options),pages=Math.max(1,Math.ceil(data.rows.length/per));
        var page=Math.max(0,Number(options.page)||0)%pages,rows=data.rows.slice(page*per,(page+1)*per);
        var section=el('section',undefined,'cfg-soq'+(options.network?' cfg-soq-network':''));
        var header=el('div',undefined,'cfg-soq-heading');header.appendChild(el('h2',data.profile.title));
        header.appendChild(el('small','Sales Order item commitments · '+data.today+' · Page '+(page+1)+'/'+pages));section.appendChild(header);
        if(data.profile.show_statistics){
            var stats=el('div',undefined,'cfg-soq-stats');
            ['Overdue','Due Today','Due Tomorrow','Upcoming','Missing Date','On Hold','Delivered'].forEach(function(k){
                if(k==='Delivered'&&!data.statistics[k])return;
                stats.appendChild(el('span',k+' lines: '+Number(data.statistics[k]||0),'cfg-soq-count '+k.toLowerCase().replace(/\s/g,'-')));
            });section.appendChild(stats);
        }
        (data.warnings||[]).forEach(function(text){section.appendChild(el('p',text,'cfg-soq-warning'));});
        var table=el('table',undefined,'cfg-soq-table'),colgroup=el('colgroup'),total=data.columns.reduce(function(s,c){return s+c.weight;},0);
        data.columns.forEach(function(column){var col=el('col');col.style.width=(column.weight/total*100)+'%';colgroup.appendChild(col);});table.appendChild(colgroup);
        var head=el('thead'),tr=el('tr');data.columns.forEach(function(c){tr.appendChild(el('th',c.label));});head.appendChild(tr);table.appendChild(head);
        var body=el('tbody'),lastGroup=null;
        rows.forEach(function(row){
            var group=data.group_by==='Customer'?row.customer:row.delivery_date||'Missing Date';
            var line=el('tr',undefined,'cfg-soq-row '+row.due_band.toLowerCase().replace(/\s/g,'-')+(row.order_status==='On Hold'?' on-hold':''));
            line.setAttribute('data-line',row.name);
            if(data.group_by!=='None'&&group!==lastGroup){line.className+=' cfg-soq-group-start';lastGroup=group;}
            data.columns.forEach(function(column,index){
                var cell=el('td');cell.title=value(row,column);cell.setAttribute('data-label',column.label);
                cell.appendChild(el('div',value(row,column),'cfg-soq-value'));
                if(column.kind==='supply'){
                    var hint=row.supply_mode==='Make to Order'?'Posted: '+row.posted_qty+' '+row.uom+' · Not started: '+row.planned_production_qty+' '+row.uom:
                        row.unallocated_qty===null?'Unallocated supply: '+(row.supply_note||'not verified'):'Shared unallocated (conservative): '+row.unallocated_qty+' '+row.uom+' · '+row.warehouse;
                    if(row.ready_qty===null&&row.allocation_note)hint=row.allocation_note+' · '+hint;
                    if(row.supply_mode==='Unknown')hint='Production access restricted · '+hint;
                    cell.appendChild(el('small',hint,'cfg-soq-supply-hint'));
                }
                if(index===0){cell.appendChild(el('small',row.due_band+(row.order_status==='On Hold'?' · ON HOLD':''),'cfg-soq-due'));}
                if(column.kind==='percent'&&row[column.key]!==null&&row[column.key]!==undefined){
                    var progress=el('div',undefined,'cfg-soq-progress'),bar=el('i');bar.style.width=Math.max(0,Math.min(100,Number(row[column.key])||0))+'%';progress.appendChild(bar);cell.appendChild(progress);
                }
                line.appendChild(cell);
            });body.appendChild(line);
        });
        table.appendChild(body);section.appendChild(table);
        if(!rows.length)section.appendChild(el('p','No matching delivery lines in this reader’s permitted scope.','cfg-soq-empty'));
        section.appendChild(el('small','Shared unallocated repeats by Item / Warehouse; do not add across orders · Order UOM quantities · Dispatch rechecks stock/QC','cfg-soq-note'));
        return {element:section,page:page,pages:pages,pageSize:per};
    }
    root.CFGSalesDeliveryQueue={render:render,pageSize:size};
}(window));
