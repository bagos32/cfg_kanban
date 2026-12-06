const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const app=require('../public/js/mobile_app.js'),root=path.join(__dirname,'..');
test('passkey buffers round-trip without persistent identity storage',()=>{const bytes=Uint8Array.from([0,255,14,32]);assert.deepEqual([...app.decode(app.encode(bytes))],[...bytes]);const p=app.publicOptions({challenge:app.encode(bytes),user:{id:app.encode(bytes)},allowCredentials:[{id:app.encode(bytes)}]});assert.deepEqual([...p.challenge],[...bytes]);});
test('mobile conditions match service form booleans, exact text and numeric cases',()=>{for(const [condition,values,expected]of [['',{x:0},true],['damage',{damage:0},false],['eval:doc.damage == Yes',{damage:1},true],["answer == '1.0'",{answer:'1'},false],['answer == 1.0',{answer:'1'},true],['answer != Fail',{answer:'Pass'},true],['eval:window.alert(1)',{},false]])assert.equal(app.visible(condition,values),expected,condition);});
test('mobile uses existing media, ERP field normalization and approved map components',()=>{const source=fs.readFileSync(path.join(root,'public/js/mobile_app.js'),'utf8'),bundle=fs.readFileSync(path.join(root,'public/cfg_mobile.bundle.js'),'utf8');for(const name of ['cfg_task_voice.mount','cfg_delivery_proof_tools.stampPhoto','cfg_dispatch_recovery.erpFields','cfg_dispatch_recovery.erpValues','cfg_google_driver_route.createRouteMap'])assert(source.includes(name),name);assert(bundle.includes('jsQR-1.4.0'));assert(!source.includes('localStorage.setItem'));assert(!source.includes('login_operator'));assert(source.includes('Check original request'));});
test('service worker is network only and never caches private work or retries POST',()=>{const worker=fs.readFileSync(path.join(root,'public/js/mobile_network_worker.js'),'utf8');assert(worker.includes("cache:'no-store'"));for(const forbidden of ['caches.','indexedDB','sync','setTimeout','localStorage'])assert(!worker.includes(forbidden),forbidden);});
test('install manifest targets one application and provides Android and Apple icons',()=>{const m=JSON.parse(fs.readFileSync(path.join(root,'public/mobile.webmanifest'),'utf8'));assert.equal(m.start_url,'/kanban-mobile');assert.equal(m.scope,'/kanban-mobile');assert.equal(m.display,'standalone');assert(m.icons.some(i=>i.sizes==='192x192'));assert(m.icons.some(i=>i.sizes==='512x512'));assert(fs.readFileSync(path.join(root,'www/kanban-mobile.html'),'utf8').includes('apple-touch-icon'));});
const {buildStyle,toolchain}=require('./frappe_asset_build.cjs');
let buildUnavailable=false;try{toolchain();}catch(error){buildUnavailable=error.message;}
test('personal-mobile Sass uses the native normal/RTL asset pipeline without temporary import failures',{skip:buildUnavailable||false},async()=>{
 const os=require('node:os'),folder=fs.mkdtempSync(path.join(os.tmpdir(),'cfg-mobile-native-build-'));
 for(const rtl of [false,true]){
  const result=await buildStyle({entryPoint:path.join(root,'public/cfg_mobile.bundle.scss'),outdir:path.join(folder,rtl?'rtl':'normal'),rtl});
  assert.equal(result.assets[0].key,(rtl?'rtl_':'')+'cfg_mobile.bundle.css');
  const css=fs.readFileSync(result.assets[0].file,'utf8');assert(!/@import\b/.test(css));assert(css.includes('#mobile-person'));assert(css.includes('.evidence'));
 }
});


test('mobile progress and supervisor voices use the recorder field contract and native confirmation',()=>{
 const source=fs.readFileSync(path.join(root,'public/js/mobile_app.js'),'utf8');
 assert(source.includes("field:'report'"));assert(!source.includes("voiceField:'report'"));
 assert(source.includes("confirm_upload:'task_voice_confirm'"));
 assert(source.includes('for(const voice of voiceWidgets())voice.setLocked(value)'));
 assert(source.includes('editor.voices[name]'));assert(source.includes('field:name'));
});
test('mobile supervisor drafts reuse the fixed Ad Hoc endpoints and protect written publication briefings',()=>{
 const source=fs.readFileSync(path.join(root,'public/js/mobile_app.js'),'utf8');
 for(const label of ['New Ad Hoc Task','Save Private Draft','Publish Assigned','Continue private draft'])assert(source.includes(label));
 for(const name of ['adhoc_context','adhoc_draft','adhoc_save','adhoc_publish','adhoc_photo_upload'])assert(source.includes("'"+name+"'"));
 assert(source.includes("expected_modified:editor.adhoc.saved.modified"));
 for(const field of ['brief','safety','prerequisites','handover'])assert(source.includes("['"+field+"',"));
 assert(source.includes("scope:{token:'cookie-session',valid:()=>Boolean(form===editor&&epoch===version&&identity)}"));
});
test('mobile hidden fields and voice previews keep their native hidden behavior',()=>{
 assert(/\[hidden\]\s*\{\s*display\s*:\s*none\s*!important/.test(fs.readFileSync(path.join(root,'public/css/mobile_app.css'),'utf8')));
});
