const test=require('node:test'), assert=require('node:assert/strict');
const ui=require('../public/js/google_road_preview.js');
function fixture(){
 const road={mode:'Road Optimized',comparison_key:'SAME',traffic_requested:true,traffic_infeasible:false,timing_warning:false,
  calculated_return:'2026-12-01T11:00:00+08:00',
  summary:{distance_meters:30000,drive_seconds:1800,service_seconds:1200,wait_seconds:0,delay_seconds:0,break_seconds:0,total_seconds:3000},
  operating_cost:{currency:'MYR',distance_cost:45,crew_time_cost:20,toll_allowance:8,estimated_total:73},
  legs:[{from_label:'DEPOT_START',to_label:'STOP',distance_meters:10000,drive_seconds:600,wait_seconds:0,delay_seconds:0,break_seconds:0,polyline:'_p~iF~ps|U_ulLnnqC_mqNvxq`@'}]};
 return {road,data:{original:[{stop_key:'STOP',site_name:'Customer'}],planning_timezone:'Asia/Kuala_Lumpur'}};
}
test('road geometry is decoded exactly and malformed geometry never becomes a straight line',()=>{
 assert.deepEqual(ui.decode('_p~iF~ps|U_ulLnnqC_mqNvxq`@'),[{lat:38.5,lng:-120.2},{lat:40.7,lng:-120.95},{lat:43.252,lng:-126.453}]);
 for(const value of ['_', '☃','z'.repeat(180001)])assert.throws(()=>ui.decode(value));
});
test('road report shows route distance, drive, service, cost and toll assumptions',()=>{
 const {road,data}=fixture(),html=ui.render(data,{road});
 for(const text of ['30 km','MYR 73','Driving','Service','Waiting','Manual toll allowance','Inspect leg'])assert.ok(html.includes(text),text);
 assert.match(html,/Toll prices are not fetched/);assert.doesNotMatch(html,/certified truck routing is enabled/);
});
test('unknown rates remain unknown rather than zero cost',()=>{
 const {road,data}=fixture();road.operating_cost=null;
 const html=ui.render(data,{road});assert.match(html,/Operating cost: unknown/);assert.doesNotMatch(html,/MYR 0/);
});
test('traffic timing problems and missing traffic are explicit',()=>{
 const {road,data}=fixture();road.traffic_infeasible=true;road.legs[0].traffic_unavailable=true;
 const html=ui.render(data,{road});assert.match(html,/schedule infeasible/);assert.match(html,/Traffic information was unavailable/);
});
test('savings need matching original model and two different calculation modes',()=>{
 const {road}=fixture();const office=structuredClone(road);office.mode='Road Office Order';office.summary.distance_meters=40000;
 assert.match(ui.comparison(road,office),/10 km/);
 office.comparison_key='CHANGED';assert.equal(ui.comparison(road,office),'');office.comparison_key='SAME';
 office.traffic_infeasible=true;assert.equal(ui.comparison(road,office),'');assert.equal(ui.comparison(road,road),'');
});
test('provider/customer strings are escaped and navigation/map links cannot be injected',()=>{
 const {road,data}=fixture();data.original[0].site_name='<img src=x onerror=alert(1)>';
 const html=ui.render(data,{road});assert.doesNotMatch(html,/<img/);assert.match(html,/&lt;img/);
});
test('map draws returned polyline, fits one selected leg and cleans overlays',()=>{
 const {road,data}=fixture();let mapOptions,created=0,removed=0,traffic=0;const paths=[];
 road.start_pin=road.end_pin={latitude:3.139,longitude:101.6869};road.stops=[{stop_key:'STOP',pin:road.start_pin}];
 class Map {constructor(node,options){mapOptions=options;created++;}fitBounds(){}}
 class Polyline {constructor(options){paths.push(options.path);}addListener(){}setOptions(){}setMap(value){if(value===null)removed++;}}
 class Marker {setMap(value){if(value===null)removed++;}}
 class LatLngBounds {extend(){}isEmpty(){return false;}}
 class TrafficLayer {setMap(value){traffic+=value?1:-1;}}
 const element={remove(){}};
 const view=ui.createMap(element,{Map,Polyline,Marker,LatLngBounds,TrafficLayer,event:{clearInstanceListeners(){}}},road,data);
 assert.deepEqual(paths[0],ui.decode(road.legs[0].polyline));assert.deepEqual(mapOptions.center,{lat:3.139,lng:101.6869});
 view.focus(0);view.toggleTraffic();assert.equal(traffic,1);view.toggleTraffic();assert.equal(traffic,0);view.destroy();assert.equal(created,1);assert.equal(removed,4);
});


test('driver-only/assisted comparison accounts for whole-trip time and additional cost',()=>{
 const {road}=fixture();road.crew_mode='Driver only';road.crew_comparison_key='INPUT';road.solve_kind='Optimized';
 const assisted=structuredClone(road);assisted.mode='Road Assisted';assisted.crew_mode='Assisted';assisted.summary.total_seconds=2400;assisted.operating_cost.estimated_total=80;
 const html=ui.crewComparison(road,assisted);assert.match(html,/10 min/);assert.match(html,/MYR 7/);assert.match(html,/entire route/);
 assisted.solve_kind='Office Order';assert.equal(ui.crewComparison(road,assisted),'');
});
