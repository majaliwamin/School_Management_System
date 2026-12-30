/* Master timetable: days and periods down the left, forms across the top. */
const TIMETABLE_DAYS=Object.freeze(['Monday','Tuesday','Wednesday','Thursday','Friday']);
let timetablePreferences=null,timetableRequest=0;
function resetTimetable(){timetablePreferences=null;timetableRequest++}
function timetableDayShort(day){return String(day).slice(0,3).toUpperCase()}
function timetableToday(now=new Date()){
  try{return new Intl.DateTimeFormat('en-GB',{weekday:'long',timeZone:'Africa/Blantyre'}).format(now)}catch{return new Intl.DateTimeFormat('en-GB',{weekday:'long'}).format(now)}
}
function timetableDefaultDay(now=new Date()){const day=timetableToday(now);return TIMETABLE_DAYS.includes(day)?day:'Monday'}
function timetableSort(a,b){return TIMETABLE_DAYS.indexOf(a.day)-TIMETABLE_DAYS.indexOf(b.day)||a.start_time.localeCompare(b.start_time)||a.end_time.localeCompare(b.end_time)||a.form.localeCompare(b.form,undefined,{numeric:true})||a.subject.localeCompare(b.subject)||Number(a.id)-Number(b.id)}
function timetableTone(subject){let hash=0;for(const ch of String(subject).toLowerCase())hash=(hash*31+ch.charCodeAt(0))>>>0;return hash%6}
function timetableBreak(name){return /^(?:morning |afternoon )?(?:break|recess|lunch(?: break)?|prayer(?: break)?|interval)$/i.test(String(name).trim())}
function timetableModel(raw,classes,staff,filters={},periods=[],subjects=[]){
  const classNames=new Map(classes.map(c=>[String(c.id),c.name])),teacherNames=new Map(staff.map(s=>[String(s.id),s.name])),subjectCodes=new Map(subjects.filter(s=>s.code?.trim()).map(s=>[s.name,s.code.trim()]));
  const all=raw.filter(r=>TIMETABLE_DAYS.includes(r.day)).map(r=>({...r,subjectCode:subjectCodes.get(r.subject)||r.subject,form:classNames.get(String(r.class_id))||'Form unavailable',teacher:teacherNames.get(String(r.teacher_id))||'Teacher unavailable'})).sort(timetableSort);
  const query=String(filters.query||'').trim().toLowerCase();
  const visible=all.filter(r=>(!filters.form||String(r.class_id)===String(filters.form))&&(!filters.teacher||String(r.teacher_id)===String(filters.teacher))&&(!query||[r.subject,r.subjectCode,r.form,r.teacher,r.room||'',r.day,r.start_time,r.end_time].join(' ').toLowerCase().includes(query)));
  const configured=Array.isArray(periods)&&periods.length>0,slotsByTime=new Map();
  for(const p of periods||[]){const key=p.start_time+'|'+p.end_time;slotsByTime.set(key,{key,start:p.start_time,end:p.end_time,name:p.name,kind:timetableBreak(p.name)?'break':'period'})}
  // Keep every existing custom lesson visible, even if it is outside the standard template.
  // Derive periods from recorded ranges only when no template has been saved.
  for(const r of all){const key=r.start_time+'|'+r.end_time;if(!slotsByTime.has(key))slotsByTime.set(key,{key,start:r.start_time,end:r.end_time,name:'',kind:configured?'custom':'period'});else if(slotsByTime.get(key).kind==='break')slotsByTime.set(key,{...slotsByTime.get(key),kind:'custom',name:slotsByTime.get(key).name+' (lesson)'})}
  const slots=[...slotsByTime.values()].sort((a,b)=>a.start.localeCompare(b.start)||a.end.localeCompare(b.end));
  slots.forEach((s,i)=>{if(!s.name)s.name=s.kind==='custom'?'Custom time':'Period '+(i+1)});
  const index=new Map();for(const r of visible){const key=r.day+'|'+r.start_time+'|'+r.end_time;if(!index.has(key))index.set(key,[]);index.get(key).push(r)}
  const teachers=staff.filter(s=>all.some(r=>String(r.teacher_id)===String(s.id))).sort((a,b)=>a.name.localeCompare(b.name));
  const knownForms=new Map(classes.map(c=>[String(c.id),{id:String(c.id),name:c.name}]));
  for(const r of all)if(!knownForms.has(String(r.class_id)))knownForms.set(String(r.class_id),{id:String(r.class_id),name:r.form});
  const forms=[...knownForms.values()].filter(c=>!filters.form||c.id===String(filters.form)).sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));
  return {all,visible,slots,index,teachers,forms,configured,customCount:slots.filter(s=>s.kind==='custom').length};
}
function timetableEscape(s){return String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function timetableRoomShort(room){return String(room||'').replace(/^Block\s+([A-Z])\s*[·.\-]?\s*(\d+)$/i,(_,block,n)=>block.toUpperCase()+n).replace(/^Science Lab$/i,'Sci Lab').replace(/^Agriculture Plot$/i,'Agr Plot').replace(/^Computer Lab$/i,'Comp Lab')}
function timetableLesson(row,canWrite,showForm){
  const esc=timetableEscape,tag=canWrite?'button':'div';
  return '<'+tag+' class="tt-lesson tt-tone-'+timetableTone(row.subject)+'"'+(canWrite?' type="button" data-edit="'+Number(row.id)+'" aria-label="'+esc('Edit '+row.subject+', '+row.form+', '+row.day+' '+row.start_time+' to '+row.end_time)+'"':'')+'>'+
    (showForm?'<span class="tt-form-label">'+esc(row.form)+'</span>':'')+'<span class="tt-subject" title="'+esc(row.subject)+'" aria-label="'+esc(row.subject)+'">'+esc(row.subjectCode||row.subject)+'</span><span class="tt-teacher">'+esc(row.teacher)+'</span>'+(row.room?'<span class="tt-room" title="'+esc(row.room)+'">'+esc(timetableRoomShort(row.room))+'</span>':'')+'</'+tag+'>';
}
function timetableCell(model,day,slot,form,options={}){
  const esc=timetableEscape,lessons=(model.index.get(day+'|'+slot.key)||[]).filter(r=>String(r.class_id)===form.id);
  if(lessons.length)return lessons.map(r=>timetableLesson(r,!!options.canWrite,false)).join('');
  // Do not advertise an overlapping or filtered-out lesson as a free slot.
  const occupied=model.all.some(r=>r.day===day&&String(r.class_id)===form.id&&r.start_time<slot.end&&r.end_time>slot.start);
  if(options.canWrite&&form.id&&!occupied&&!options.filtered)return '<button type="button" class="tt-cell-add" data-tt-add="'+esc(day)+'" data-class-id="'+esc(form.id)+'" data-start="'+esc(slot.start)+'" data-end="'+esc(slot.end)+'" aria-label="'+esc('Add lesson, '+form.name+', '+day+', '+slot.name+' '+slot.start+' to '+slot.end)+'"><span aria-hidden="true">+</span></button>';
  return '<span class="tt-blank" aria-label="'+(occupied?'Lesson outside current selection':'No lesson scheduled')+'">'+(occupied?'·':'')+'</span>';
}
function timetableGrid(model,days,options={}){
  const esc=timetableEscape,forms=model.forms.length?model.forms:[{id:'',name:'No forms'}];
  const daily=days.length===1,label=daily?days[0]+' lesson timetable':'Monday to Friday lesson timetable';
  return '<div class="tt-grid-scroll" tabindex="0" role="region" aria-label="'+esc(label)+' spreadsheet; scroll to see more periods"><table class="tt-grid'+(daily?' tt-daily':'')+(forms.length<=4?' tt-fit':'')+'" style="--tt-form-count:'+forms.length+'" aria-label="'+esc(label)+'">'+
    '<colgroup>'+(daily?'':'<col class="tt-day-col">')+'<col class="tt-period-col">'+forms.map(()=>'<col class="tt-form-col">').join('')+'</colgroup><thead><tr>'+(daily?'':'<th scope="col" class="tt-day-head">DAY</th>')+'<th scope="col" class="tt-period-head">PERIOD / TIME</th>'+forms.map(form=>'<th scope="col" class="tt-form-head">'+esc(form.name)+'</th>').join('')+'</tr></thead>'+
    days.map(day=>'<tbody class="tt-day-group'+(day===options.today?' tt-today-group':'')+'" aria-label="'+esc(day)+'">'+
      (model.slots.length?model.slots.map((slot,i)=>'<tr class="tt-'+slot.kind+(i===0?' tt-day-start':'')+'">'+
        (!daily&&i===0?'<th scope="rowgroup" rowspan="'+model.slots.length+'" class="tt-day-head" title="'+esc(day)+'"><span>'+esc(timetableDayShort(day))+'</span></th>':'')+
        '<th scope="row" class="tt-period-head"><strong>'+esc(slot.name)+'</strong><span>'+esc(slot.start)+'–'+esc(slot.end)+'</span></th>'+
        (slot.kind==='break'?'<td colspan="'+forms.length+'" class="tt-sheet-cell tt-break-cell"><span class="tt-break-label">'+esc(slot.name)+'</span></td>':forms.map(form=>'<td class="tt-sheet-cell" data-tt-form="'+esc(form.id)+'">'+timetableCell(model,day,slot,form,options)+'</td>').join(''))+'</tr>').join(''):
        '<tr class="tt-day-start">'+(daily?'':'<th scope="rowgroup" class="tt-day-head" title="'+esc(day)+'"><span>'+esc(timetableDayShort(day))+'</span></th>')+'<th scope="row" class="tt-period-head">—</th><td class="tt-empty-cell" colspan="'+forms.length+'">No periods defined</td></tr>')+'</tbody>').join('')+'</table></div>';
}
function timetableWeek(model,options={}){return timetableGrid(model,TIMETABLE_DAYS,options)}
function timetableDay(model,options={}){return timetableGrid(model,[options.day],options)}
async function timetablePage(){
  const version=++timetableRequest,user=currentUser,m=modules.find(x=>x.slug==='timetable');
  const [next,classesRaw,staff,subjects,defaults]=await Promise.all([api('/records/timetable'),api('/records/classes'),api('/records/staff'),api('/records/subjects'),api('/operations/defaults')]);
  if(active!=='timetable'||currentUser!==user||version!==timetableRequest)return;
  const classes=[...classesRaw].sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}));let periods=defaults.periods||[];
  currentModule=m;records=next;cache={...cache,timetable:next,classes,staff,subjects,lessonPeriods:periods.filter(p=>!timetableBreak(p.name))};
  const initial=timetableModel(next,classes,staff,{},periods,subjects);
  if(!timetablePreferences)timetablePreferences={form:classes.length===1?String(classes[0].id):'',teacher:'',query:'',view:'day',day:timetableDefaultDay()};
  const state=timetablePreferences;
  if(state.form&&!classes.some(c=>String(c.id)===state.form))state.form='';
  if(state.teacher&&!initial.teachers.some(s=>String(s.id)===state.teacher))state.teacher='';
  const option=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
  const root=document.createElement('div');root.className='tt-workspace';
  root.innerHTML='<header class="tt-sheet-toolbar"><div class="tt-sheet-title"><h1 id="ttScope"></h1><span id="ttSheetMeta" class="tt-sheet-meta"></span></div><button type="button" class="secondary tt-options-button" id="ttOptions" aria-haspopup="dialog" aria-label="Timetable options"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/><circle cx="8" cy="7" r="2" fill="white"/><circle cx="16" cy="12" r="2" fill="white"/><circle cx="10" cy="17" r="2" fill="white"/></svg> Options</button></header>'+
    '<nav class="tt-day-nav" aria-label="Timetable weekdays">'+TIMETABLE_DAYS.map(d=>'<button type="button" data-tt-day="'+esc(d)+'" aria-label="'+esc(d)+'" aria-pressed="false">'+timetableDayShort(d)+'</button>').join('')+'<button type="button" data-tt-day="week" aria-label="Full week" aria-pressed="false">WEEK</button></nav>'+
    '<section class="tt-sheet" aria-label="Timetable"><div id="ttSchedule"></div><div class="tt-sheet-footer"><span id="ttCount" aria-live="polite"></span><span class="tt-scroll-hint">Scroll for periods</span></div></section>'+
    '<dialog class="tt-side-drawer" id="ttDrawer" aria-labelledby="ttDrawerTitle"><div class="tt-drawer-header"><h2 id="ttDrawerTitle">Timetable options</h2><button class="icon-btn" type="button" id="ttClose" aria-label="Close timetable options">×</button></div><div class="tt-drawer-body">'+
    '<section class="tt-drawer-section"><label>Form<select id="ttForm">'+(classes.length>1?option('','All forms'):'')+classes.map(c=>option(c.id,c.name)).join('')+'</select></label><label>Teacher<select id="ttTeacher">'+option('','All teachers')+initial.teachers.map(t=>option(t.id,t.name)).join('')+'</select></label><label>Search<input type="search" id="ttSearch" placeholder="Subject, room or teacher"></label><label>View<select id="ttView">'+option('week','Weekly spreadsheet')+option('day','Single day')+'</select></label><label id="ttDayLabel">Day<select id="ttDay">'+TIMETABLE_DAYS.map(d=>option(d,timetableDayShort(d))).join('')+'</select></label><button type="button" class="secondary" id="ttClear">Reset filters</button></section>'+
    '<section class="tt-drawer-section">'+(m.can_write?'<button class="primary" type="button" id="ttAdd">＋ Add lesson</button>':'')+'<button class="secondary" type="button" id="ttPrint">Print / PDF</button></section>'+
    (m.can_write?'<details class="tt-period-settings"><summary>Define school periods</summary><p class="subtle">Set period names and times. Existing lessons keep their recorded times; unmatched times appear as custom rows. Use names Break or Lunch for non-teaching intervals.</p><form id="ttPeriodForm"><div id="ttPeriodRows"></div><div class="tt-period-actions"><button class="secondary" id="ttPeriodAdd" type="button">＋ Add period</button><button class="primary" type="submit">Save periods</button></div><p class="error" role="alert" id="ttPeriodError"></p></form></details>':'')+'</div></dialog>';
  $('content').replaceChildren(root);
  const get=id=>root.querySelector('#'+id),current=()=>root.isConnected&&active==='timetable'&&currentUser===user;
  const scopeLabel=()=>state.form?classes.find(c=>String(c.id)===state.form)?.name||'Selected form':classes.length===1?classes[0].name:'All forms';
  const names=()=>[scopeLabel(),state.teacher?initial.teachers.find(t=>String(t.id)===state.teacher)?.name:null].filter(Boolean).join(' · ');
  const model=()=>timetableModel(next,classes,staff,state,periods,subjects);
  const displayOptions=(printing=false)=>({canWrite:!printing&&m.can_write,showForm:!state.form&&classes.length!==1,today:printing?null:timetableToday(),day:state.day,form:state.form,filtered:!!(state.teacher||state.query)});
  function render(resetScroll=false){if(!current())return;const data=model(),o=displayOptions(),schedule=get('ttSchedule'),previous=schedule.querySelector('.tt-grid-scroll');const left=resetScroll?0:previous?.scrollLeft||0,top=resetScroll?0:previous?.scrollTop||0;
    get('ttScope').textContent=names()+(state.view==='day'?' · '+timetableDayShort(state.day):' · Weekly timetable');
    get('ttSheetMeta').textContent=[defaults.active_term?.name,defaults.active_year?.name,data.configured?'':'Periods from recorded lessons',data.customCount?data.customCount+' custom '+(data.customCount===1?'time':'times'):''].filter(Boolean).join(' · ');
    const count=state.view==='day'?data.visible.filter(r=>r.day===state.day).length:data.visible.length;
    get('ttCount').textContent=count+' lessons · '+data.slots.filter(s=>s.kind!=='break').length+' periods'+(count?'':' · No lessons scheduled');
    root.querySelectorAll('[data-tt-day]').forEach(btn=>{const d=btn.dataset.ttDay;btn.setAttribute('aria-pressed',String(state.view==='week'?d==='week':d===state.day));if(d===timetableToday())btn.setAttribute('aria-current','date');else btn.removeAttribute('aria-current')});
    get('ttDayLabel').classList.toggle('hidden',state.view!=='day');
    schedule.innerHTML=state.view==='day'?timetableDay(data,o):timetableWeek(data,o);
    const scroll=schedule.querySelector('.tt-grid-scroll');scroll.scrollLeft=left;scroll.scrollTop=top;
  }
  function sync(resetScroll=false){get('ttForm').value=state.form||((classes.length===1)?String(classes[0].id):'');get('ttTeacher').value=state.teacher;get('ttSearch').value=state.query;get('ttView').value=state.view;get('ttDay').value=state.day;render(resetScroll)}
  get('ttOptions').onclick=()=>get('ttDrawer').showModal();
  get('ttClose').onclick=()=>get('ttDrawer').close();
  for(const [id,key] of [['ttForm','form'],['ttTeacher','teacher'],['ttView','view'],['ttDay','day']])get(id).onchange=()=>{state[key]=get(id).value;render(key==='view'||key==='day')};
  root.querySelector('.tt-day-nav').onclick=e=>{const btn=e.target.closest('[data-tt-day]');if(!btn)return;const d=btn.dataset.ttDay;state.view=d==='week'?'week':'day';if(d!=='week')state.day=d;sync(true)};
  get('ttSearch').oninput=()=>{state.query=get('ttSearch').value;render()};
  get('ttClear').onclick=()=>{state.form=classes.length===1?String(classes[0].id):'';state.teacher='';state.query='';state.view='day';state.day=timetableDefaultDay();sync(true)};
  function addLesson(cell={}){get('ttDrawer').close();openEditor(null,{...(state.form?{class_id:Number(state.form)}:classes.length===1?{class_id:classes[0].id}:{}),...(state.teacher?{teacher_id:Number(state.teacher)}:{}),...(state.view==='day'?{day:state.day}:{}),...cell})}
  if(m.can_write){
    get('ttAdd').onclick=()=>addLesson();
    get('ttSchedule').onclick=e=>{const btn=e.target.closest('[data-tt-add]');if(btn)addLesson({class_id:Number(btn.dataset.classId),day:btn.dataset.ttAdd,start_time:btn.dataset.start,end_time:btn.dataset.end})};
    const list=get('ttPeriodRows');
    function periodRow(p={}){if(list.children.length>=30)return;const row=document.createElement('div');row.className='tt-period-edit';row.innerHTML='<label>Name<input name="name" maxlength="60" required value="'+esc(p.name||'')+'"></label><label>Start<input name="start_time" type="time" required value="'+esc(p.start_time||'')+'"></label><label>End<input name="end_time" type="time" required value="'+esc(p.end_time||'')+'"></label><button type="button" class="row-btn delete" aria-label="Remove period">×</button>';row.querySelector('button').onclick=()=>row.remove();list.append(row)}
    periods.forEach(periodRow);get('ttPeriodAdd').onclick=()=>periodRow();
    get('ttPeriodForm').onsubmit=async e=>{e.preventDefault();const error=get('ttPeriodError'),btn=e.target.querySelector('[type=submit]');error.textContent='';btn.disabled=true;try{const payload=[...list.children].map(row=>Object.fromEntries([...row.querySelectorAll('input')].map(i=>[i.name,i.value])));const saved=await api('/operations/periods',{method:'PUT',body:JSON.stringify({periods:payload})});if(!current())return;periods=saved;cache.lessonPeriods=periods.filter(p=>!timetableBreak(p.name));render();toast('School periods saved');get('ttDrawer').close()}catch(err){error.textContent=err.message}finally{btn.disabled=false}};
  }
  get('ttPrint').onclick=()=>{get('ttDrawer').close();const data=model(),print=document.createElement('div');print.id='ttPrintTarget';print.className=state.view==='week'?'tt-week-print':'tt-day-print';print.innerHTML='<header class="tt-print-header">'+schoolDocumentBrand()+'<h1>'+esc(names())+' · '+esc(state.view==='week'?'Weekly timetable':state.day)+'</h1>'+(state.query?'<p>Search: '+esc(state.query)+'</p>':'')+(demoMode?'<p>Demo schedule · fictional records</p>':'')+'</header>'+(state.view==='week'?timetableWeek(data,displayOptions(true)):timetableDay(data,displayOptions(true)));document.body.append(print);document.body.classList.add('tt-print');try{window.print()}finally{document.body.classList.remove('tt-print');print.remove()}};
  sync();
}
if(typeof module!=='undefined'&&module.exports)module.exports={TIMETABLE_DAYS,timetableModel,timetableWeek,timetableDay,timetableTone,timetableBreak,timetableDayShort,timetableToday,timetableDefaultDay,timetableRoomShort};
