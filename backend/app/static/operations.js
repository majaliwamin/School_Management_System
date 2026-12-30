/* Administrative operations, rendered separately from existing modules. */
const opsOpt=(v,t)=>'<option value="'+esc(v)+'">'+esc(t)+'</option>';
const opsSelect=(name,label,items)=>'<label>'+esc(label)+'<select name="'+name+'" required>'+opsOpt('','Select…')+items.map(([v,t])=>opsOpt(v,t)).join('')+'</select></label>';
const opsInput=(name,label,type='text',value='',extra='')=>'<label>'+esc(label)+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" required '+extra+'></label>';
const opsTable=(heads,body)=>'<div class="table-scroll"><table class="records"><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+(body.map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')||'<tr><td colspan="'+heads.length+'" class="empty">No records yet.</td></tr>')+'</tbody></table></div>';
const opsReq=(path,method='GET',data)=>api('/operations'+path,{method,...(data===undefined?{}:{body:JSON.stringify(data)})});
function opsForm(form,fn,fail){
 form.onsubmit=async e=>{e.preventDefault();const btn=form.querySelector('[type=submit]');if(btn.disabled)return;btn.disabled=true;try{await fn(Object.fromEntries(new FormData(form)),form)}catch(err){fail(err)}finally{btn.disabled=false}};
}
async function schoolSettingsPage(){
 const actor=currentUser;const root=document.createElement('div');root.className='ops-workspace';
 const here=()=>active==='school_settings'&&currentUser===actor&&root.isConnected;
 root.innerHTML='<div class="page-heading"><div><h1>School settings</h1><p>Academic calendar and operational configuration</p></div></div><div class="ops-tabs" role="group" aria-label="School settings sections"></div><p class="error" id="opsError" role="alert"></p><div id="opsMain"></div>';
 $('content').replaceChildren(root);
 const get=id=>root.querySelector('#'+id),main=get('opsMain'),fail=e=>{if(here())get('opsError').textContent=e.message||String(e)};
 let data,tab='calendar',history=[];
 const reload=async()=>{data=await opsReq('/settings');if(here())render()};
 function render(){
  if(!here())return;get('opsError').textContent='';
  root.querySelector('.ops-tabs').innerHTML=[['calendar','Academic calendar'],['progression','Promotion & graduation'],['configuration','School configuration']].map(([v,t])=>'<button type="button" class="secondary" data-tab="'+v+'" aria-pressed="'+(tab===v)+'">'+t+'</button>').join('');
  root.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;render()});
  if(tab==='calendar')calendar();else if(tab==='progression')progression();else configuration();
 }
 const termName=t=>t.academic_year+' · '+t.name;
 function calendar(){
  main.innerHTML='<div class="ops-grid"><section class="panel"><div class="panel-heading"><h2>Current academic calendar</h2></div><div class="finance-summary"><div><span class="subtle">Academic year</span><b>'+esc(data.active_year?.name||'Not set')+'</b></div><div><span class="subtle">Active term</span><b>'+esc(data.active_term?.name||'Not set')+'</b></div></div><form class="ops-form" id="activateTerm">'+opsSelect('term_id','Activate term',data.terms.map(t=>[t.id,termName(t)]))+'<button class="primary" type="submit">Set active term</button></form><p class="subtle">Activation changes the default report term. Existing marks, fees and attendance are retained.</p></section><section class="panel"><h2>Create academic year</h2><form class="ops-form" id="yearForm">'+opsInput('name','Year label (e.g. 2027)','text','','maxlength="40"')+'<div class="ops-form-row">'+opsInput('start_date','Start date','date')+opsInput('end_date','End date','date')+'</div><button class="primary" type="submit">Create year</button></form></section></div>'+
    '<section class="panel ops-section"><div class="panel-heading"><h2>Add term</h2><button class="text-link" data-go="terms">Manage existing terms</button></div><form id="termForm" class="ops-form"><div class="ops-form-row">'+opsSelect('academic_year','Academic year',data.years.map(y=>[y.name,y.name]))+opsInput('name','Term name','text','','maxlength="60"')+opsInput('start_date','Start date','date')+opsInput('end_date','End date','date')+'</div><button class="primary" type="submit">Add term</button></form></section>'+
    '<section class="panel"><div class="panel-heading"><h2>Academic years</h2></div>'+opsTable(['Year','Start','End','Status'],data.years.map(y=>[esc(y.name),esc(y.start_date),esc(y.end_date),y.id===data.active_year?.id?'<span class="pill">Current</span>':esc(y.configured?'Configured':'Imported from terms')]))+'</section>';
  if(data.active_term)get('activateTerm').elements.term_id.value=String(data.active_term.id);
  const activateForm=get('activateTerm');opsForm(activateForm,async d=>{const selected=data.terms.find(t=>String(t.id)===d.term_id),changingYear=data.active_year&&selected?.academic_year!==data.active_year.name;if(!confirm(changingYear?'Activate the new academic year? Learners without progression decisions will remain in their current forms.':'Set this term as the active academic term?'))return;await opsReq('/active-term','PUT',{term_id:Number(d.term_id),allow_unprocessed:Boolean(changingYear)});toast('Active term updated');await reload()},fail);
  opsForm(get('yearForm'),async d=>{await opsReq('/years','POST',d);toast('Academic year created');await reload()},fail);
  opsForm(get('termForm'),async d=>{await api('/records/terms',{method:'POST',body:JSON.stringify(d)});toast('Term created');await reload()},fail);
 }
 function progression(){
  const destinations=data.years.filter(y=>data.active_year&&y.start_date>data.active_year.end_date);
  main.innerHTML='<section class="panel ops-section"><div class="panel-heading"><h2>Progress learners</h2></div><p class="ops-note">Review each learner before committing. Form 1–3 can progress to the next form or be retained; Form 4 can graduate or be retained. Previous academic reports and financial records are preserved.</p>'+
    (data.active_year?'<p>Current year: <b>'+esc(data.active_year.name)+'</b></p>':'<p>Set an active term in Academic calendar first.</p>')+
    '<form id="previewForm" class="ops-form">'+opsSelect('target_year_id','Destination year',destinations.map(y=>[y.id,y.name]))+'<button class="primary" type="submit" '+(!destinations.length?'disabled':'')+'>Preview progression</button></form><div id="progressPreview"></div></section><section class="panel"><div class="panel-heading"><h2>Progression history</h2></div><div id="progressHistory">Loading…</div></section>';
  opsReq('/promotions').then(r=>{if(here()&&tab==='progression'){history=r;get('progressHistory').innerHTML=opsTable(['Learner','Year transition','From','To','Decision','Recorded by'],r.map(x=>[esc(x.first_name+' '+x.last_name),esc(x.source_year+' → '+x.target_year),esc(x.from_form),esc(x.to_form||'Alumna'),esc(x.decision),esc(x.actor)]))}}).catch(fail);
  opsForm(get('previewForm'),async d=>{
    const preview=await opsReq('/promotions/preview?target_year_id='+Number(d.target_year_id));if(!here()||tab!=='progression')return;
    const p=get('progressPreview');p.innerHTML='<h3>'+esc(preview.source.name+' → '+preview.target.name)+'</h3>'+
     opsTable(['Select','Admission','Learner','Current form','Decision','Destination'],preview.learners.map(r=>['<input class="ops-selection" type="checkbox" data-check="'+Number(r.id)+'" aria-label="Select '+esc(r.first_name+' '+r.last_name)+'">',esc(r.admission_no),esc(r.first_name+' '+r.last_name),esc(r.form),'<select data-decision="'+Number(r.id)+'" aria-label="Decision for '+esc(r.first_name+' '+r.last_name)+'">'+(r.next_class_id?opsOpt('Promote','Promote'):'')+(r.form==='Form 4'?opsOpt('Graduate','Graduate'):'')+opsOpt('Retain','Retain')+'</select>','<span data-destination="'+Number(r.id)+'"></span>']))+
     '<div class="ops-actions"><button class="secondary" type="button" id="selectAllProgression">Select all</button><button class="primary" type="button" id="commitProgression">Apply selected decisions</button><span class="subtle" id="selectionCount">0 selected</span></div>';
    const selected=()=>[...p.querySelectorAll('[data-check]:checked')].map(b=>Number(b.dataset.check));
    const update=()=>{get('selectionCount').textContent=selected().length+' selected';get('commitProgression').disabled=!selected().length;
      for(const r of preview.learners){const v=p.querySelector('[data-decision="'+r.id+'"]').value;p.querySelector('[data-destination="'+r.id+'"]').textContent=v==='Graduate'?'Alumna':v==='Retain'?r.form:r.next_form||'Missing form'}};
    p.querySelectorAll('input,select').forEach(x=>x.onchange=update);
    get('selectAllProgression').onclick=()=>{const all=[...p.querySelectorAll('[data-check]')],checked=all.every(x=>x.checked);all.forEach(x=>x.checked=!checked);update()};
    get('commitProgression').onclick=async e=>{const ids=selected();if(!ids.length||!confirm('Apply selected progression decisions for '+ids.length+' learners? Historical records will be retained.'))return;const btn=e.currentTarget;btn.disabled=true;try{
      const result=await opsReq('/promotions','POST',{source_year_id:preview.source.id,target_year_id:preview.target.id,decisions:preview.learners.filter(r=>ids.includes(r.id)).map(r=>({student_id:r.id,expected_class_id:r.class_id,decision:p.querySelector('[data-decision="'+r.id+'"]').value}))});
      toast(result.processed+' learners progressed');await reload();
    }catch(err){fail(err);btn.disabled=false}};
    update();
  },fail);
 }
 function configuration(){
  main.innerHTML='<section class="panel ops-section"><div class="panel-heading"><h2>Standard lesson periods</h2></div><p class="subtle">Saved periods can be selected when adding or editing a timetable lesson.</p><form class="ops-form" id="periodForm"><div id="periodRows"></div><div class="ops-actions"><button class="secondary" id="addPeriod" type="button">＋ Add period</button><button class="primary" type="submit">Save periods</button></div></form></section>'+
    '<section class="panel ops-section"><div class="panel-heading"><h2>Fee templates · MWK</h2></div><p class="subtle">These are billing defaults, not invoices. Applying a template still requires explicit approval when issuing school fees.</p>'+
    (data.can_configure_fees?'<form class="ops-form" id="feeTemplate"><div class="ops-form-row">'+opsSelect('class_id','Form',data.forms.map(f=>[f.id,f.name]))+opsSelect('term_id','Academic term',data.terms.map(t=>[t.id,termName(t)]))+opsInput('amount','Fee amount (MWK)','number','','min="0.01" step="0.01"')+opsInput('due_date','Due date','date')+'</div><button class="primary" type="submit">Save fee template</button></form>':'')+
    opsTable(['Form','Term','Default fee','Due date',...(data.can_configure_fees?['']:[])],data.fee_templates.map(f=>[esc(f.form),esc(f.academic_year+' · '+f.term_name),esc(money(f.amount)),esc(f.due_date),...(data.can_configure_fees?['<button type="button" class="row-btn delete" data-remove-template="'+Number(f.id)+'">Remove</button>']:[])]))+'</section>'+
    '<div class="ops-grid"><section class="panel"><h2>Subjects</h2><p class="subtle">Manage active subjects used for lesson scheduling and examination papers.</p><button class="secondary" data-go="subjects">Subject catalogue</button></section><section class="panel"><h2>Examination grading scale</h2><p class="subtle">Adjust grade bands within Examinations. Published results retain their original grade scale.</p><button class="secondary" data-go="formal_exams">Manage grade bands</button></section></div>';
  const list=get('periodRows'),add=r=>{const row=document.createElement('div');row.className='ops-period';row.innerHTML=opsInput('name','Period name','text',r.name||'','maxlength="60"')+opsInput('start_time','Start','time',r.start_time||'')+opsInput('end_time','End','time',r.end_time||'')+'<button class="row-btn delete" type="button">Remove</button>';row.querySelector('button').onclick=()=>row.remove();list.append(row)};
  data.periods.forEach(add);if(!data.periods.length)add({});get('addPeriod').onclick=()=>{if(list.children.length<30)add({})};
  opsForm(get('periodForm'),async()=>{const periods=[...list.children].map(row=>Object.fromEntries([...row.querySelectorAll('input')].map(i=>[i.name,i.value])));await opsReq('/periods','PUT',{periods});toast('Lesson periods saved');await reload()},fail);
  if(data.can_configure_fees){opsForm(get('feeTemplate'),async d=>{await opsReq('/fee-template','PUT',{...d,class_id:Number(d.class_id),term_id:Number(d.term_id),amount:Number(d.amount)});toast('Fee template saved');await reload()},fail);
   root.querySelectorAll('[data-remove-template]').forEach(b=>b.onclick=async()=>{if(!confirm('Remove this default fee template? Existing invoices remain unchanged.'))return;try{await opsReq('/fee-template/'+Number(b.dataset.removeTemplate),'DELETE');await reload()}catch(e){fail(e)}})}
 }
 await reload();
}

