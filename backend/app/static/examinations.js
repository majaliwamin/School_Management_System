/* Formal examination management: role-specific controls, server-authorized data. */
async function examinationPage(){
 const role=currentUser.role,manager=['admin','headteacher'].includes(role),staff=manager||role==='teacher';
 const root=document.createElement('div');root.className='exam-workspace';$('content').replaceChildren(root);
 const stillHere=()=>active==='formal_exams'&&root.isConnected&&currentUser;
 const req=(path,method='GET',body)=>api('/examinations'+path,{method,...(body===undefined?{}:{body:JSON.stringify(body)})});
 const option=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
 const name=l=>l.first_name+' '+l.last_name;
 const fmt=n=>n===null||n===undefined?'—':Number(n).toLocaleString('en',{maximumFractionDigits:2});
 const pct=n=>n===null||n===undefined?'—':fmt(n)+'%';
 const badge=s=>'<span class="pill '+(s==='Published'?'':s==='Submitted'?'warn':'')+'">'+esc(s)+'</span>';
 const pageTitle=staff?'Examinations & results':'Published examination results';
 root.innerHTML='<div class="page-heading"><div><h1>'+pageTitle+'</h1><p>'+(staff?'Formal examination sessions, subject mark sheets and reviewed results.':'View examination results published for your linked learner(s).')+'</p></div><div class="exam-actions">'+(manager?'<button class="secondary" id="examScale">Grade boundaries</button><button class="primary" id="examCreate">＋ New examination</button>':'')+'</div></div><div id="examEditor"></div><p id="examPageError" class="error" role="alert"></p><section class="panel" id="examList"><div class="empty">Loading examinations…</div></section><div id="examDetail"></div>';
 let selected=null, requestVersion=0;
 const list=root.querySelector('#examList'),detail=root.querySelector('#examDetail'),editor=root.querySelector('#examEditor'),error=root.querySelector('#examPageError');
 const fail=e=>{if(stillHere())error.textContent=e.message};
 const lock=async(btn,fn)=>{btn.disabled=true;error.textContent='';try{await fn()}catch(e){fail(e)}finally{if(btn.isConnected)btn.disabled=false}};
 async function reload(){
  const sessions=await req('/sessions');if(!stillHere())return;
  list.innerHTML='<div class="panel-heading"><h2>'+ (staff?'Examination sessions':'Available results')+'</h2><span class="subtle">'+sessions.length+' sessions</span></div>'+
   (sessions.length?'<div class="exam-session-grid">'+sessions.map(s=>'<button type="button" class="exam-session '+(selected===s.id?'chosen':'')+'" data-session="'+Number(s.id)+'"><span class="exam-session-top">'+badge(s.status)+'<small>'+esc(s.exam_date)+'</small></span><b>'+esc(s.name)+'</b><span>'+esc(s.class_name+' · '+s.term_label)+'</span></button>').join('')+'</div>':'<div class="empty">'+(staff?'No examination sessions yet.':'No published examination results yet.')+'</div>');
  list.querySelectorAll('[data-session]').forEach(btn=>btn.onclick=()=>lock(btn,()=>openSession(Number(btn.dataset.session))));
 }
 async function openSession(id){
  selected=id;error.textContent=''; const version=++requestVersion;
  for(const btn of list.querySelectorAll('[data-session]'))btn.classList.toggle('chosen',Number(btn.dataset.session)===id);
  detail.innerHTML='<div class="panel empty">Loading examination…</div>';
  const data=await req('/sessions/'+id);
  if(!stillHere()||version!==requestVersion)return;
  renderDetail(data);
 }
 function renderDetail(data){
  const s=data.session, draft=s.status==='Draft';
  const controls=staff?'<div class="exam-actions">'+(draft?'<button class="primary" data-action="submit">Submit for review</button>':'')+(manager&&draft?'<button class="row-btn delete" data-action="delete">Delete draft</button>':'')+(manager&&s.status==='Submitted'?'<button class="primary" data-action="publish">Approve & publish</button>':'')+(manager&&!draft?'<button class="secondary" data-action="reopen">'+(s.status==='Published'?'Withdraw & reopen':'Return for correction')+'</button>':'')+'</div>':'';
  detail.innerHTML='<section class="panel exam-detail-panel"><div class="panel-heading"><div><h2>'+esc(s.name)+'</h2><p class="subtle">'+esc(s.class_name+' · '+s.term_label+' · '+s.exam_date)+'</p></div>'+badge(s.status)+'</div>'+controls+
   (data.summary?'<div class="stats exam-stats">'+stat('Learners',data.summary.learners,'Examination roster','students')+stat('Marks recorded',data.summary.marked+' / '+data.summary.expected,'Scores or explicit absences','exams')+stat('Class mean',pct(data.summary.mean_percentage),data.summary.fully_scored+' fully scored learners','exams')+'</div>':'')+
   (staff&&draft?'<div class="exam-paper-entry"><label>Paper<select id="examPaper">'+data.papers.map(p=>option(p.id,p.subject+' ('+fmt(p.max_score)+' marks)')).join('')+'</select></label><div id="examMarks"></div></div>':'')+
   '<div class="exam-results"><div class="panel-heading"><h2>'+(staff?'Calculated results':'Published result card(s)')+'</h2><button class="secondary" id="printExamination">Print / Save PDF</button></div><div id="examPrintable">'+data.learners.map(l=>'<article class="exam-learner-result"><header><div><div class="report-school-name">'+esc(data.school.name)+'</div><p class="subtle">'+esc(data.school.location+' · '+s.name+' · '+s.class_name+' · '+s.term_label+' · '+s.exam_date)+'</p><h3>'+esc(name(l))+'</h3><p class="subtle">'+esc(l.admission_no)+'</p></div><div class="report-summary"><span class="subtle">Overall result</span><strong>'+esc(pct(l.overall_percentage))+'</strong><span>'+esc(l.overall_grade??(l.complete?'Absent paper(s)':'Incomplete'))+'</span></div></header><div class="table-scroll"><table class="records"><thead><tr><th>Subject</th><th>Status</th><th>Marks</th><th>Percentage</th><th>Grade</th></tr></thead><tbody>'+l.papers.map(p=>'<tr><td>'+esc(p.subject)+'</td><td>'+esc(p.status)+'</td><td>'+esc(fmt(p.score)+' / '+fmt(p.max_score))+'</td><td>'+pct(p.percentage)+'</td><td>'+esc(p.grade??'—')+'</td></tr>').join('')+'</tbody></table></div></article>').join('')+'<p class="subtle">Total obtained ÷ total available marks × 100. Overall grade is withheld if any paper is absent or unmarked. Grade boundaries are configurable school settings'+(demoMode?' (illustrative demo values, not official MANEB or school grades).':'.')+'</p></div></div></section>';
  detail.querySelectorAll('[data-action]').forEach(btn=>btn.onclick=()=>lock(btn,async()=>{
   const action=btn.dataset.action;
   const msg=action==='delete'?'Delete this draft and all its entered marks? This cannot be undone.':action==='publish'?'Publish these results to linked families?':action==='reopen'?'Reopen this examination for corrections? Published results will be hidden from families until approved again.':'Submit all marked papers to the headteacher for review?';
   if(!confirm(msg))return;
   if(action==='delete'){await req('/sessions/'+s.id,'DELETE');if(!stillHere())return;selected=null;requestVersion++;detail.replaceChildren();await reload();toast('Draft deleted');return;}
   await req('/sessions/'+s.id+'/'+action,'POST');
   if(!stillHere())return;
   toast(action==='publish'?'Results published':action==='reopen'?'Examination reopened':'Submitted for review');await reload();await openSession(s.id);
  }));
  detail.querySelector('#printExamination').onclick=()=>{document.body.classList.add('exam-print');try{window.print()}finally{document.body.classList.remove('exam-print')}};
  if(staff&&draft){
   const select=detail.querySelector('#examPaper');
   const markBox=detail.querySelector('#examMarks');select.onchange=()=>renderMarks(data,Number(select.value),markBox);
   renderMarks(data,Number(select.value),markBox);
  }
 }
 function renderMarks(data,pid,box){
  const paper=data.papers.find(p=>p.id===pid);if(!paper)return;
  box.innerHTML='<form id="examMarkForm"><div class="table-scroll"><table class="records"><thead><tr><th>Learner</th><th>Mark status</th><th>Score / '+fmt(paper.max_score)+'</th></tr></thead><tbody>'+data.learners.map(l=>{
    const m=l.papers.find(p=>p.id===pid);
    return '<tr data-student="'+Number(l.student_id)+'"><td><b>'+esc(name(l))+'</b><div class="subtle">'+esc(l.admission_no)+'</div></td><td><label class="exam-input"><select class="exam-mark-status" aria-label="Status for '+esc(name(l))+'">'+['Unmarked','Scored','Absent'].map(x=>'<option value="'+x+'"'+(m.status===x?' selected':'')+'>'+x+'</option>').join('')+'</select></label></td><td><label class="exam-input"><input type="number" min="0" max="'+paper.max_score+'" step="any" class="exam-score" aria-label="Score for '+esc(name(l))+'" value="'+esc(m.score??'')+'"></label></td></tr>';
   }).join('')+'</tbody></table></div><div class="toolbar"><span class="subtle">Select Scored, Absent, or Unmarked separately.</span><button type="submit" class="primary">Save paper marks</button></div></form>';
  const form=box.querySelector('form');
  for(const tr of form.querySelectorAll('tr[data-student]')){
   const status=tr.querySelector('.exam-mark-status'),score=tr.querySelector('.exam-score');
   const sync=()=>{score.disabled=status.value!=='Scored';score.required=status.value==='Scored';if(score.disabled)score.value='';};
   status.onchange=sync;sync();
  }
  form.onsubmit=e=>{e.preventDefault();const btn=form.querySelector('button[type=submit]');lock(btn,async()=>{
    const records=[...form.querySelectorAll('tr[data-student]')].map(tr=>{const status=tr.querySelector('.exam-mark-status').value,score=tr.querySelector('.exam-score').value;return {student_id:Number(tr.dataset.student),status,score:status==='Scored'?Number(score):null}});
    const updated=await req('/sessions/'+data.session.id+'/papers/'+pid+'/marks','PUT',{records});
    if(!stillHere()||selected!==data.session.id||!box.isConnected)return;
    renderDetail(updated);const select=detail.querySelector('#examPaper');select.value=pid;select.onchange();toast('Paper marks saved');
  })};
 }
 if(manager){
  root.querySelector('#examCreate').onclick=async e=>lock(e.currentTarget,async()=>{
   const [terms,forms,subjects]=await Promise.all([api('/records/terms'),api('/records/classes'),api('/records/subjects')]);if(!stillHere())return;
   editor.innerHTML='<section class="panel"><div class="panel-heading"><h2>New examination</h2><button type="button" class="row-btn" id="closeExamEditor">Cancel</button></div><form id="createExam"><div class="exam-form-grid"><label>Examination name<input name="name" required maxlength="100" placeholder="End of term examination"></label><label>Form<select name="class_id" required><option value="">Select form</option>'+forms.map(c=>option(c.id,c.name)).join('')+'</select></label><label>Academic term<select name="term_id" required><option value="">Select term</option>'+terms.map(t=>option(t.id,t.academic_year+' · '+t.name)).join('')+'</select></label><label>Examination date<input name="exam_date" required type="date" value="'+localDate()+'"></label></div><h3>Subject papers and maximum marks</h3><div class="exam-subject-list">'+subjects.filter(s=>s.status==='Active').map(s=>'<div class="exam-subject" data-subject="'+Number(s.id)+'"><label class="exam-check"><input type="checkbox" class="exam-include"> '+esc(s.name)+'</label><label>Maximum <input class="exam-maximum" type="number" min="0.01" max="10000" step="any" value="100"></label></div>').join('')+'</div><button class="primary" type="submit">Create draft examination</button></form></section>';
   editor.querySelector('#closeExamEditor').onclick=()=>editor.replaceChildren();
   const form=editor.querySelector('form');
   form.onsubmit=ev=>{ev.preventDefault();lock(form.querySelector('[type=submit]'),async()=>{
     const f=new FormData(form),papers=[...form.querySelectorAll('[data-subject]')].filter(r=>r.querySelector('.exam-include').checked).map(r=>({subject_id:Number(r.dataset.subject),max_score:Number(r.querySelector('.exam-maximum').value)}));
     if(!papers.length)throw new Error('Select at least one paper.');
     const created=await req('/sessions','POST',{name:f.get('name'),class_id:Number(f.get('class_id')),term_id:Number(f.get('term_id')),exam_date:f.get('exam_date'),papers});
     if(!stillHere())return;editor.replaceChildren();await reload();await openSession(created.id);toast('Draft examination created');
   })};
  });
  root.querySelector('#examScale').onclick=async e=>lock(e.currentTarget,async()=>{
   const current=await req('/grade-bands');if(!stillHere())return;
   editor.innerHTML='<section class="panel"><div class="panel-heading"><div><h2>Grade boundaries</h2><p class="subtle">Set inclusive minimum percentages. Include a boundary of 0. Changes apply to drafts, not submitted or published results.'+(demoMode?' The starting scale is illustrative.':'')+'</p></div><button class="row-btn" id="closeExamScale">Cancel</button></div><form id="gradeForm"><div id="gradeRows"></div><div class="exam-actions"><button type="button" class="secondary" id="addGrade">＋ Add grade</button><button class="primary" type="submit">Save boundaries</button></div></form></section>';
   const form=editor.querySelector('form'),rows=editor.querySelector('#gradeRows');
   const addRow=b=>{const el=document.createElement('div');el.className='exam-grade-row';el.innerHTML='<label>Grade<input maxlength="20" class="grade-label" required value="'+esc(b.label??'')+'"></label><label>Minimum (%)<input type="number" min="0" max="100" step="any" required class="grade-min" value="'+esc(b.minimum??'')+'"></label><button class="row-btn delete" type="button">Remove</button>';el.querySelector('button').onclick=()=>el.remove();rows.append(el)};
   (current.length?current:[{label:'',minimum:''},{label:'',minimum:0}]).forEach(addRow);
   editor.querySelector('#addGrade').onclick=()=>addRow({});editor.querySelector('#closeExamScale').onclick=()=>editor.replaceChildren();
   form.onsubmit=ev=>{ev.preventDefault();lock(form.querySelector('[type=submit]'),async()=>{
    const bands=[...rows.children].map(r=>({label:r.querySelector('.grade-label').value,minimum:Number(r.querySelector('.grade-min').value)}));await req('/grade-bands','PUT',{bands});if(!stillHere())return;editor.replaceChildren();if(selected)await openSession(selected);toast('Grade boundaries saved');
   })};
  });
 }
 try{await reload()}catch(e){fail(e)}
}
