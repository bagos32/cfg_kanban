// Optional local Chrome fixture. No ERPNext, Google, tileserver or credentials.
// CFG_LEAFLET_JS / CFG_LEAFLET_CSS point to installed Leaflet 1.x assets.
// Uses an existing Playwright installation; does not install or upgrade anything.
import {createRequire} from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const require=createRequire(import.meta.url),{chromium}=require(process.env.CFG_PLAYWRIGHT_PACKAGE||'playwright');
const repo=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const vendor=await fs.readFile(process.env.CFG_LEAFLET_JS||path.resolve(repo,'../frappe/frappe/public/js/lib/leaflet/leaflet.js'),'utf8');
const css=await fs.readFile(process.env.CFG_LEAFLET_CSS||path.resolve(repo,'../frappe/frappe/public/js/lib/leaflet/leaflet.css'),'utf8');
const script=await fs.readFile(path.join(repo,'cfg_kanban/public/js/delivery_maps.js'),'utf8');
const browser=await chromium.launch({executablePath:process.env.CFG_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--disable-background-networking']});
async function run(source){
 const page=await browser.newPage({viewport:{width:1100,height:900}}),errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>route.abort());
 await page.setContent('<style>.cfg-driver-map-canvas{height:350px;width:800px}</style><div id="slot"></div>');
 await page.addStyleTag({content:css});await page.addScriptTag({content:vendor});await page.addScriptTag({content:source});
 const data=await page.evaluate(async()=>{
  let identity='EMP:TRIP',last;const original=L.map;L.map=(...args)=>{last=original(...args);return last;};
  const api=cfg_delivery_maps.createRouteMap({frappe:{utils:{map_defaults:{tiles:'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=',options:{}}}},identity:()=>identity,load:async()=>L});
  const slot=document.querySelector('#slot'),detail={trip:{name:'TRIP'},stops:[{stop_key:'S1',sequence:1,purpose:'Delivery',state:'Loaded',site_name:'Test customer',address:'Test address',delivery_pin:{latitude:3.139,longitude:101.6869},items:[]}]};
  const state={active:true,stale:false,busy:false,detail};let cycles=0;
  for(let n=0;n<8;n++){
   api.update(state,slot);await new Promise(resolve=>setTimeout(resolve,330));
   // Reuse on refresh: no viewport or identity reset.
   const current=last;current.setView([4,102],14,{animate:false});const center=current.getCenter(),zoom=current.getZoom();api.detach();api.update(state,slot);await new Promise(resolve=>setTimeout(resolve,0));if(last!==current||current.getZoom()!==zoom||current.project(current.getCenter(),zoom).distanceTo(current.project(center,zoom))>1.5)throw new Error('Refresh changed the map instance or viewport: '+JSON.stringify({before:{center,zoom},after:{center:current.getCenter(),zoom:current.getZoom()}}));
   current._animateZoom(current.getCenter(),current.getZoom()+1,true);
   current.getContainer().dispatchEvent(new WheelEvent('wheel',{deltaY:-120,bubbles:true,clientX:100,clientY:100}));
   if(!current.scrollWheelZoom._timer)throw new Error('Real Leaflet wheel debounce was not exercised');
   if(n%2===0)identity=null;api.clear();identity='EMP:TRIP';
   await new Promise(resolve=>setTimeout(resolve,330));cycles++;
  }
  return{leaflet:L.version,cycles,remaining_nodes:slot.children.length};
 });
 await page.close();return{...data,errors};
}
try{
 let baseline;if(process.env.CFG_BASELINE_MAP_SOURCE)baseline=await run(await fs.readFile(process.env.CFG_BASELINE_MAP_SOURCE,'utf8'));
 const result=await run(script);if(result.errors.length||result.remaining_nodes)throw new Error(JSON.stringify(result));
 console.log(JSON.stringify({browser:'Chrome',...(baseline?{baseline}:{}),result},null,2));
}finally{await browser.close();}