async function auditHistoryPage(){
 const actor=currentUser,root=document.createElement('div');root.className='ops-workspace';$('content').replaceChildren(root);
 root.innerHTML='<div class="page-heading"><div><h1>Audit history</h1><p>Read-only record of changes and sign-ins</p></div></div><section class="panel"><form id="auditFilter" class="ops-form-row"><label>Module<select name="module"><option value="">All modules</option></select></label><label>Exact username<input name="actor" maxlength="60" placeholder="All users"></label><button type="submit" class="primary">Filter</button></form><p id="auditError" class="error" role="alert"></p><div id="auditTable"></div><div class="ops-actions"><button type="button" class="secondary" id="auditMore" disabled>Older records</button></div></section>';
 const get=id=>root.querySelector('#'+id),here=()=>root.isConnected&&active==='audit_history'&&currentUser===actor;let before=0,display=[];
 async function load(reset=false){
  if(reset){before=0;display=[]}
  const f=get('auditFilter'),q=new URLSearchParams({module:f.elements.module.value,actor:f.elements.actor.value,before:String(before)}),d=await opsReq('/audit?'+q);
  if(!here())return;
  const old=f.elements.module.value;f.elements.module.innerHTML=opsOpt('','All modules')+d.modules.map(m=>opsOpt(m,m)).join('');f.elements.module.value=old;
  display.push(...d.records);before=d.next_before||0;get('auditMore').disabled=!before;
  get('auditTable').innerHTML=opsTable(['Time (server)','Account','Action','Module','Record ID'],display.map(r=>[esc(r.created_at),esc(r.actor),esc(r.action.replaceAll('_',' ')),esc(r.module.replaceAll('_',' ')),esc(r.record_id)]));
 }
 const fail=e=>{if(here())get('auditError').textContent=e.message};opsForm(get('auditFilter'),()=>load(true),fail);get('auditMore').onclick=()=>load().catch(fail);await load(true);
}

