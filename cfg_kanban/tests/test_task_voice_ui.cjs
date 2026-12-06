const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const voice=require('../public/js/task_voice_recorder.js');
test('recorder negotiates only supported audio containers and preserves the fallback',()=>{
 assert.equal(voice.chooseType({isTypeSupported:type=>type==='audio/mp4'}),'audio/mp4');
 assert.equal(voice.chooseType(undefined),null);assert.equal(voice.chooseType({isTypeSupported:()=>false}),null);
});
test('voice controls are available through the scanner catalogue and shared dialog dispatch',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../api/operator.py'),'utf8'),form=fs.readFileSync(path.join(__dirname,'../public/js/adhoc_task_panel.js'),'utf8');
 for(const command of ['VOICE_RECORD','VOICE_STOP','VOICE_PLAY','VOICE_REMOVE']){assert(source.includes('CFG:CMD:'+command));assert(form.includes('CFG:CMD:'+command));}
});
test('progress voice is captured under the existing report identity and disposed with its dialog',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../cfg_kanban/page/kanban_tasks/kanban_tasks.js'),'utf8');
 assert(source.includes("dialog.__cfg_voice.upload(details.name,'progress',adhoc_report)"));assert(source.includes('adhoc_report_binding'));assert(source.includes('dialog.__cfg_voice.dispose()'));assert(source.includes('image.audio_url'));
});

test('retry validation polls before announcing readiness and does not submit the Task',()=>{
 const source=fs.readFileSync(path.join(__dirname,'../public/js/task_voice_recorder.js'),'utf8');
 const handler=source.slice(source.indexOf("find('.voice-retry').onclick"));
 assert(handler.includes('await wait(options.taskName())'));assert(!handler.includes('Save again to check the result'));
 assert(handler.indexOf('await wait(options.taskName())')<handler.indexOf('Voice ready.'));
 assert(!handler.includes("API+'publish'"));
});


test('native forms mount voice beside their fields while jQuery wrappers still unwrap',()=>{
 const input={nodeType:1},form={nodeType:1,0:input},div={nodeType:1};
 assert.equal(voice.hostElement(form),form);
 assert.equal(voice.hostElement({0:div,length:1}),div);
 assert.equal(voice.hostElement(div),div);
});
