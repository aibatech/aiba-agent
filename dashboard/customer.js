/* Standalone customer controls use the existing owner-token API, never a product bridge secret. */
(() => {
'use strict';
let snapshot=null, selected=null, busy=false, pending=null, lastReply='', voiceMode=false, recognition=null, maintenanceWatch=0;
let cid=sessionStorage.getItem('aiba_conversation')||('chat-'+crypto.randomUUID());
sessionStorage.setItem('aiba_conversation',cid);
const status=(message,error=false)=>{ $('customerStatus').textContent=message; $('customerStatus').classList.toggle('error',error); };
const maintenancePath='/v1/customer/maintenance';
const workersPath='/v1/customer/workers';
const ws=()=>$('workspace').value.trim()||'main';
const money=n=>n==null?'Unavailable':'$'+(Number(n)/100).toFixed(2);
const date=n=>n?new Date(n*1000).toLocaleString():'Not observed';
const words=s=>String(s||'unknown').replaceAll('_',' ');
const name=id=>snapshot?.agents.find(a=>a.id===id)?.name||id;
const json=(id,value)=>{ $(id).textContent=typeof value==='string'?value:JSON.stringify(value,null,2); };
function on(id,fn,event='click'){ $(id).addEventListener(event,async e=>{e.preventDefault(); try{await fn(e);}catch(error){status(error.message||String(error),true);} }); }
function options(id,rows,label){const value=$(id).value;$(id).replaceChildren(...rows.map(r=>new Option(label(r),r.id)));if(rows.some(r=>r.id===value))$(id).value=value;}
function resultError(r){if(r.status==='blocked'||r.error)throw Error(r.error||'Action blocked. Inspect readiness and the exact current attempt.');return r;}
function showApproval(path,body,r){
 if(path.endsWith('/chat')&&!r.task_id){status('Approval is required, but no resumable task was returned. No action was authorized. Inspect this task before retrying.',true);return;}
 pending={path,body:JSON.parse(JSON.stringify(body)),r};
 const operation=r.result?.operation;
 json('approvalDetails',{operation:operation||undefined,requests:r.approval_required.map(p=>({action:p.tool,summary:p.reason,fingerprint:p.fingerprint,expires_in_seconds:p.expires_in_seconds}))});
 $('approvalStatus').textContent='No action has been approved by this dialog.';
 $('approvalDialog').showModal();$('declineApproval').focus();
}
async function mutate(path,body){
 if(busy||pending)throw Error('Finish the current action or approval review first.');
 busy=true; status('Waiting for AIBA…');
 try{
  const r=await api(path,{method:'POST',body:JSON.stringify(body)});
  if(r.status==='approval_required'){showApproval(path,body,r);return r;}
  if(path===maintenancePath)return resultError(r);
  if(path===workersPath+'/cancel'){resultError(r);await loadWorkers();status(r.result?.message||'Worker status refreshed.');return r;}
  resultError(r);status('Action recorded. Refreshing observed state…');try{await loadWorkforce();}catch{status('Action recorded, but observations could not refresh. Refresh before taking another action.',true);}if(body.action==='review')$('artifactList').textContent='Review recorded. Reload deliverables to see the current exact version state.';return r;
 }catch(e){status((e.message||String(e))+' If the connection was interrupted, refresh and inspect state before retrying.',true);throw e;}
 finally{busy=false;}
}
const act=(action,payload={})=>mutate('/v1/customer/workforce',{workspace:ws(),action,payload});
const manage=(action,payload={})=>mutate('/v1/customer/manage',{workspace:ws(),action,payload});
function decline(){pending=null;$('approvalDialog').close();status('Declined. This dialog authorized no action.');}
on('declineApproval',decline);$('approvalDialog').addEventListener('cancel',e=>{e.preventDefault();decline();});
on('acceptApproval',async()=>{
 if(!pending||busy)return;
 const request=pending;pending=null;$('approvalDialog').close();
 const body={...request.body,approved_tools:request.r.approval_required.map(p=>p.approval_token)};
 if(request.path.endsWith('/chat'))body.task_id=request.r.task_id;
 const r=await mutate(request.path,body);
 if(request.path.endsWith('/chat')||request.path===maintenancePath)await showChatOutcome(r);
 else if(request.path!==workersPath+'/cancel'&&r.status!=='approval_required')status('Approved action recorded. Check the current observed state below.');
});
async function loadHistory(){const r=await api('/v1/customer/conversation?conversation_id='+encodeURIComponent(cid));$('messages').replaceChildren();for(const m of r.messages||[])message(m.role,m.content);}
function message(role,text){const item=document.createElement('div');item.className='message '+(role==='user'?'user':'assistant');const who=document.createElement('strong');who.textContent=role==='user'?'You':'AIBA';const content=document.createElement('div');content.textContent=text;item.append(who,content);$('messages').append(item);if(role!=='user'){lastReply=text;$('readReply').disabled=!('speechSynthesis'in window);} $('messages').scrollTop=$('messages').scrollHeight;}
async function waitForMaintenance(r){
 const watch=++maintenanceWatch;const deadline=Date.now()+120000;
 status('AIBA is restarting. Waiting for a new, ready instance…');
 while(watch===maintenanceWatch&&Date.now()<deadline){
  await new Promise(resolve=>setTimeout(resolve,1500));
  if(watch!==maintenanceWatch)return;
  try{
   const state=await api(maintenancePath,{cache:'no-store',signal:AbortSignal.timeout(4000)});
   if(watch!==maintenanceWatch)return;
   if(state.boot&&state.boot!==r.boot&&state.ready){
    if(state.version!==r.expected_version){status('AIBA restarted, but the approved version was not verified. Check the host before retrying.',true);return;}
    message('assistant',`AIBA is back and ready (version ${state.version}).`);
    status('AIBA is back and ready.');return;
   }
  }catch{/* Temporary disconnection is expected; never replay the command. */}
 }
 if(watch===maintenanceWatch)status('Could not verify AIBA came back. Check its host before retrying.',true);
}
async function showChatOutcome(r){
 if(r.status==='approval_required'){status('AIBA needs an exact approval. Review the dialog.');return;}
 if(r.result){message('assistant',typeof r.result==='string'?r.result:JSON.stringify(r.result));}
 if(r.status==='restarting'){await waitForMaintenance(r);return;}
 status(r.status==='complete'?'AIBA replied.':`Task ${words(r.status)}. Inspect its progress and any requested approvals.`);
}
on('chatForm',async()=>{
 const instruction=$('chatText').value.trim();if(!instruction)return;
 if(busy||pending||$('sendChat').disabled)throw Error('Wait for the current turn or approval review.');
 message('user',instruction);$('chatText').value='';$('sendChat').disabled=true;
 try{
  const r=instruction.toLowerCase()==='/update'?await mutate(maintenancePath,{conversation_id:cid}):await mutate('/v1/customer/chat',{instruction,conversation_id:cid,input_mode:voiceMode?'voice':'text'});
  voiceMode=false;await showChatOutcome(r);if(r.status!=='restarting')await loadWorkers().catch(()=>{});
 }
 finally{$('sendChat').disabled=false;}
},'submit');
on('newChat',()=>{if(busy||pending)throw Error('Finish the current turn or decline its approval first.');cid='chat-'+crypto.randomUUID();sessionStorage.setItem('aiba_conversation',cid);$('messages').replaceChildren();lastReply='';$('readReply').disabled=true;status('New conversation. Existing history remains in your private profile.');});
function render(data){
 snapshot=data;const report=data.report;
 $('observed').textContent='Last refreshed '+date(data.observed_at)+'. Background supervision '+(data.service_enabled?'running':data.service_configured?'configured but not running; restart with the worker enabled':'disabled; observations refresh on request')+'. A connection check does not verify delivered work.';
 const policy=report.policy;
 $('workforceSummary').textContent=policy?`Authority ${policy.authority} · ${policy.stopped?'New dispatches paused':'Policy permits reviewed work'} · ${money(policy.committed_cents)} committed of ${money(policy.budget_cents)} budget`:'No management authority configured. Connect an agent, set an owner policy, then review an execution contract.';
 const recommendations=[...(report.attention||[]).map(a=>({risk:a.kind,action:a.action,assignment_id:a.assignment_id})),...(report.actionable_recommendations||[])];
 $('alerts').innerHTML=recommendations.slice(0,12).map(a=>`<p class="notice"><strong>${esc(words(a.risk))}</strong> · ${esc(a.action)}${a.assignment_id?' · '+esc(data.assignments.find(x=>x.id===a.assignment_id)?.description||a.assignment_id):''}</p>`).join('')||'<p class="muted">No open operational recommendations in the recorded evidence.</p>';
 $('agentList').innerHTML=data.agents.map(a=>`<article class="item"><h3>${esc(a.name)} <span class="badge">${a.enabled?esc(words(a.health)):'disabled'}</span></h3><p>${esc(a.role)} · ${esc(a.integration)}</p><small>Declared interface: ${esc(a.capabilities.join(', ')||'none')}<br>Last successful connectivity: ${esc(date(a.last_success))}<br>${a.connection_configured?(a.credential_available?'Connection configured; not a claim of available execution':'Credential missing on the AIBA host'):'Adapter not configured'}${a.endpoint?'<br>'+esc(a.endpoint):''}</small><p>${a.enabled&&a.capabilities.includes('health')?`<button class="secondary" data-probe="${esc(a.id)}">Check connection</button>`:''}<button class="secondary" data-enable="${esc(a.id)}" data-state="${a.enabled?'false':'true'}">${a.enabled?'Disable':'Enable'}</button></p></article>`).join('')||'<p class="muted">No agents connected. Open Connect an agent below.</p>';
 $('agentList').querySelectorAll('[data-enable]').forEach(b=>b.onclick=()=>manage('enabled',{agent_id:b.dataset.enable,enabled:b.dataset.state==='true'}).catch(()=>{}));
 $('agentList').querySelectorAll('[data-probe]').forEach(b=>b.onclick=()=>manage('probe',{agent_id:b.dataset.probe}).catch(()=>{}));
 $('objectiveList').innerHTML=report.objectives.map(o=>`<article class="item"><strong>${esc(o.description)}</strong><br><small>Priority ${o.priority} · ${o.verified}/${o.assignments} assignments independently accepted</small><label for="priority-${esc(o.id)}">Change priority</label><select id="priority-${esc(o.id)}">${[1,2,3,4,5].map(n=>`<option value="${n}" ${n===o.priority?'selected':''}>${n}</option>`).join('')}</select><button class="secondary" data-priority="${esc(o.id)}">Review priority</button></article>`).join('')||'<p class="muted">Add an objective to begin.</p>';
 $('objectiveList').querySelectorAll('[data-priority]').forEach(b=>b.onclick=()=>act('objective_priority',{objective_id:b.dataset.priority,priority:Number($('priority-'+b.dataset.priority).value)}).catch(()=>{}));
 options('assignObjective',report.objectives,o=>o.description);
 options('assignAgent',data.agents.filter(a=>a.enabled),a=>a.name+' · '+a.role+' · '+words(a.health));
 const picked=new Set([...$('assignDependencies').querySelectorAll('input:checked')].map(o=>o.value));
 if(!document.activeElement?.closest('#assignDependencies')){
  $('assignDependencies').innerHTML=data.assignments.map(a=>`<label class="check"><input type="checkbox" value="${esc(a.id)}" ${picked.has(a.id)?'checked':''}>${esc(a.description)} · ${esc(words(a.status))}</label>`).join('')||'<p class="muted">No prior assignments.</p>';
 }
 options('replacementAgent',data.agents.filter(a=>a.enabled),a=>a.name+' · '+a.role);
 $('assignmentList').innerHTML=data.assignments.map(a=>{const observation=report.operation_observations?.find(o=>o.assignment_id===a.id);return `<article class="item"><h3>${esc(a.description)} <span class="badge">${esc(words(a.status))}</span></h3><p>${esc(name(a.agent_id))} · ${esc(report.objectives.find(o=>o.id===a.objective_id)?.description||'Objective')}</p><small>${observation?'Agent-reported status: '+esc(words(observation.last_status))+' · '+esc(date(observation.last_observed_at)):'Internal agent activity unavailable'}${observation?.last_activity_event?'<br>Reported event: '+esc(observation.last_activity_event)+' · '+esc(date(observation.last_activity_at)):''}</small><p><button class="secondary" data-assignment="${esc(a.id)}">Open workflow and deliverables</button></p></article>`;}).join('')||'<p class="muted">No assignments yet. Create one above.</p>';
 $('assignmentList').querySelectorAll('[data-assignment]').forEach(b=>b.onclick=()=>selectAssignment(b.dataset.assignment));
 const costs=report.costs||[];
 $('resources').innerHTML=`<p>${data.assignments.filter(a=>['in_progress','dispatching','unknown','cancellation_requested'].includes(a.status)).length} active or unresolved assignments · ${Object.entries(report.status_counts).map(([k,v])=>esc(words(k))+': '+v).join(' · ')||'no work recorded'}</p><p>Historical reservation estimates: ${money(costs.reduce((n,c)=>n+c.reserved_cents,0))} · Owner-settled spend: ${costs.some(c=>c.settled_cents!=null)?money(costs.reduce((n,c)=>n+(c.settled_cents||0),0)):'Unavailable'}</p><p class="muted">Model token totals above cover AIBA’s recorded provider calls. External-agent tokens and billed charges are unavailable unless independently supplied. Connectivity, reservations and unobserved usage are never measured zero.</p>`;
 if(!document.activeElement?.closest('#policyForm')&&policy){$('authority').value=String(policy.authority);$('budget').value=(policy.budget_cents/100).toFixed(2);$('policyStopped').checked=!!policy.stopped;}
 if(selected&&data.assignments.some(a=>a.id===selected))selectAssignment(selected,false);
}
async function loadWorkforce(){if(!$('token').value)return;const workspace=ws();const d=await api('/v1/customer/workforce?workspace='+encodeURIComponent(workspace));if(ws()===workspace)render(d);}
function selectAssignment(id,scroll=true){
 selected=id;const item=snapshot.assignments.find(a=>a.id===id);if(!item)return;
 $('workDetail').hidden=false;$('workDetailTitle').textContent=item.description;
 json('workDetailInfo',`Agent: ${name(item.agent_id)}\nState: ${words(item.status)}\nAcceptance criteria:\n${item.criteria.map(c=>'• '+c).join('\n')}\nDependencies: ${item.dependencies.map(d=>snapshot.assignments.find(a=>a.id===d)?.description||d).join(', ')||'None'}`);
 $('backgroundAssignment').disabled=!snapshot.background_authorization_available;
 if(scroll){$('artifactList').replaceChildren();$('workActionStatus').textContent='Review the execution contract before dispatch. Background authorization requires AIBA_WORKER_ENABLED=true, AIBA_SUPERVISION_ENABLED=true and AIBA_MASTER_KEY on the host.';$('workDetail').scrollIntoView({block:'start'});}
}
function attempt(){const e=snapshot.report.evidence.find(e=>e.assignment_id===selected);if(!e)throw Error('This assignment has no recorded attempt. Configure a contract and request execution first.');return e.attempt;}
on('verifyBrowser',async()=>{
 const button=$('verifyBrowser'),output=$('browserProof');
 button.disabled=true;output.textContent='Testing whether AIBA can read a fixed public page…';
 try{const r=await api('/v1/diagnostics/browser',{method:'POST'});output.textContent=r.detail;}
 catch(e){output.textContent=e.message||'Browser test could not complete.';}
 finally{button.disabled=false;}
});
let workerRefreshPending=false;
async function loadWorkers(){
 if(workerRefreshPending||!$('token').value)return;
 const access=$('token').value;
 workerRefreshPending=true;
 try{
  const data=await api(workersPath,{cache:'no-store'});if($('token').value!==access)return;
  const items=data.workers||[], list=$('workerList');list.replaceChildren();
  const queued=items.filter(row=>row.status==='queued').length;
  const running=items.filter(row=>row.status==='running').length;
  $('workerTotals').textContent=data.enabled?`${queued} queued · ${running} running · ${items.length} shown${data.scheduler_active?'':' · This process is not the worker scheduler'}`:'New background workers are disabled. Existing history is still available.';
  for(const row of items){
   const entry=document.createElement('article');entry.className='item';
   const title=document.createElement('h3');title.textContent=`Worker ${row.id.slice(0,8)} · ${words(row.status)}`;
   const detail=document.createElement('small');detail.textContent='Task '+row.parent_task_id.slice(0,8)+' · Updated '+new Date(row.updated_at).toLocaleString();
   entry.append(title,detail);
   if(row.result){const result=document.createElement('pre');result.textContent=row.result;entry.append(result);}
   if(data.scheduler_active&&['queued','running'].includes(row.status)){
    const stop=document.createElement('button');stop.type='button';stop.className='secondary';stop.textContent='Review stop request';
    stop.onclick=()=>mutate(workersPath+'/cancel',{worker_id:row.id}).catch(()=>{});entry.append(stop);
   }
   list.append(entry);
  }
  if(!items.length)list.textContent='No workers for your tasks yet.';
 }finally{workerRefreshPending=false;}
}
on('refreshWorkers',loadWorkers);
on('refreshDashboard',connect);
on('refreshWorkforce',loadWorkforce);
on('workspace',async()=>{selected=null;$('workDetail').hidden=true;await loadWorkforce();},'change');
on('objectiveForm',async()=>{await act('objective',{description:$('objectiveText').value.trim(),priority:Number($('objectivePriority').value)});},'submit');
on('assignmentForm',async()=>{await act('assign',{objective_id:$('assignObjective').value,agent_id:$('assignAgent').value,description:$('assignText').value.trim(),criteria:$('assignCriteria').value.split('\n').map(s=>s.trim()).filter(Boolean),dependencies:[...$('assignDependencies').querySelectorAll('input:checked')].map(o=>o.value)});},'submit');
on('policyForm',()=>manage('policy',{authority:Number($('authority').value),budget_cents:Math.round(Number($('budget').value)*100),stopped:$('policyStopped').checked}),'submit');
on('emergencyStop',()=>manage('stop'));
function agentFields(){const demo=$('agentType').value==='reference';$('referenceFields').hidden=!demo;for(const id of ['agentEndpoint','agentCredential','agentTarget','agentLoopback'])$(id).disabled=demo;$('agentEndpoint').required=!demo;$('agentCredential').required=!demo;$('agentTarget').required=['openclaw','compatible'].includes($('agentType').value);}
on('agentType',agentFields,'change');agentFields();
on('agentForm',()=>{const type=$('agentType').value;const adapter=type==='reference'?{type,operation:'copy',text:$('referenceText').value}:{type,endpoint:$('agentEndpoint').value.trim(),credential_env:$('agentCredential').value.trim(),allow_loopback:$('agentLoopback').checked};if(['openclaw','compatible'].includes(type))adapter.target=$('agentTarget').value.trim();return manage('register',{name:$('agentName').value.trim(),role:$('agentRole').value.trim(),adapter,capabilities:$('agentCaps').value.split(',').map(s=>s.trim()).filter(Boolean)});},'submit');
on('recommendAgents',async()=>{const r=resultError(await act('plan',{capabilities:['submit']}));const d=r.result;const box=$('agentRecommendation');box.replaceChildren();const p=document.createElement('p');p.textContent=d.recommendation?`Suggested: ${d.recommendation.name}. ${d.recommendation.basis}. Active assignments: ${d.recommendation.active_assignments}; verified success rate: ${d.recommendation.verified_success_rate==null?'insufficient verified history':Math.round(d.recommendation.verified_success_rate*100)+'%'}.`:'No eligible agent. Check connection capabilities and workload.';box.append(p);for(const [id,reasons] of Object.entries(d.excluded||{})){const p=document.createElement('p');p.textContent=name(id)+': '+reasons.join('; ');box.append(p);}if(d.recommendation)$('assignAgent').value=d.recommendation.agent_id;});
on('checkEligibility',async()=>{const r=await act('eligibility',{assignment_id:selected});json('workActionStatus',r.result?.eligible?'Ready for exact dispatch approval.':(r.result?.reasons||[r.error]).join('\n'));});
on('contractForm',()=>act('contract',{assignment_id:selected,expected_sha256:$('reviewMode').value==='exact'?$('contractHash').value.trim():null,review_mode:$('reviewMode').value==='owner',max_cost_cents:Math.round(Number($('contractCost').value)*100),timeout_seconds:Number($('contractTimeout').value),operation_class:$('artifactOnly').checked?'artifact_only':'external_effects'}),'submit');
on('reviewMode',()=>{$('contractHash').required=$('reviewMode').value==='exact';},'change');
on('deadlineForm',()=>act('deadline',{assignment_id:selected,timestamp:new Date($('assignmentDeadline').value).getTime()/1000}),'submit');
on('runAssignment',()=>act('dispatch',{assignment_id:selected}));
on('settlementForm',()=>act('settle_cost',{assignment_id:selected,attempt:attempt(),actual_cents:Math.round(Number($('settlementCost').value)*100),evidence:$('settlementEvidence').value.trim()}),'submit');
on('reassignWork',()=>act('reassign',{assignment_id:selected,attempt:attempt(),replacement:$('replacementAgent').value,reason:$('recoveryReason').value.trim()}));
on('backgroundAssignment',()=>act('authorize',{assignment_id:selected,control:'dispatch',ttl:300}));
for(const [id,action] of [['reconcileWork','reconcile'],['cancelWork','cancel'],['retryWork','retry'],['reopenWork','reopen_blocked'],['reviseWork','revise']])on(id,()=>act(action,{assignment_id:selected,attempt:attempt()}));
on('loadArtifacts',async()=>{
 const r=resultError(await act('artifacts',{assignment_id:selected,include_content:true}));const box=$('artifactList');box.replaceChildren();
 for(const artifact of r.result.artifacts||[]){
  const article=document.createElement('article');article.className='item';const heading=document.createElement('h3');heading.textContent=`Deliverable v${artifact.version} · ${words(artifact.review_state)}`;
  const note=document.createElement('p');note.textContent=artifact.integrity_valid?'Stored bytes match this version’s hash. Inspect the content against every acceptance criterion.':'Integrity check failed. Do not approve this artifact.';
  const pre=document.createElement('pre');const bytes=Uint8Array.from(atob(artifact.untrusted_artifact_base64||''),c=>c.charCodeAt(0));pre.textContent=new TextDecoder().decode(bytes);
  const hash=document.createElement('small');hash.textContent='SHA-256 '+artifact.sha256;article.append(heading,note,hash,pre);
  if(artifact.review_state==='awaiting_review'){
   const label=document.createElement('label');label.textContent='Review reason';const reason=document.createElement('textarea');reason.maxLength=2000;reason.id='review-reason-'+artifact.version;label.htmlFor=reason.id;article.append(label,reason);
   for(const decision of ['accepted','rejected','revision_requested']){const button=document.createElement('button');button.className=decision==='accepted'?'':'secondary';button.textContent=({accepted:'Accept verified deliverable',rejected:'Reject deliverable',revision_requested:'Request revision'})[decision];button.disabled=!artifact.integrity_valid;button.onclick=async()=>{try{if(!reason.value.trim())throw Error('Record why this deliverable meets or misses the criteria.');await act('review',{assignment_id:selected,attempt:artifact.attempt,version:artifact.version,sha256:artifact.sha256,decision,reason:reason.value.trim()});}catch(e){status(e.message,true);}};article.append(button);}
  }
  const download=document.createElement('button');download.className='secondary';download.textContent='Download artifact';download.onclick=()=>{const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));const a=document.createElement('a');a.href=url;a.download='deliverable-v'+artifact.version+'.bin';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};article.append(download);box.append(article);
 }
 if(!box.children.length)box.textContent='No deliverable has been submitted for this assignment.';
});
async function loadMessaging(){
 const c=await api('/v1/connectors');const box=$('messagingStatus');box.replaceChildren();
 const guides={telegram:['AIBA_TELEGRAM_ENABLED=true','AIBA_TELEGRAM_BOT_TOKEN','AIBA_TELEGRAM_ALLOWED_USERS','https://core.telegram.org/bots/tutorial'],whatsapp:['AIBA_WHATSAPP_ENABLED=true','AIBA_WHATSAPP_ACCESS_TOKEN','AIBA_WHATSAPP_PHONE_NUMBER_ID','AIBA_WHATSAPP_VERIFY_TOKEN','AIBA_WHATSAPP_APP_SECRET','AIBA_WHATSAPP_ALLOWED_NUMBERS','https://developers.facebook.com/docs/whatsapp/cloud-api/get-started']};
 for(const [kind,d] of Object.entries(c)){const article=document.createElement('article');article.className='item';const h=document.createElement('h3');h.textContent=kind==='telegram'?'Telegram':'WhatsApp';const p=document.createElement('p');p.textContent=(d.enabled?'Enabled · live delivery not verified':'Not enabled')+' · '+words(d.mode)+(d.configuration_error?' · Check host configuration':'');const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent='Connection instructions';const text=document.createElement('p');const guide=guides[kind];text.textContent='Configure on the AIBA host, then restart: '+guide.slice(0,-1).join(', ')+'. '+(kind==='whatsapp'?'Webhook: /v1/connectors/whatsapp/webhook. Meta must reach this path over verified public HTTPS.':'Message the bot from an explicitly allowed numeric user ID.');const a=document.createElement('a');a.href=guide.at(-1);a.textContent='Official setup guide';a.target='_blank';a.rel='noopener noreferrer';details.append(summary,text,a);article.append(h,p,details);box.append(article);}
}
function setupVoice(){
 const Speech=window.isSecureContext&&(window.SpeechRecognition||window.webkitSpeechRecognition);
 if(!Speech){$('voiceStatus').textContent='Microphone transcription is unavailable in this browser. Use a supported browser with a microphone, or type your message.';}
 else{recognition=new Speech();recognition.continuous=false;recognition.interimResults=false;recognition.lang=navigator.language||'en-US';recognition.onstart=()=>{$('dictate').textContent='Stop dictation';$('dictate').setAttribute('aria-pressed','true');$('voiceStatus').textContent='Listening. Browser speech processing may use its external service.';$('stopVoice').disabled=false;};recognition.onresult=e=>{$('chatText').value+=( $('chatText').value?' ':'')+Array.from(e.results).map(r=>r[0].transcript).join(' ');voiceMode=true;$('voiceStatus').textContent='Transcript ready. Edit it, then choose Send.';$('chatText').focus();};recognition.onerror=e=>{$('voiceStatus').textContent=({ 'not-allowed':'Microphone permission was denied. Allow access in browser settings, or type instead.','audio-capture':'No working microphone is available. Connect a microphone or type instead.','no-speech':'No speech was detected. Check your microphone and try again.',network:'The browser speech service could not connect. Type instead or retry.'})[e.error]||'Dictation stopped. Type or retry.';};recognition.onend=()=>{$('dictate').textContent='Start dictation';$('dictate').setAttribute('aria-pressed','false');};$('voiceStatus').textContent='Browser dictation is available; microphone and transcription are not yet verified.';}
 $('voiceConsent').onchange=()=>{$('dictate').disabled=!recognition||!$('voiceConsent').checked;if(!$('voiceConsent').checked)recognition?.abort();};
 $('dictate').onclick=()=>{if(!recognition||!$('voiceConsent').checked)return;if($('dictate').getAttribute('aria-pressed')==='true')recognition.stop();else{window.speechSynthesis?.cancel();try{recognition.start();}catch{$('voiceStatus').textContent='Dictation could not start. Check device permissions or type instead.';}}};
 $('readReply').onclick=()=>{if(!lastReply||!window.speechSynthesis)return;recognition?.abort();speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(lastReply);utterance.onstart=()=>{$('voiceStatus').textContent='Playing AIBA’s reply.';$('stopVoice').disabled=false;};utterance.onend=()=>{$('voiceStatus').textContent='Playback finished.';$('stopVoice').disabled=true;};utterance.onerror=()=>{$('voiceStatus').textContent='Playback unavailable. Read the text reply instead.';};speechSynthesis.speak(utterance);};
 $('stopVoice').onclick=()=>{recognition?.abort();window.speechSynthesis?.cancel();$('voiceStatus').textContent='Audio stopped.';$('stopVoice').disabled=true;};
}
async function connect(){if(!$('token').value){$('connectionPanel').open=true;throw Error('Enter the installation token from your launcher.');}sessionStorage.setItem('aiba_token',$('token').value);status('Loading your workspace…');await Promise.all([refreshAll(),loadWorkforce(),loadHistory(),loadMessaging(),loadWorkers()]);status('Workspace refreshed. Statuses reflect only recorded observations.');}
on('connectDashboard',connect);$('token').addEventListener('change',()=>connect().catch(e=>status(e.message,true)));
on('forgetToken',()=>{maintenanceWatch++;decline();recognition?.abort();window.speechSynthesis?.cancel();sessionStorage.removeItem('aiba_token');$('token').value='';snapshot=null;selected=null;lastReply='';for(const form of document.querySelectorAll('form'))form.reset();$('prompt').value='';for(const id of ['workerTotals','workerList','browserProof','messages','stats','providers','models','rules','agentList','objectiveList','assignmentList','resources','alerts','artifactList','workforceSummary','agentRecommendation'])$(id).replaceChildren();$('workDetail').hidden=true;$('readReply').disabled=true;for(const i of document.querySelectorAll('input[type=password]'))i.value='';$('connectionPanel').open=true;status('Token forgotten. Private profile data remains on the AIBA host.');});
let refreshTimer=setInterval(()=>{if(!document.hidden&&$('liveRefresh').checked&&$('token').value&&!busy&&!pending)Promise.all([loadWorkforce(),loadWorkers()]).catch(e=>status('Refresh failed: '+e.message+'. Displayed observations may be stale.',true));},15000);
window.addEventListener('pagehide',()=>{clearInterval(refreshTimer);recognition?.abort();window.speechSynthesis?.cancel();});
setupVoice();fetch('/health').then(r=>r.json()).then(h=>$('runtimeVersion').textContent='v'+h.version).catch(()=>{});
if($('token').value)connect().catch(e=>status('Unable to connect: '+e.message+'. Check the token and that AIBA is running.',true));else $('connectionPanel').open=true;
})();
