/* Recurring weekly timetable, built from the existing scoped lesson records. */
const TIMETABLE_DAYS=Object.freeze(['Monday','Tuesday','Wednesday','Thursday','Friday']);
let timetablePreferences=null,timetableRequest=0;
function resetTimetable(){timetablePreferences=null;timetableRequest++}
function timetableToday(){
  try{return new Intl.DateTimeFormat('en-GB',{weekday:'long',timeZone:'Africa/Blantyre'}).format(new Date())}catch{return new Intl.DateTimeFormat('en-GB',{weekday:'long'}).format(new Date())}
}
function timetableSort(a,b){
  return TIMETABLE_DAYS.indexOf(a.day)-TIMETABLE_DAYS.indexOf(b.day)||
    a.start_time.localeCompare(b.start_time)||a.end_time.localeCompare(b.end_time)||
    a.form.localeCompare(b.form,undefined,{numeric:true})||a.subject.localeCompare(b.subject)||Number(a.id)-Number(b.id);
}
function timetableTone(subject){
  let hash=0;for(const ch of String(subject).toLowerCase())hash=(hash*31+ch.charCodeAt(0))>>>0;
  return hash%6;
}
function timetableModel(raw,classes,staff,filters={}){
  const classNames=new Map(classes.map(c=>[String(c.id),c.name]));
  const teacherNames=new Map(staff.map(s=>[String(s.id),s.name]));
  const all=raw.filter(r=>TIMETABLE_DAYS.includes(r.day)).map(r=>({...r,form:classNames.get(String(r.class_id))||'Form unavailable',teacher:teacherNames.get(String(r.teacher_id))||'Teacher unavailable'})).sort(timetableSort);
  const query=String(filters.query||'').trim().toLowerCase();
  const visible=all.filter(r=>(!filters.form||String(r.class_id)===String(filters.form))&&
    (!filters.teacher||String(r.teacher_id)===String(filters.teacher))&&
    (!query||[r.subject,r.form,r.teacher,r.room||'',r.day,r.start_time,r.end_time].join(' ').toLowerCase().includes(query)));
  // Use exact recorded ranges rather than assuming fixed period lengths.
  // Even a filtered form retains the actual time rows of the accessible school timetable.
  const slots=[...new Map(all.map(r=>[r.start_time+'|'+r.end_time,{key:r.start_time+'|'+r.end_time,start:r.start_time,end:r.end_time}])).values()]
    .sort((a,b)=>a.start.localeCompare(b.start)||a.end.localeCompare(b.end));
  const index=new Map();
  for(const row of visible){
    const key=row.day+'|'+row.start_time+'|'+row.end_time;
    if(!index.has(key))index.set(key,[]);
    index.get(key).push(row);
  }
  const teachers=staff.filter(s=>all.some(r=>String(r.teacher_id)===String(s.id))).sort((a,b)=>a.name.localeCompare(b.name));
  return {all,visible,slots,index,teachers};
}
function timetableEscape(s){return String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function timetableLesson(row,canWrite,showForm){
  const esc=timetableEscape, tag=canWrite?'button':'div';
  return '<'+tag+' class="tt-lesson tt-tone-'+timetableTone(row.subject)+'"'+(canWrite?' type="button" data-edit="'+Number(row.id)+'" aria-label="'+esc('Edit '+row.subject+', '+row.form+', '+row.day+' '+row.start_time+' to '+row.end_time)+'"':'')+'>'+
    '<span class="tt-subject">'+esc(row.subject)+'</span>'+
    (showForm?'<span class="tt-form-label">'+esc(row.form)+'</span>':'')+
    '<span class="tt-teacher">'+esc(row.teacher)+'</span>'+
    (row.room?'<span class="tt-room">'+esc(row.room)+'</span>':'')+
    '</'+tag+'>';
}
function timetableWeek(model,options={}){
  const esc=timetableEscape,today=options.today,canWrite=!!options.canWrite,showForm=options.showForm!==false;
  return '<div class="tt-grid-scroll" tabindex="0" role="region" aria-label="Weekly timetable, scroll horizontally to view all weekdays"><table class="tt-grid" aria-label="Monday to Friday lesson timetable">'+
    '<colgroup><col class="tt-time-col">'+TIMETABLE_DAYS.map(()=>'<col>').join('')+'</colgroup>'+
    '<thead><tr><th scope="col" class="tt-time">Time</th>'+TIMETABLE_DAYS.map(day=>'<th scope="col"'+(day===today?' class="tt-current-day"':'')+'><span>'+day+'</span>'+(day===today?'<small>Today</small>':'')+'</th>').join('')+'</tr></thead>'+
    '<tbody>'+model.slots.map(slot=>'<tr><th scope="row" class="tt-time"><strong>'+esc(slot.start)+'</strong><span>'+esc(slot.end)+'</span></th>'+
      TIMETABLE_DAYS.map(day=>{const lessons=model.index.get(day+'|'+slot.key)||[];return '<td'+(day===today?' class="tt-current-cell"':'')+'>'+(lessons.length?lessons.map(r=>timetableLesson(r,canWrite,showForm)).join(''):'<span class="tt-blank" aria-label="No lesson in this time range">—</span>')+'</td>'}).join('')+'</tr>').join('')+
    (model.slots.length?'':'<tr><td colspan="6" class="tt-empty">No teaching periods scheduled yet.</td></tr>')+'</tbody></table></div>';
}
function timetableDay(model,options={}){
  const esc=timetableEscape,day=options.day,canWrite=!!options.canWrite,showForm=options.showForm!==false;
  const lessons=model.visible.filter(r=>r.day===day);
  if(!lessons.length)return '<div class="tt-empty"><strong>No lessons scheduled</strong><span>'+esc(day)+' · '+esc(options.scope||'Selected filters')+'</span></div>';
  const slots=model.slots.filter(slot=>model.index.has(day+'|'+slot.key));
  return '<div class="tt-agenda" aria-label="'+esc(day)+' timetable">'+slots.map(slot=>'<div class="tt-agenda-row"><div class="tt-agenda-time"><strong>'+esc(slot.start)+'</strong><span>'+esc(slot.end)+'</span></div><div class="tt-agenda-lessons">'+model.index.get(day+'|'+slot.key).map(r=>timetableLesson(r,canWrite,showForm)).join('')+'</div></div>').join('')+'</div>';
}
async function timetablePage(){
  const version=++timetableRequest, user=currentUser, m=modules.find(x=>x.slug==='timetable');
  const [next,classesRaw,staff,subjects,defaults]=await Promise.all([api('/records/timetable'),api('/records/classes'),api('/records/staff'),api('/records/subjects'),api('/operations/defaults')]);
  if(active!=='timetable'||currentUser!==user||version!==timetableRequest)return;
  const classes=[...classesRaw].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
  currentModule=m;records=next;cache={...cache,timetable:next,classes,staff,subjects,lessonPeriods:defaults.periods};
  const initial=timetableModel(next,classes,staff);
  if(!timetablePreferences)timetablePreferences={form:classes.length===1?String(classes[0].id):'',teacher:'',query:'',view:'week',day:TIMETABLE_DAYS.includes(timetableToday())?timetableToday():'Monday'};
  const state=timetablePreferences;
  if(state.form&&!classes.some(c=>String(c.id)===state.form))state.form='';
  if(state.teacher&&!initial.teachers.some(s=>String(s.id)===state.teacher))state.teacher='';
  const option=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
  const root=document.createElement('div');root.className='tt-workspace';
  root.innerHTML='<div class="page-heading tt-heading"><div><h1>Timetable</h1><p>Weekly teaching schedule · Monday–Friday</p></div><div class="tt-heading-actions">'+
    (m.can_write?'<button class="primary" type="button" id="ttAdd">＋ Add lesson</button>':'')+
    '<button class="secondary" type="button" id="ttPrint">Print / PDF</button></div></div>'+
    '<section class="panel tt-panel"><div class="tt-controls">'+
    '<div class="tt-form-tabs" role="group" aria-label="Select form">'+(classes.length>1?'<button type="button" data-form="">All forms</button>':'')+
    classes.map(c=>'<button type="button" data-form="'+Number(c.id)+'">'+esc(c.name)+'</button>').join('')+'</div>'+
    '<div class="tt-filter-row"><label class="tt-filter">Teacher<select id="ttTeacher">'+option('','All teachers')+initial.teachers.map(t=>option(t.id,t.name)).join('')+'</select></label>'+
    '<label class="tt-filter tt-search">Search lessons<input type="search" id="ttSearch" placeholder="Subject, room or teacher" aria-label="Search lessons" value="'+esc(state.query)+'"></label>'+
    '<div class="tt-view-switch" role="group" aria-label="Timetable view"><button type="button" data-tt-view="week">Week</button><button type="button" data-tt-view="day">Day</button></div></div></div>'+
    '<div class="tt-schedule-heading"><div><h2 id="ttScope"></h2><p class="subtle" id="ttCount" aria-live="polite"></p></div><div class="tt-day-nav" id="ttDays" role="group" aria-label="Choose weekday">'+TIMETABLE_DAYS.map(d=>'<button type="button" data-tt-day="'+d+'" aria-label="'+d+'">'+d.slice(0,3)+'</button>').join('')+'</div></div>'+
    '<div id="ttNotice" class="tt-notice hidden"></div><p id="ttSwipe" class="tt-swipe subtle">Swipe sideways to see all weekdays. Switch to Day for a full-width schedule.</p><div id="ttSchedule"></div></section>';
  $('content').replaceChildren(root);
  const get=id=>root.querySelector('#'+id);
  const current=()=>root.isConnected&&active==='timetable'&&currentUser===user;
  const scopeLabel=()=>state.form?classes.find(c=>String(c.id)===state.form)?.name||'Selected form':classes.length===1?classes[0].name:'All forms';
  const names=()=>[scopeLabel(),state.teacher?initial.teachers.find(t=>String(t.id)===state.teacher)?.name:null].filter(Boolean).join(' · ');
  function render(){
    if(!current())return;
    const model=timetableModel(next,classes,staff,state);
    for(const btn of root.querySelectorAll('[data-form]')){const selected=btn.dataset.form===state.form;btn.classList.toggle('tt-selected',selected);btn.setAttribute('aria-pressed',String(selected))}
    for(const btn of root.querySelectorAll('[data-tt-view]')){const selected=btn.dataset.ttView===state.view;btn.classList.toggle('tt-selected',selected);btn.setAttribute('aria-pressed',String(selected))}
    for(const btn of root.querySelectorAll('[data-tt-day]')){const selected=btn.dataset.ttDay===state.day;btn.classList.toggle('tt-selected',selected);btn.setAttribute('aria-pressed',String(selected))}
    get('ttDays').classList.toggle('hidden',state.view!=='day');
    get('ttSwipe').classList.toggle('hidden',state.view!=='week');
    get('ttScope').textContent=names()+(state.view==='day'?' · '+state.day:'');
    const count=state.view==='day'?model.visible.filter(r=>r.day===state.day).length:model.visible.length;
    get('ttCount').textContent=count+' '+(count===1?'lesson':'lessons')+(state.view==='week'?' per week':'');
    const noMatches=!model.visible.length&&model.all.length>0&&state.view==='week';
    get('ttNotice').classList.toggle('hidden',!noMatches);
    get('ttNotice').textContent=noMatches?'No lessons match this selection.':'';
    const options={canWrite:m.can_write,showForm:!state.form&&classes.length!==1,today:timetableToday(),day:state.day,scope:names()};
    get('ttSchedule').innerHTML=state.view==='day'?timetableDay(model,options):timetableWeek(model,options);
  }
  get('ttTeacher').value=state.teacher;
  get('ttTeacher').onchange=()=>{state.teacher=get('ttTeacher').value;render()};
  get('ttSearch').oninput=()=>{state.query=get('ttSearch').value;render()};
  for(const btn of root.querySelectorAll('[data-form]'))btn.onclick=()=>{state.form=btn.dataset.form;render()};
  for(const btn of root.querySelectorAll('[data-tt-view]'))btn.onclick=()=>{state.view=btn.dataset.ttView;render()};
  for(const btn of root.querySelectorAll('[data-tt-day]'))btn.onclick=()=>{state.day=btn.dataset.ttDay;render()};
  if(m.can_write)get('ttAdd').onclick=()=>{
    const defaults={...(state.form?{class_id:Number(state.form)}:classes.length===1?{class_id:classes[0].id}:{}),
      ...(state.teacher?{teacher_id:Number(state.teacher)}:{}),...(state.view==='day'?{day:state.day}:{})};
    openEditor(null,defaults);
  };
  get('ttPrint').onclick=()=>{
    const model=timetableModel(next,classes,staff,state), print=document.createElement('div');
    print.id='ttPrintTarget';print.className=state.view==='week'?'tt-week-print':'tt-day-print';
    const options={showForm:!state.form&&classes.length!==1,day:state.day,scope:names()};
    print.innerHTML='<header class="tt-print-header">'+schoolDocumentBrand()+'<h1>'+esc(state.view==='week'?'Weekly teaching timetable':state.day+' teaching timetable')+'</h1><p>'+esc(names())+(state.query?' · Search: '+esc(state.query):'')+'</p>'+(demoMode?'<p>Demo schedule · fictional records</p>':'')+'</header>'+
      (state.view==='day'?timetableDay(model,options):timetableWeek(model,options));
    document.body.append(print);document.body.classList.add('tt-print');
    try{window.print()}finally{document.body.classList.remove('tt-print');print.remove()}
  };
  render();
}
if(typeof module!=='undefined'&&module.exports)module.exports={TIMETABLE_DAYS,timetableModel,timetableWeek,timetableDay,timetableTone};
