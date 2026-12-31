/* Explicit workflows; no personal data cached by the service worker. */
const prodBack='<button class="secondary service-back" data-go="school_services">‹ School services</button>';
function prodForm(title,fields,label,submit){
 const d=$('productionDialog'),form=$('productionForm'),btn=$('productionSubmit');
 $('productionTitle').textContent=title;$('productionFields').innerHTML=fields;$('productionError').textContent='';btn.textContent=label;btn.hidden=false;btn.disabled=false;
 $('productionClose').onclick=()=>d.close();d.onclose=()=>{$('productionFields').replaceChildren();form.onsubmit=null};
 form.onsubmit=async e=>{e.preventDefault();btn.disabled=true;$('productionError').textContent='';try{await submit(Object.fromEntries(new FormData(form)),d,btn)}catch(err){$('productionError').textContent=err.message}finally{btn.disabled=false}};
 if(!d.open)d.showModal();
}
async function productionAction(action,id){
 if(action==='enroll'){
  prodForm('Enroll approved learner','<label>Unique admission number<input name="admission_no" required maxlength="60"></label><p class="subtle">This creates the learner and an audited admission event.</p>','Enroll',async(f,d)=>{await api('/production/admissions/'+id+'/enroll',{method:'POST',body:JSON.stringify(f)});d.close();toast('Learner enrolled');await go('admissions')});
 }else if(action==='issue'){
  prodForm('Issue one-time recovery code','<p class="subtle">Verify the account holder’s identity privately before providing the code. It expires after 15 minutes.</p><label>Your current password<input name="current_password" type="password" required autocomplete="current-password"></label>','Issue code',async(f,d,btn)=>{const x=await api('/auth/recovery/issue',{method:'POST',body:JSON.stringify({...f,account_id:id})});$('productionFields').innerHTML='<p>Account: <b>'+esc(x.username)+'</b></p><label>One-time recovery code<input readonly value="'+esc(x.code)+'"></label><p>Share privately; the code will not be displayed again.</p>';btn.hidden=true});
 }else if(action==='payslip'){
  try{const [settlements,plans,staff]=await Promise.all([api('/records/payroll_disbursements'),api('/records/payroll_plans'),api('/records/staff')]);
   const item=settlements.find(x=>x.id===id),plan=plans.find(x=>x.id===item?.plan_id),employee=staff.find(x=>x.id===plan?.staff_id);
   if(!item||!plan||!employee)throw new Error('Payroll record unavailable');
   prodForm('Payslip',schoolDocumentBrand()+'<h3>'+esc(employee.name+' · '+employee.staff_no)+'</h3>'+insightTable(['Details','Value'],[['Period',plan.month],['Gross',money(plan.gross)],['Deductions',money(plan.deductions)],['Net paid',money(item.amount)],['Payment date',item.date],['Reference',item.reference]])+(demoMode?'<p>Fictional demonstration document.</p>':''),'Print / Save PDF',async()=>{const target=document.createElement('div');target.id='financePrintTarget';target.innerHTML=$('productionFields').innerHTML;document.body.append(target);document.body.classList.add('finance-print');try{window.print()}finally{document.body.classList.remove('finance-print');target.remove()}});
  }catch(e){toast(e.message)}
 }else if(action==='message'){
  // Re-fetch consent and the draft rather than rely on a stale browser record.
  try{
   const [drafts,contacts,provider]=await Promise.all([api('/records/notification_queue'),api('/records/guardian_contacts'),api('/messaging/status')]);
   const draft=drafts.find(x=>x.id===id),c=contacts.find(x=>x.id===draft?.contact_id);
   if(!draft||draft.status!=='Draft'||c?.consent!=='Granted')throw new Error('Active consent and draft required.');
   const msg=encodeURIComponent(draft.message),phone=c.phone;
   const dispatched=provider.dispatches.find(x=>x.draft_id===id),canSend=!demoMode&&!dispatched&&provider.channels.includes(c.channel);
   const destination=c.channel==='WhatsApp'?'https://wa.me/'+phone.slice(1)+'?text='+msg:'sms:'+phone+'?body='+msg;
   prodForm('Review guardian message','<p>'+esc(c.channel)+' · '+esc(phone)+'</p><p>'+esc(draft.message)+'</p><p class="subtle">'+(demoMode?'Outbound messaging is disabled in demo.':dispatched?'Provider status: '+esc(dispatched.state+' · '+dispatched.provider_status):canSend?'Explicitly send using the configured messaging provider. Provider charges may apply.':'Review the message in your messaging app before sending; delivery is not tracked.')+'</p>'+(!demoMode&&!dispatched&&!canSend?'<a class="secondary" rel="noopener noreferrer" target="_blank" href="'+esc(destination)+'">Open messaging app</a>':''),canSend?'Send via provider':'Close',async(f,d,btn)=>{if(!canSend){d.close();return}if(!confirm('Send this reviewed '+c.channel+' message to '+phone+' through the configured provider?'))return;const x=await api('/messaging/'+id+'/send',{method:'POST',body:JSON.stringify({phone,channel:c.channel,message:draft.message,confirmed:true})});$('productionFields').innerHTML='<p>'+esc(x.state+' · '+x.provider_status)+'</p><p>Accepted is not a delivery confirmation. Check the provider before retrying an uncertain result.</p>';btn.hidden=true});
  }catch(e){toast(e.message)}
 }
}
$('recoverLogin').onclick=()=>prodForm('Recover account','<p class="subtle">Ask the school administrator for a private one-time recovery code.</p><label>Username<input name="username" required autocomplete="username"></label><label>Recovery code<input name="code" required autocomplete="one-time-code"></label><label>New password<input name="new_password" type="password" required minlength="8" autocomplete="new-password"></label>','Reset password',async(f,d)=>{await api('/auth/recovery/redeem',{method:'POST',body:JSON.stringify(f)});d.close();$('loginError').textContent='Password reset. Sign in with your new password.'});
async function generatorPage(){
 const data=await api('/production/timetable/preview');if(active!=='generator'||!currentUser)return;
 const [forms,staff]=await Promise.all([api('/records/classes'),api('/records/staff')]);if(active!=='generator'||!currentUser)return;
 const names=(items,id)=>items.find(x=>x.id===id)?.name||id;
 $('content').innerHTML=prodBack+'<div class="page-heading"><div><h1>Timetable generator</h1><p>Active term: '+esc(data.term)+'. Existing lessons are retained.</p></div><button class="secondary" data-go="teacher_assignments">Teaching allocations</button></div><div class="stats service-stats">'+stat('Existing lessons',data.existing_count,'Retained','timetable')+stat('Proposed lessons',data.planned.length,'Clash-free slots','timetable')+stat('Unplaced',data.unplaced.reduce((n,x)=>n+x.missing,0),'Resolve before applying','staff')+'</div><section class="panel service-section"><h2>Proposed lessons</h2>'+(!data.allocations?'<p>No active-term allocations. Add teaching allocations first.</p>':insightTable(['Day','Time','Form','Subject','Teacher','Room'],data.planned.map(x=>[x.day,x.start_time+'–'+x.end_time,names(forms,x.class_id),x.subject,names(staff,x.teacher_id),x.room])))+'</section>'+(data.unplaced.length?'<section class="panel service-section"><h2>Unplaced requirements</h2>'+insightTable(['Form','Subject','Teacher','Missing','Reason'],data.unplaced.map(x=>[x.form,x.subject,x.teacher,x.missing,x.reason]))+'</section>':'')+'<div class="toolbar"><p id="generatorError" class="error"></p><button id="applyGenerator" class="primary" '+(!data.planned.length||data.unplaced.length?'disabled':'')+'>Apply preview</button></div>';
 $('applyGenerator').onclick=async()=>{if(!confirm('Add '+data.planned.length+' proposed lessons to the existing timetable?'))return;const b=$('applyGenerator');b.disabled=true;try{const x=await api('/production/timetable/apply',{method:'POST',body:JSON.stringify({signature:data.signature})});toast(x.added+' lessons added');go('timetable')}catch(e){$('generatorError').textContent=e.message;b.disabled=false}};
}
async function transcriptPage(){
 const learners=await api('/records/students');if(active!=='transcripts'||!currentUser)return;
 $('content').innerHTML='<div class="page-heading"><h1>Academic transcripts</h1></div><section class="panel academic-controls"><form id="transcriptForm"><label>Learner<select name="learner" required><option value="">Select…</option>'+learners.map(s=>'<option value="'+s.id+'">'+esc(s.first_name+' '+s.last_name+' · '+s.admission_no)+'</option>').join('')+'</select></label><button class="primary">View transcript</button></form><p class="error" id="transcriptError"></p></section><div id="transcriptResult"></div>';
 if(learners.length===1)$('transcriptForm').elements.learner.value=learners[0].id;
 $('transcriptForm').onsubmit=async e=>{e.preventDefault();const f=e.target;try{const d=await api('/production/transcript/'+f.elements.learner.value);if(active!=='transcripts'||!f.isConnected)return;$('transcriptResult').innerHTML='<div class="report-actions"><button class="primary" id="printTranscript">Print / Save PDF</button></div><article class="panel report-card" id="printableReport">'+schoolDocumentBrand()+'<h2>Academic transcript</h2><p>'+esc(d.student.first_name+' '+d.student.last_name+' · '+d.student.admission_no)+'</p><p class="subtle">Published school examination results only. This is not a MANEB certificate.</p>'+insightTable(['Date','Term','Form','Examination','Subject','Score','Maximum','%'],d.results.map(x=>[x.exam_date,x.term_label,x.class_name,x.examination,x.subject,x.score??x.status,x.max_score,x.percentage]))+(demoMode?'<p class="subtle">Fictional demonstration records.</p>':'')+'</article>';$('printTranscript').onclick=()=>window.print()}catch(err){if(f.isConnected)$('transcriptError').textContent=err.message}};
}
async function bankPage(){
 const d=await api('/production/bank');if(active!=='reconciliation'||!currentUser)return;
 $('content').innerHTML=prodBack+'<div class="page-heading"><div><h1>Bank reconciliation</h1><p>Match statement references and amounts to posted bank or cheque transactions.</p></div><button class="primary" data-go="bank_entries">Statement entries</button></div><div class="stats service-stats">'+stat('Statement credits',money(d.statement_credits),'Recorded credits','fees')+stat('Statement debits',money(d.statement_debits),'Recorded debits','fees')+stat('Matched entries',d.matched_count,d.statement.length+' total','fees')+'</div><section class="panel service-section"><h2>Statement reconciliation</h2>'+insightTable(['Reference','Date','Direction','Amount (MWK)','Ledger ID','Status'],d.statement.map(x=>[x.reference,x.date,x.direction,x.amount,x.ledger_id,x.state]))+'</section><section class="panel service-section"><h2>Unmatched ledger transactions</h2>'+insightTable(['ID','Date','Direction','Amount (MWK)','Reference'],d.unmatched_ledger.map(x=>[x.id,x.date,x.direction,x.amount,x.reference]))+'</section>';
}
if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/sw.js').catch(()=>{});
/* Explicitly saved, encrypted, account-bound attendance drafts. Never cache credentials. */
const DRAFT_KEY='school-encrypted-attendance-v1';
const bytes64=v=>btoa(Array.from(new Uint8Array(v),b=>String.fromCharCode(b)).join(''));
const from64=v=>Uint8Array.from(atob(v),c=>c.charCodeAt(0));
async function draftKey(pass,salt){
 const material=await crypto.subtle.importKey('raw',new TextEncoder().encode(pass),'PBKDF2',false,['deriveKey']);
 return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:300000,hash:'SHA-256'},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
}
function addOfflineDraft(form,data){
 if(!window.crypto?.subtle)return;
 const toolbar=form.querySelector('.toolbar:last-child'),btn=document.createElement('button');
 btn.type='button';btn.className='secondary';btn.textContent='Save encrypted offline draft';toolbar.append(btn);
 btn.onclick=()=>{
  const changes=[...form.querySelectorAll('[data-student]')].map(tr=>({student_id:Number(tr.dataset.student),status:tr.querySelector('.mark-status').value,note:tr.querySelector('.mark-note').value})).filter(m=>m.status&&data.records.some(r=>r.student_id===m.student_id&&(r.status!==m.status||(r.note||'')!==m.note.trim())));
  if(!changes.length){toast('No changed attendance marks to save');return}
  const expected=changes.map(m=>{const r=data.records.find(x=>x.student_id===m.student_id);return {student_id:r.student_id,status:r.status,note:r.note||''}});
  const owner=currentUser.username;
  prodForm('Save encrypted attendance draft','<p>Choose a private passphrase to encrypt this draft on this device. Do not use a shared device. A new draft replaces the previous local draft only if you confirm.</p><label>Draft passphrase (12+ characters)<input type="password" name="pass" required minlength="12" autocomplete="new-password"></label>','Encrypt and save',async(f,d)=>{
   if(localStorage.getItem(DRAFT_KEY)&&!confirm('Replace the existing local encrypted attendance draft?'))return;
   const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
   const key=await draftKey(f.pass,salt);
   const payload={owner,class_id:data.class_id,date:data.date,records:changes,expected};
   const encrypted=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(JSON.stringify(payload)));
   if(currentUser?.username!==owner)throw new Error('Account changed');
   localStorage.setItem(DRAFT_KEY,JSON.stringify({salt:bytes64(salt),iv:bytes64(iv),cipher:bytes64(encrypted)}));d.close();toast('Encrypted draft saved on this device');
  });
 };
}
function addOfflineSync(filters){
 if(!window.crypto?.subtle)return;
 let saved;try{saved=localStorage.getItem(DRAFT_KEY)}catch{return}if(!saved)return;
 const button=document.createElement('button');button.className='secondary';button.type='button';button.textContent='Sync encrypted draft';filters.append(button);
 button.onclick=()=>prodForm('Unlock attendance draft','<p>Reconnect and sign in as the same account. The server checks for competing attendance edits before saving.</p><label>Draft passphrase<input type="password" name="pass" required autocomplete="off"></label>','Unlock and sync',async(f,d)=>{
  let draft;try{const stored=JSON.parse(localStorage.getItem(DRAFT_KEY)),key=await draftKey(f.pass,from64(stored.salt));draft=JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:from64(stored.iv)},key,from64(stored.cipher))))}catch{throw new Error('Unable to unlock draft. Check your passphrase.')}
  if(draft.owner!==currentUser?.username)throw new Error('Sign in with the account that saved the draft');
  if(!confirm('Sync '+draft.records.length+' changed marks for '+draft.date+'?'))return;
  const {owner,...body}=draft;await api('/academic/register',{method:'PUT',body:JSON.stringify(body)});
  localStorage.removeItem(DRAFT_KEY);d.close();toast('Attendance draft synchronized');await go('class_register');
 });
 const discard=document.createElement('button');discard.type='button';discard.className='row-btn';discard.textContent='Discard local draft';discard.onclick=()=>{if(confirm('Discard the encrypted attendance draft on this device?')){localStorage.removeItem(DRAFT_KEY);button.remove();discard.remove()}};filters.append(discard);
}
