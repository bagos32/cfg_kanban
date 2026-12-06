/* Optional Task voice capture. Binary media stays outside ERP SQL. */
(function(root){
 'use strict';
 const API='cfg_kanban.services.task_voice.';
 const TYPES=['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus','audio/webm','audio/ogg'];
 let activeCapture=null;
 const extensions={'audio/webm':'.webm','audio/mp4':'.m4a','audio/ogg':'.ogg','audio/wav':'.wav'};
 function chooseType(Recorder){return TYPES.find(type=>Recorder?.isTypeSupported?.(type))||null;}
 function hostElement(host){return host?.nodeType?host:host?.[0]||host;}
 function mount(host,options){
  const element=hostElement(host);const section=document.createElement('div');section.className='cfg-task-voice';section.style.cssText='margin-top:8px;padding:8px;border:1px solid var(--border-color,#ccc);border-radius:6px';
  section.innerHTML='<small class="voice-label"></small><div><button type="button" class="btn btn-default voice-record">Record voice</button> <button type="button" class="btn btn-warning voice-stop" hidden>Stop</button> <button type="button" class="btn btn-default voice-remove" hidden>Remove / replace</button> <button type="button" class="btn btn-default voice-retry" hidden>Retry validation</button></div><audio controls preload="none" hidden></audio><small class="voice-status" role="status" aria-live="polite"></small>';
  element.append(section);const find=name=>section.querySelector(name),status=find('.voice-status'),audio=find('audio');
  find('.voice-label').textContent='Optional voice · '+options.seconds+' seconds maximum · one clip';
  let recorder=null,stream=null,clock=null,stopTimer=null,blob=null,url=null,chunks=[],bytes=0,disposed=false,requesting=false,recording=false,uploading=false,locked=false,mediaId=options.existing?.media_id||null,uploaded=Boolean(mediaId),nonce=null,start=0;
  const captureId={};let captureEpoch=0;
  let validationState=options.existing?.voice_validation?.state||'Pending Upload';
  audio.crossOrigin='anonymous';
  const background=()=>{if(document.hidden&&recording)stop();};document.addEventListener('visibilitychange',background);
  const valid=()=>!disposed&&options.scope.valid();
  const tell=message=>{if(valid()&&status.textContent!==message)status.textContent=message;};
  function render(){if(!valid())return;find('.voice-record').disabled=locked||requesting||recording||uploading||Boolean(blob||mediaId);find('.voice-stop').hidden=!(recording||requesting);find('.voice-remove').hidden=!(blob||mediaId);find('.voice-remove').disabled=locked||uploading;find('.voice-retry').hidden=!mediaId||!uploaded||['Passed','Rejected','Pending Upload'].includes(validationState)||recording||uploading;audio.hidden=!audio.src;options.onState?.({recording:recording||requesting,uploading});}
  function release(){if(activeCapture===captureId)activeCapture=null;stream?.getTracks().forEach(track=>track.stop());stream=null;clearInterval(clock);clearTimeout(stopTimer);clock=stopTimer=null;}
  function revoke(){if(url){URL.revokeObjectURL(url);url=null;}audio.pause();audio.removeAttribute('src');audio.load();}
  async function call(name,args){if(!valid())throw new Error('Operator changed or form closed');const reply=await root.frappe.call({method:API+name,args:{...args,operator_session_token:options.scope.token}});if(!valid())throw new Error('Operator changed or form closed');return reply.message;}
  async function record(){
   if(!valid()||locked||requesting||recording||uploading||blob||mediaId)return;
   const type=chooseType(root.MediaRecorder);
   if(!type||!root.navigator?.mediaDevices?.getUserMedia){tell('Voice recording is unavailable here. Text and photos remain available.');return;}
   if(activeCapture&&activeCapture!==captureId){tell('Stop the other voice recording first.');return;}activeCapture=captureId;const epoch=++captureEpoch;
   requesting=true;render();tell('Allow microphone access to record.');
   try{
    const selected=await root.navigator.mediaDevices.getUserMedia({audio:true,video:false});
    if(!valid()||epoch!==captureEpoch){selected.getTracks().forEach(track=>track.stop());return;}stream=selected;
    chunks=[];bytes=0;recorder=new root.MediaRecorder(stream,{mimeType:type,audioBitsPerSecond:64000});
    recorder.ondataavailable=event=>{if(!valid()||!event.data?.size)return;bytes+=event.data.size;if(bytes>options.maximumBytes){tell('Clip is too large. Record a shorter clip.');chunks=[];stop();return;}chunks.push(event.data);};
    recorder.onerror=()=>{tell('Recording failed. Text and photos remain available.');chunks=[];stop();};
    recorder.onstop=()=>{recording=false;release();if(!valid())return;if(chunks.length&&bytes<=options.maximumBytes){const mime=type.split(';')[0];blob=new Blob(chunks,{type:mime});nonce=root.frappe.utils.get_random(32);url=URL.createObjectURL(blob);audio.src=url;tell('Preview your recording. Remove / replace it if needed.');}else tell('No valid recording was captured. Text and photos remain available.');chunks=[];render();};
    recorder.start(250);recording=true;start=performance.now();
    const tick=()=>{if(!valid()){dispose();return;}const remaining=Math.max(0,options.seconds-(performance.now()-start)/1000);tell('Recording · '+Math.ceil(remaining)+' seconds remaining');if(remaining<=0.25)stop();};
    clock=setInterval(tick,100);stopTimer=setTimeout(stop,Math.max(1,(options.seconds*1000)-250));tick();
   }catch(error){release();const reason=error?.name==='NotAllowedError'?'Microphone permission is blocked. Allow microphone access for this app in the browser/device settings and try again.':error?.name==='NotFoundError'?'No microphone was found on this device.':error?.name==='NotReadableError'?'The microphone is busy or unavailable. Close another recording app and try again.':'Microphone could not start.';tell(reason+' Text and photo reporting still work.');}
   finally{requesting=false;render();}
  }
  function stop(){captureEpoch++;if(recorder&&recorder.state!=='inactive')recorder.stop();else{requesting=recording=false;release();render();}}
  async function remove(){if(!valid()||locked||uploading)return;try{if(mediaId)await options.remove(mediaId);mediaId=null;uploaded=false;validationState='Pending Upload';blob=null;nonce=null;revoke();tell('Voice removed. You can record a replacement.');render();}catch(error){tell(error.message||'Could not remove this clip');}}
  async function wait(taskName){
   for(let count=0;count<25;count++){
    const reply=await call('status',{task_name:taskName,media_id:mediaId});
    validationState=reply.validation_state;render();tell((reply.message||('Voice validation: '+reply.validation_state))+(reply.duration_seconds?' · '+Number(reply.duration_seconds).toFixed(1)+' seconds':''));
    if(reply.status==='available')return mediaId;
    if(['quarantined','failed','archived'].includes(reply.status))throw new Error(reply.message||'Clip rejected; remove or replace it');
    if(reply.validation_state==='Retryable')throw new Error(reply.message);
    await new Promise(resolve=>setTimeout(resolve,1000));if(!valid())throw new Error('Form closed');
   }
   throw new Error('Voice is still validating. Keep this form and retry Save, or remove the clip to continue without voice.');
  }
  async function upload(taskName,stage,reportToken){
   if(requesting||recording)throw new Error('Stop or remove the recording before saving');
   if(!blob&&!mediaId)return null;
   if(mediaId&&!blob&&validationState==='Pending Upload')throw new Error('This clip was not fully uploaded. Remove it and record again.');
   uploading=true;render();
   try{
    if(!uploaded){
     const request=await call('create_upload_url',{task_name:taskName,stage,voice_field:options.field,report_token:reportToken,
      original_filename:'voice-'+options.field+extensions[blob.type],content_type:blob.type,size_bytes:blob.size,idempotency_key:nonce});
     mediaId=request.media_id||request.media?.media_id;
     if(!request.already_uploaded&&!request.already_available){const body=new FormData();Object.entries(request.fields||{}).forEach(([name,value])=>body.append(name,value));body.append('file',blob,'voice'+extensions[blob.type]);
      const response=await fetch(request.url,{method:request.method,body,credentials:'omit',referrerPolicy:'no-referrer'});if(!response.ok)throw new Error('Voice upload failed; retry the original recording');if(!valid())throw new Error('Form closed');
      await call('confirm_upload',{task_name:taskName,media_id:mediaId,confirmation_token:request.confirmation_token});}
     uploaded=true;validationState=request.validation_state||'Queued';
    }
    return await wait(taskName);
   }finally{uploading=false;render();}
  }
  function dispose(){if(disposed)return;disposed=true;captureEpoch++;document.removeEventListener('visibilitychange',background);recording=requesting=uploading=false;chunks=[];blob=null;release();if(recorder&&recorder.state!=='inactive')recorder.stop();revoke();options.onState?.({recording:false,uploading:false});}
  find('.voice-record').onclick=record;find('.voice-stop').onclick=stop;find('.voice-remove').onclick=remove;
  find('.voice-retry').onclick=async()=>{
   if(!mediaId||uploading||!valid())return;uploading=true;render();
   try{const result=await call('retry_validation',{task_name:options.taskName(),media_id:mediaId});validationState=result.validation_state||'Queued';tell('Validation queued. Checking the result…');await wait(options.taskName());tell('Voice ready. Save or Publish when you are ready to submit this form.');}
   catch(error){tell(error.message||'Validation could not finish. Keep the clip and ask the administrator to inspect its status.');}
   finally{uploading=false;render();}
  };
  if(options.existing?.audio_url)audio.src=options.existing.audio_url;
  if(options.existing)tell(options.existing.voice_validation?.message||options.existing.status);
  render();return {record,stop,remove,upload,dispose,setLocked:value=>{locked=Boolean(value);render();},play:async()=>{if(!valid())return;try{if(mediaId&&uploaded){const result=await call('view',{task_name:options.taskName(),media_id:mediaId});audio.src=result.url;render();}if(audio.src)await audio.play();}catch(_){tell('Could not play this clip. Reopen the form to refresh its access, or tap Play to allow audio.');}},element:section,isBusy:()=>recording||requesting||uploading,hasClip:()=>Boolean(blob||mediaId)};
 }
 root.cfg_task_voice={mount,chooseType};if(typeof module!=='undefined'&&module.exports)module.exports={chooseType,hostElement};
})(typeof window==='undefined'?globalThis:window);
