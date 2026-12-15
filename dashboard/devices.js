/* Device reads use owner-provisioned observation scopes; effects require exact grants. */
(() => {
'use strict';
let generation=0,loading=false,review=null,acting=false;
const workspace=()=>$('workspace').value.trim()||'main';
const message=(text,error=false)=>{ $('nodeSummary').textContent=text;$('nodeSummary').classList.toggle('error',error); };
async function load(){
 if(loading||!$('token').value||document.visibilityState==='hidden')return;
 loading=true;const cycle=++generation,scope=workspace();
 const current=()=>cycle===generation&&workspace()===scope&&!!$('token').value;
 try{
  const data=await api('/v1/customer/devices?workspace='+encodeURIComponent(scope));if(!current())return;
  const list=$('nodeList'),devices=data.devices||[];
  list.innerHTML=devices.map(d=>`<article class="item"><h3>${esc(d.device_id)}</h3><small>${esc(d.endpoint)}<br>Granted actions: ${esc(d.actions.join(', '))}</small><p data-node-state>Not observed</p><div class="actions">${d.actions.includes('stop')?`<button type="button" class="danger" data-node-action="stop" data-node-id="${esc(d.device_id)}">Stop device work</button>`:''}${d.actions.includes('revoke')?`<button type="button" class="secondary" data-node-action="revoke" data-node-id="${esc(d.device_id)}">Revoke device</button>`:''}</div></article>`).join('');
  message(devices.length?`${devices.length} configured device(s). Observations refresh every 15 seconds while visible; they do not verify completed work.`:'No devices connected. Provision AIBA Node locally, then review a connection below.');
  const cards=[...list.children];
  // Bound simultaneous observations without dropping devices from the list.
  for(let start=0;start<devices.length;start+=4){
   await Promise.all(devices.slice(start,start+4).map(async(d,offset)=>{
    const target=cards[start+offset].querySelector('[data-node-state]');
    if(!d.actions.includes('status')){target.textContent='Status permission not granted.';return;}
    if(!d.credential_available){target.textContent='Credential missing on AIBA host. Provision its configured environment reference and restart AIBA.';return;}
    try{
     const response=await api('/v1/customer/devices/'+encodeURIComponent(d.device_id)+'/status?workspace='+encodeURIComponent(scope));if(!current())return;
     if(!response.ok){target.textContent=response.error||'Device activity unknown. Check its service and scoped connection.';return;}
     const observation=response.result,device=observation.observation,resources=device.resources||{};
     const disk=resources.disk_free_bytes==null?'Disk unavailable':`${Math.round(resources.disk_free_bytes/(1024**3))} GiB disk free`;
     target.textContent=`${device.state||'unknown'} · observed ${new Date(observation.observed_at*1000).toLocaleTimeString()}${observation.cached?' (cached)':''} · ${disk}${device.active_operation_id?' · active '+device.active_operation_id:''} · ${device.pending_unknown||0} unresolved outcome(s).`;
    }catch{if(current())target.textContent='Observation unavailable; displayed activity is unknown. Check the connection before taking action.';}
   }));if(!current())return;
  }
 }catch(error){if(current())message(error.message||'Device observations unavailable.',true);}
 finally{loading=false;}
}
function close(){review=null;$('nodeApprovalDetails').replaceChildren();$('nodeApprovalDialog').close();}
async function request(action,payload){
 if(review||acting)throw Error('Finish the current device review first.');
 acting=true;
 try{
  const body={workspace:workspace(),action,payload};
  const response=await api('/v1/customer/devices',{method:'POST',body:JSON.stringify(body)});
  if(response.status==='approval_required'){
   review={body,response};$('nodeApprovalDetails').textContent=JSON.stringify(action==='pair'?response.review:{workspace:body.workspace,action,payload,requests:response.approval_required},null,2);
   $('nodeApprovalDialog').showModal();$('declineNode').focus();
  }else if(response.error)throw Error(response.error);
 }finally{acting=false;}
}
$('nodePairForm').addEventListener('submit',event=>{
 event.preventDefault();const invitation=$('pairInvite').value.trim();$('pairInvite').value='';
 request('pair',{invitation,device_id:$('pairName').value.trim()}).catch(error=>message(error.message,true));
});
$('nodeConnectForm').addEventListener('submit',event=>{
 event.preventDefault();request('connect',{device_id:$('nodeDeviceId').value.trim(),endpoint:$('nodeEndpoint').value.trim(),node_id:$('nodeIdentity').value.trim(),credential_env:$('nodeCredential').value.trim(),actions:$('nodeScopes').value.split(',').map(s=>s.trim()).filter(Boolean),cert_sha256:$('nodePin').value.trim(),allow_loopback:$('nodeLoopback').checked}).catch(error=>message(error.message,true));
});
$('nodeList').addEventListener('click',event=>{
 const button=event.target.closest('button[data-node-action]');if(!button)return;
 request(button.dataset.nodeAction,{device_id:button.dataset.nodeId,operation_id:'node-control-'+crypto.randomUUID()}).catch(error=>message(error.message,true));
});
$('declineNode').addEventListener('click',()=>{close();message('Device action declined; no authority granted.');});
$('nodeApprovalDialog').addEventListener('cancel',event=>{event.preventDefault();close();});
$('approveNode').addEventListener('click',async()=>{
 if(!review||acting)return;acting=true;const current=review;review=null;$('approveNode').disabled=true;
 try{
  const response=await api('/v1/customer/devices',{method:'POST',body:JSON.stringify({...current.body,approved_tools:current.response.approval_required.map(r=>r.approval_token)})});
  if(response.status==='approval_required')throw Error('Device approval expired or changed. Review the current exact action again.');
  if(response.error)throw Error(response.error);
  close();await load();message(response.status==='complete'?(['pair','connect'].includes(current.body.action)?'Device binding recorded. Inspect its dated connection observation.':'Device control independently verified.'):'Control attempted; interruption is not independently verified. Inspect its state before retrying.');
 }catch(error){close();message((error.message||'Device outcome unavailable')+' Inspect recorded state before retrying.',true);}
 finally{acting=false;$('approveNode').disabled=false;}
});
$('nodeSelectForm').addEventListener('submit',async event=>{
 event.preventDefault();const scope=workspace(),cycle=generation;
 const query=new URLSearchParams({workspace:scope,action:$('nodeRequiredAction').value,min_cpus:$('nodeCpus').value,
  min_memory_bytes:String(Number($('nodeMemory').value)*1024**3),min_disk_bytes:String(Number($('nodeDisk').value)*1024**3),
  min_gpu_bytes:String(Number($('nodeGpu').value)*1024**3),model:$('nodeModel').value});
 try{
  const result=await api('/v1/customer/devices/select?'+query);
  if(cycle===generation)$('nodeSelection').textContent=result.recommendation?'Recommended device: '+result.recommendation.device_id:'No ready device meets these requirements.';
 }catch{if(cycle===generation)$('nodeSelection').textContent='Device selection unavailable.';}
});
$('refreshNodes').addEventListener('click',()=>load());
$('connectDashboard').addEventListener('click',()=>load());
$('workspace').addEventListener('change',()=>{generation++;$('nodeSelection').textContent='';$('nodeList').replaceChildren();message('Checking selected workspace…');load();});
$('forgetToken').addEventListener('click',()=>{generation++;$('nodeSelection').textContent='';close();$('nodeList').replaceChildren();$('nodeConnectForm').reset();message('Connect this installation to observe devices.');});
const timer=setInterval(load,15000);
window.addEventListener('pagehide',()=>{generation++;clearInterval(timer);});
load();
})();
