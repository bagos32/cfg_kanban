/* Calculated Google geometry only. No straight-line substitutes or Directions re-solve. */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.cfg_google_road_preview = api;
})(typeof window !== 'undefined' ? window : globalThis, function(root) {
  const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const tr = v => root.__ ? root.__(v) : v;
  const quantity = v => Number.isFinite(Number(v)) ? Number(v).toLocaleString('en-GB',{maximumFractionDigits:2}) : '—';
  const duration = v => `${quantity(Number(v)/60)} ${tr('min')}`;
  const clock = (v,tz) => { try { return new Intl.DateTimeFormat('en-GB',{timeZone:tz,dateStyle:'medium',timeStyle:'short',hourCycle:'h23'}).format(new Date(v)); } catch (_) { return '—'; } };
  function decode(text) {
    if (typeof text !== 'string' || text.length > 180000) throw new Error('Invalid road geometry');
    const path=[];let index=0,lat=0,lng=0;
    while(index<text.length) {
      const pair=[];
      for(let axis=0;axis<2;axis++) {
        let value=0,shift=0,part;
        do {
          if(index>=text.length || shift>30) throw new Error('Invalid road geometry');
          part=text.charCodeAt(index++)-63;
          if(part<0 || part>63) throw new Error('Invalid road geometry');
          value += (part&31)*2**shift;shift+=5;
        } while(part>=32);
        pair.push(value%2 ? -(Math.floor(value/2)+1) : Math.floor(value/2));
      }
      lat+=pair[0];lng+=pair[1];
      if(Math.abs(lat)>9000000 || Math.abs(lng)>18000000 || path.length>=24000) throw new Error('Invalid road geometry');
      path.push({lat:lat/100000,lng:lng/100000});
    }
    return path;
  }
  const safe = a => a && !a.traffic_infeasible && !a.timing_warning && !a.legs.some(row=>row.traffic_unavailable);
  function crewComparison(a,b) {
    if(!safe(a)||!safe(b)||!a.crew_comparison_key||a.crew_comparison_key!==b.crew_comparison_key||a.crew_mode===b.crew_mode||a.solve_kind!==b.solve_kind)return '';
    const assisted=a.crew_mode==='Assisted'?a:b, standard=a.crew_mode==='Driver only'?a:b;
    if(assisted.crew_mode!=='Assisted'||standard.crew_mode!=='Driver only')return '';
    const cost=assisted.operating_cost&&standard.operating_cost&&assisted.operating_cost.currency===standard.operating_cost.currency;
    return `<div class="alert alert-info"><strong>${tr('Driver-only versus assisted route')}</strong><br>${tr('Trip time saved with assistance')}: ${duration(standard.summary.total_seconds-assisted.summary.total_seconds)} · ${tr('Additional assisted route cost')}: ${cost?esc(assisted.operating_cost.currency)+' '+quantity(assisted.operating_cost.estimated_total-standard.operating_cost.estimated_total):tr('Unknown')}<br>${tr('Assistant crew cost covers the entire route. Only stops with an assisted service time receive a time change. Staffing is an office decision.')}</div>`;
  }
  function comparison(a,b) {
    if(!a || !b || a.comparison_key!==b.comparison_key || a.mode===b.mode || !safe(a) || !safe(b)) return '';
    const office=a.mode==='Road Office Order'?a:b, optimal=a.mode==='Road Optimized'?a:b;
    return `<p>${tr('Office order minus optimized proposal')}: ${quantity((office.summary.distance_meters-optimal.summary.distance_meters)/1000)} km · ${duration(office.summary.total_seconds-optimal.summary.total_seconds)}${office.operating_cost && optimal.operating_cost ? ` · ${esc(office.operating_cost.currency)} ${quantity(office.operating_cost.estimated_total-optimal.operating_cost.estimated_total)}`:''}. ${tr('Separate requests are estimates at their calculation times; live conditions can change.')}</p>`;
  }
  function render(data, preview, other) {
    const road=preview?.road;
    if(!road) return '';
    const labels=new Map(data.original.map(row=>[row.stop_key,row.site_name||row.customer]));
    labels.set('DEPOT_START',tr('Depot departure'));labels.set('DEPOT_END',tr('Depot return'));
    const summary=road.summary,cost=road.operating_cost;
    return `<section class="cfg-google-provider-result"><h4>${tr('Calculated Google Road Route')} · ${esc(road.mode)}</h4>
      <p>${tr('Driving')}: ${duration(summary.drive_seconds)} · ${tr('Service')}: ${duration(summary.service_seconds)} · ${tr('Waiting')}: ${duration(summary.wait_seconds)} · ${tr('Delays')}: ${duration(summary.delay_seconds)} · ${tr('Breaks')}: ${duration(summary.break_seconds)}<br>
      ${tr('Road distance')}: <strong>${quantity(summary.distance_meters/1000)} km</strong> · ${tr('Full trip')}: ${duration(summary.total_seconds)} · ${tr('Estimated depot return')}: ${esc(clock(road.calculated_return,data.planning_timezone))}</p>
      <p>${road.traffic_requested?tr('Traffic estimates requested for the planned departure.'):tr('Traffic estimates disabled.')}
      ${tr('This is not continuous live tracking or certified truck routing.')}</p>
      ${road.traffic_infeasible||road.timing_warning?`<div class="alert alert-danger" role="alert">${tr('Traffic or leg timings make this schedule infeasible. Revise the plan and recalculate; do not dispatch from this estimate.')}</div>`:''}
      ${cost?`<p>${tr('Estimated operating cost')}: <strong>${esc(cost.currency)} ${quantity(cost.estimated_total)}</strong> · ${tr('Distance cost')}: ${quantity(cost.distance_cost)} · ${tr('Crew / time cost')}: ${quantity(cost.crew_time_cost)} · ${tr('Manual toll allowance')}: ${quantity(cost.toll_allowance)}<br>${tr('Toll prices are not fetched. The manual allowance does not select a cheaper toll-road alternative.')}</p>`:`<p>${tr('Operating cost: unknown — configure confirmed rates in Company Planner Settings. Distance is the optimization objective.')}</p>`}
      ${road.legs.some(leg=>leg.traffic_unavailable)?`<div class="alert alert-warning">${tr('Traffic information was unavailable for one or more legs. Do not treat those estimates as live-traffic predictions.')}</div>`:''}
      ${comparison(road,other?.road)}${crewComparison(road,other?.road)}
      <p>${tr('Compared crew')}: ${esc(road.crew_mode||'Driver only')}${road.operating_cost&&road.options?` · ${tr('Whole-route crew hourly rate')}: ${esc(road.operating_cost.currency)} ${quantity(road.options.cost_per_hour)}`:''}</p>
      <p><button type="button" class="btn btn-default btn-sm" data-google-preview="road-map">${tr('Open Calculated Road Map')}</button>
      <button type="button" class="btn btn-default btn-sm" data-google-preview="road-fit">${tr('Fit Whole Route')}</button>
      <button type="button" class="btn btn-default btn-sm" data-google-preview="road-traffic">${tr('Toggle Current Traffic Layer')}</button></p>
      <div data-road-map-host><div class="cfg-road-map-placeholder text-muted">${tr('Open the map to load Google Maps. No route is recalculated when displaying its polyline.')}</div></div>
      <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${tr('Customer')}</th><th>${tr('Standard min')}</th><th>${tr('Assisted min')}</th><th>${tr('Used min')}</th><th>${tr('Service starts')}</th><th>${tr('Service ends')}</th></tr></thead><tbody>${(preview.proposed||[]).map(visit=>{const stop=road.stops.find(row=>row.stop_key===visit.stop_key);if(!stop)return '';return `<tr><td>${esc(labels.get(visit.stop_key))}</td><td>${quantity(stop.standard_minutes)}</td><td>${Number(stop.assisted_minutes)>0?quantity(stop.assisted_minutes):tr('Same as standard')}</td><td>${quantity(stop.service_seconds/60)}</td><td>${esc(clock(visit.start_time,data.planning_timezone))}</td><td>${esc(clock(new Date(new Date(visit.start_time).getTime()+stop.service_seconds*1000),data.planning_timezone))}</td></tr>`;}).join('')}</tbody></table></div>
      <p>${tr('Current traffic overlay shows present conditions, which may differ from the planned departure. Road avoidance settings are preferences, not guarantees.')}</p>
      <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${tr('Journey leg')}</th><th>km</th><th>${tr('Drive')}</th><th>${tr('Wait / delay / break')}</th><th>${tr('Map')}</th></tr></thead><tbody>
      ${road.legs.map((leg,i)=>`<tr><td>${i+1}. ${esc(labels.get(leg.from_label))} → ${esc(labels.get(leg.to_label))}</td><td>${quantity(leg.distance_meters/1000)}</td><td>${duration(leg.drive_seconds)}</td><td>${duration(leg.wait_seconds+leg.delay_seconds+leg.break_seconds)}</td><td><button type="button" class="btn btn-default btn-xs" data-road-leg="${i}">${tr('Inspect leg')}</button></td></tr>`).join('')}
      </tbody></table></div><p class="text-muted">${tr('Change verified pins, receiving windows, service times or the office sequence on the Draft Trip; then explicitly recalculate. This preview does not save a route or change LIFO.')}</p></section>`;
  }
  // Office and driver bundles share one SDK/project fence on the same Desk page.
  const sdk = root.__cfgGoogleRoadSDK ||= {promise:null,key:null};
  function loadMaps(key) {
    if(sdk.key && sdk.key!==key) return Promise.reject(new Error('Reload this page before changing Google Maps projects'));
    if(root.google?.maps?.Map) { sdk.key=key; return Promise.resolve(root.google.maps); }
    if(sdk.promise) return sdk.promise;
    sdk.key=key;
    sdk.promise=new Promise((resolve,reject)=>{
      const script=root.document.createElement('script');
      let finished=false;
      const timer=root.setTimeout(()=>done(new Error('Google Maps did not load')),20000);
      function done(error) { if(finished)return;finished=true;root.clearTimeout(timer);delete root.cfgRoadMapsLoaded;if(error){sdk.promise=null;script.remove();reject(error);}else resolve(root.google.maps); }
      root.cfgRoadMapsLoaded=()=>done();
      script.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({key,v:'quarterly',loading:'async',callback:'cfgRoadMapsLoaded'});
      script.async=true;script.onerror=()=>done(new Error('Google Maps could not load'));
      root.document.head.appendChild(script);
    });
    return sdk.promise;
  }
  function createMap(element, maps, road, data) {
    const map=new maps.Map(element,{center:{lat:3.139,lng:101.6869},zoom:11,mapTypeControl:true,streetViewControl:true,fullscreenControl:true});
    const lines=[],markers=[],stopMarkers=new Map();let disposed=false,traffic=null,vehicle=null;
    const labels=new Map(data.original.map(row=>[row.stop_key,row.site_name||row.customer]));
    road.legs.forEach((leg,index)=>{
      const path=decode(leg.polyline);if(!path.length)return;
      const line=new maps.Polyline({map,path,strokeColor:'#1967d2',strokeOpacity:.9,strokeWeight:5,geodesic:false});
      line.addListener('click',()=>focus(index));lines.push({line,index,path});
    });
    const pins=new Map(road.stops.map(row=>[row.stop_key,row.pin]));
    previewStops(road).forEach((key,index)=>{
      const pin=pins.get(key);if(!pin)return;
      const marker=new maps.Marker({map,position:{lat:pin.latitude,lng:pin.longitude},label:String(index+1),title:labels.get(key)||key});markers.push(marker);stopMarkers.set(key,marker);
    });
    for(const [pin,label] of [[road.start_pin,'D'],[road.end_pin,'R']])markers.push(new maps.Marker({map,position:{lat:pin.latitude,lng:pin.longitude},label,title:label==='D'?tr('Depot departure'):tr('Depot return')}));
    function fit(paths) { const bounds=new maps.LatLngBounds();for(const p of paths)for(const point of p)bounds.extend(point);if(!bounds.isEmpty())map.fitBounds(bounds,48); }
    function focus(index=null) { if(disposed)return;for(const row of lines)row.line.setOptions({strokeColor:index===null||row.index===index?'#1967d2':'#bdbdbd',strokeWeight:row.index===index?7:5});fit(lines.filter(row=>index===null||row.index===index).map(row=>row.path)); }
    function toggleTraffic(){if(disposed)return;if(traffic){traffic.setMap(null);traffic=null;}else {traffic=new maps.TrafficLayer();traffic.setMap(map);} }
    function focusStop(key){const index=road.legs.findIndex(leg=>leg.to_label===key);if(index>=0)focus(index);}
    function progress(detail){
      if(disposed)return;
      for(const stop of detail.stops||[]){
        const kind=root.cfg_delivery_maps?.stopKind(stop,detail)||'pending';
        const colors={completed:'#188038',danger:'#c5221f',attention:'#b06000',current:'#1967d2',next:'#1967d2',cancelled:'#777',pending:'#666'};
        stopMarkers.get(stop.stop_key)?.setIcon?.({path:maps.SymbolPath?.CIRCLE||0,scale:14,fillColor:colors[kind],fillOpacity:1,strokeColor:'#fff',strokeWeight:2});
      }
      const gps=detail.vehicle_locations?.[0]?.gps, position=root.cfg_delivery_maps?.gpsDisplay(gps);
      if(position?.position){
        const options={map,position:{lat:position.position.latitude,lng:position.position.longitude},label:'L',title:root.cfg_delivery_maps.gpsText(gps)};
        if(!vehicle)vehicle=new maps.Marker(options);else {vehicle.setPosition?.(options.position);vehicle.setTitle?.(options.title);}
        vehicle.setIcon?.({path:maps.SymbolPath?.CIRCLE||0,scale:12,fillColor:position.live?'#6f42c1':'#777',fillOpacity:1,strokeColor:'#fff',strokeWeight:2});
      }else {vehicle?.setMap(null);vehicle=null;}
    }
    function destroy(){disposed=true;vehicle?.setMap(null);traffic?.setMap(null);for(const row of lines){maps.event?.clearInstanceListeners(row.line);row.line.setMap(null);}for(const marker of markers)marker.setMap(null);maps.event?.clearInstanceListeners(map);element.remove();}
    focus();return {element,focus,focusStop,progress,toggleTraffic,destroy};
  }
  function previewStops(road){return road.legs.map(row=>row.to_label).filter(key=>key!=='DEPOT_END');}
  return {render,decode,comparison,crewComparison,loadMaps,createMap};
});