async function recoveryPage(){
 const actor=currentUser,d=await opsReq('/backup/status');if(active!=='recovery'||currentUser!==actor)return;
 const root=document.createElement('div');root.className='ops-workspace';$('content').replaceChildren(root);
 root.innerHTML='<div class="page-heading"><div><h1>Backups & recovery</h1><p>Protect school records with encrypted recovery files.</p></div></div>'+
 '<div class="ops-grid"><section class="panel"><h2>Storage</h2><div class="finance-summary"><div><span class="subtle">Database</span><b>'+esc(d.storage==='postgresql'?'PostgreSQL':'SQLite')+'</b></div><div><span class="subtle">Scheduled copies</span><b>'+esc(d.scheduled?'Configured':'Not configured')+'</b></div></div><p class="subtle">'+esc(d.note)+'</p>'+(d.latest?'<p>Latest: '+esc(d.latest)+'</p>':'')+(d.demo?'<p class="ops-note">Demo mode: the free Render filesystem may reset. Save your recovery file separately. Do not enter real learner information.</p>':'')+'</section>'+
 '<section class="panel"><h2>Download encrypted backup</h2><p class="subtle">Save this file and its recovery passphrase separately. The file includes school records and password hashes but excludes active sessions. Only an administrator can create it.</p><form id="backupForm" class="ops-form">'+opsInput('current_password','Current sign-in password','password','','autocomplete="current-password"')+opsInput('backup_passphrase','Recovery passphrase (8+ characters)','password','','minlength="8" autocomplete="new-password"')+'<p class="error" id="backupError" role="alert"></p><button class="primary" type="submit">Download recovery file</button></form></section></div>'+
 '<section class="panel"><h2>Restore procedure</h2><p>Restoring must be performed into a separate empty database, using the encrypted file and its passphrase. This prevents accidentally overwriting the active school database. Contact the system administrator to run the documented recovery procedure.</p></section>';
 const form=root.querySelector('#backupForm');opsForm(form,async(data)=>{
  const result=await opsReq('/backup/export','POST',data);if(active!=='recovery'||currentUser!==actor||!root.isConnected)return;
  const bytes=Uint8Array.from(atob(result.content_base64),c=>c.charCodeAt(0));
  const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'})),a=document.createElement('a');a.href=url;a.download=result.filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);form.reset();toast('Encrypted recovery file downloaded');
 },e=>root.querySelector('#backupError').textContent=e.message);
}
