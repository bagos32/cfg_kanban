const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const driver=require('../public/js/google_driver_route.js'),apply=require('../public/js/google_route_apply.js'),maps=require('../public/js/delivery_maps.js');
global.cfg_google_road_preview=require('../public/js/google_road_preview.js');
function fixture(){const content={schema:1,request:'GPR',trip:'TRIP',company:'A',original:[{stop_key:'S',customer:'<script>bad</script>'}],content:{road:{mode:'Road Optimized',summary:{distance_meters:2000,drive_seconds:600,total_seconds:1200},legs:[{from_label:'DEPOT_START',to_label:'S',distance_meters:1000,drive_seconds:300,polyline:'_p~iF~ps|U_ulLnnqC_mqNvxq`@'},{from_label:'S',to_label:'DEPOT_END',distance_meters:1000,drive_seconds:300,polyline:'_p~iF~ps|U_ulLnnqC_mqNvxq`@'}]}}};return content;}
async function envelope(){const value=fixture(),bytes=new TextEncoder().encode(JSON.stringify(value));const sha256=Buffer.from(await crypto.subtle.digest('SHA-256',bytes)).toString('hex');return {value,bytes,meta:{trip:'TRIP',company:'A',request:'GPR',mode:'Road Optimized',url:'https://bucket.s3.ap-southeast-1.amazonaws.com/key',sha256,uncompressed_size:bytes.length}};}
test('direct S3 read verifies exact hash, Company, request and mode, omitting cookies/cache',async()=>{
 const {value,bytes,meta}=await envelope();let options;
 const result=await driver.download(meta,async(url,opts)=>{options=opts;assert.equal(url,meta.url);return new Response(bytes);});
 assert.deepEqual(result,value);assert.deepEqual(options,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer'});
 for(const change of [{company:'B'},{request:'OTHER'},{mode:'Road Assisted'},{sha256:'bad'},{uncompressed_size:1}])await assert.rejects(()=>driver.download({...meta,...change},async()=>new Response(bytes)));
});
test('invalid origins, oversized streams and malformed geometry cannot become a route map',async()=>{
 const {bytes,meta}=await envelope();
 for(const url of ['http://bucket.s3.ap-southeast-1.amazonaws.com/key','https://evil.test/key','https://bucket.s3.ap-southeast-1.amazonaws.com.evil.test/key'])await assert.rejects(()=>driver.download({...meta,url},()=>{throw new Error('Must not fetch');}));
 await assert.rejects(()=>driver.download(meta,async()=>new Response(new Uint8Array(524289))),/large/);
 await assert.rejects(()=>driver.download({...meta,uncompressed_size:524289},()=>{throw new Error('Must not fetch');}));
});
test('driver table escapes customer/status text and retains exact per-leg metrics',()=>{
 const html=driver.summary(fixture(),{stops:[{stop_key:'S',state:'<img src=x>'}]});
 assert(!html.includes('<script>'));assert(!html.includes('<img'));assert(html.includes('&lt;script&gt;'));assert(html.includes('2.00 km'));assert(html.includes('data-google-leg="1"'));
});
test('Google applied Trip navigation never offers Waze and explains independent navigation',()=>{
 const html=maps.navigationHTML({active:true,detail:{trip:{google_route_applied:true},next_stop_key:'S',stops:[{stop_key:'S',delivery_pin:{latitude:3,longitude:101}}]}});
 assert(html.includes('Google Maps'));assert(!html.includes('https://waze'));assert(html.includes('calculates its own directions'));
});
test('own Apply panel requires reason and explicit assisted staffing, and fences ambiguous decisions',()=>{
 const html=apply.render({context:{trip:'TRIP',artifact:'RPA',mode:'Road Assisted',ready:true,assisted_crew_required:true},reason:'<img>',pending:{},busy:false});
 assert(html.includes('Assisted staffing')||html.includes('assisted staffing'));assert(html.includes('Check / Retry Original Apply'));assert(html.includes('disabled'));assert(!html.includes('<img>'));
});
test('application bundle and native pages load driver Google viewer, leaving ordinary maps available',()=>{
 for(const page of ['kanban_driver_route','kanban_trip_monitor'])assert(fs.readFileSync(`cfg_kanban/cfg_kanban/page/${page}/${page}.js`,'utf8').includes('cfg_google_driver.bundle.js'));
 const source=fs.readFileSync('cfg_kanban/public/js/google_driver_route.js','utf8');assert(!source.includes('localStorage'));assert(!source.includes('navigator.geolocation'));assert(!source.includes('DirectionsService'));assert(!source.includes('request_preview'));
});

test('office and driver bundles share the Maps project fence instead of silently changing keys',async()=>{
 const vm=require('node:vm'),source=fs.readFileSync('cfg_kanban/public/js/google_road_preview.js','utf8');
 const window={google:{maps:{Map:class {}}}},context=vm.createContext({window,module:{exports:{}}});
 vm.runInContext(source,context);await context.module.exports.loadMaps('Company-A-public-key');
 vm.runInContext(source,context);await assert.rejects(()=>context.module.exports.loadMaps('Company-B-public-key'),/Reload/);
});
