const $ = (id) => document.getElementById(id);
const iconPaths={dashboard:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',students:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M17 15a4 4 0 0 1 5 4v2M16 3a4 4 0 0 1 0 8',class:'M3 4h18v16H3zM8 8h8M8 12h8M8 16h4',staff:'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M3 21v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2M18 8h4M20 6v4M18 15h4',attendance:'M5 3h14v18H5zM9 3v3h6V3M8 13l3 3 5-6',fees:'M3 5h18v14H3zM3 9h18M7 15h4',exams:'M5 3h10l4 4v14H5zM15 3v5h4M8 12h8M8 16h8',timetable:'M3 6h18v15H3zM7 3v6M17 3v6M3 11h18M7 15h2M13 15h2M17 15h2'};
const icon=(type)=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+(iconPaths[type]||iconPaths.class)+'"/></svg>';
const esc=(s)=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const localDate=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
const money=n=>'MWK '+Number(n).toLocaleString('en-MW',{maximumFractionDigits:2});
// Some embedded browsers disable sessionStorage. Authentication still works
// for the lifetime of the open page, without using a less secure fallback.
const readSession=()=>{try{return sessionStorage.getItem('sms_token')}catch{return null}};
const writeSession=value=>{try{if(value)sessionStorage.setItem('sms_token',value);else sessionStorage.removeItem('sms_token')}catch{}};
let connectionReady=false,connecting=false;
let token=readSession(), modules=[], active='dashboard', cache={}, records=[], editId=null, currentModule=null, currentUser=null, demoMode=false;
const SCHOOL_LOGO_URL='/assets/school-logo.png?v=0.5.2';
let schoolProfile={name:'Abubaker Tayob Girls Islamic Education Center',location:'Salima, Malawi',logo_url:SCHOOL_LOGO_URL};
function applySchoolProfile(profile){if(!profile?.name)return;schoolProfile=profile;document.title=profile.name+' | School Management System';for(const el of document.querySelectorAll('[data-school-name]'))el.textContent=profile.name;for(const el of document.querySelectorAll('[data-school-location]'))el.textContent=profile.location;}
// Reuse the same cached, owner-supplied crest on every printable school document.
function schoolDocumentBrand(profile=schoolProfile){
  return '<div class="school-document-brand"><img class="school-logo school-logo-document" src="'+esc(profile?.logo_url||SCHOOL_LOGO_URL)+'" alt="School crest" width="76" height="76"><div><div class="report-school-name">'+esc(profile?.name||schoolProfile.name)+'</div><p class="subtle">'+esc(profile?.location||schoolProfile.location)+'</p></div></div>';
}
const academicViews=[
  {slug:'generator',label:'Timetable generator',icon:'timetable',allowed:()=>['admin','headteacher'].includes(currentUser?.role)},
  {slug:'transcripts',label:'Transcripts',icon:'exams',allowed:()=>modules.some(m=>m.slug==='exams')},
  {slug:'reconciliation',label:'Bank reconciliation',icon:'fees',allowed:()=>['admin','bursar'].includes(currentUser?.role)},
  {slug:'school_services',label:'School services',icon:'class',allowed:()=>modules.some(m=>serviceModules.includes(m.slug))},
  {slug:'workload',label:'Teaching workload',icon:'staff',allowed:()=>['admin','headteacher'].includes(currentUser?.role)},
  {slug:'performance',label:'Performance analytics',icon:'exams',allowed:()=>['admin','headteacher'].includes(currentUser?.role)},
  {slug:'class_register',label:'Class register',icon:'attendance',allowed:()=>modules.some(m=>m.slug==='attendance'&&m.can_write)},
  {slug:'report_cards',label:'Report cards',icon:'exams',allowed:()=>modules.some(m=>m.slug==='exams')},
  {slug:'formal_exams',label:'Examinations & results',icon:'exams',allowed:()=>modules.some(m=>m.slug==='exams')},
  {slug:'school_settings',label:'School settings',icon:'class',allowed:()=>['admin','headteacher'].includes(currentUser?.role)},
  {slug:'audit_history',label:'Audit history',icon:'attendance',allowed:()=>currentUser?.role==='admin'},
  {slug:'recovery',label:'Backups & recovery',icon:'dashboard',allowed:()=>currentUser?.role==='admin'}
];
const serviceModules=['teacher_assignments','substitutions','learner_events','dormitories','boarding','boarding_roll','leave_register','visitors','school_events','notices','learning_tasks','assignment_submissions','library_copies','library_loans','assets','budget_lines','payroll_plans','admissions','staff_attendance','discipline','exam_preparation','bank_entries','payroll_disbursements','guardian_contacts','notification_queue'];
const navModules=()=>[...modules,...academicViews.filter(m=>m.allowed())];
const roles={admin:'Administrator',headteacher:'Headteacher',teacher:'Teacher',bursar:'Bursar',student:'Student',parent:'Parent / guardian'};
function selectPortal(role, fillUsername=true){
  const individual=demoMode&&role==='individual';
  if(!roles[role]&&!individual)return;
  const form=$('loginForm');form.elements.portal.value=role;
  const namedAccount=!demoMode||individual;
  $('usernameRow').classList.toggle('hidden',!namedAccount);
  form.elements.username.required=namedAccount;
  if(demoMode&&fillUsername)form.elements.username.value=individual?'':role;
  $('loginError').textContent='';
}
$('portalChoices').onchange=e=>selectPortal(e.target.value);
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
$('togglePassword').onclick=()=>{const input=$('loginPassword'),show=input.type==='password';input.type=show?'text':'password';$('togglePassword').textContent=show?'Hide':'Show';$('togglePassword').setAttribute('aria-label',show?'Hide password':'Show password')};
function closeRegistration(){ if(!$('registrationSubmit').disabled)$('registrationDialog').close(); }
$('openRegistration').onclick=()=>{
  if(!connectionReady)return;
  $('registrationForm').reset();
  $('registrationError').textContent='';
  $('registrationForm').classList.remove('hidden');
  $('registrationSuccess').classList.add('hidden');
  $('registrationNote').textContent='Request access as a teacher, student or parent / guardian. The school administrator must verify and activate your account before you can sign in.'+(demoMode?' Use a fictional username while the school portal is being tested.':'');
  $('registrationDialog').showModal();
};
$('closeRegistration').onclick=$('backToLogin').onclick=$('registrationDone').onclick=closeRegistration;
$('registrationDialog').oncancel=e=>{if($('registrationSubmit').disabled)e.preventDefault();};
$('registrationDialog').onclose=()=>{$('registrationForm').reset();$('registrationError').textContent='';};
$('registrationForm').onsubmit=async e=>{
  e.preventDefault();
  const form=e.target,body=Object.fromEntries(new FormData(form)),button=$('registrationSubmit');
  $('registrationError').textContent='';
  if(body.password!==body.confirm_password){$('registrationError').textContent='Passwords do not match.';return;}
  delete body.confirm_password;body.username=body.username.trim().toLowerCase();button.disabled=true;
  try{
    const result=await api('/auth/register',{method:'POST',body:JSON.stringify(body)});
    if(!$('registrationDialog').open)return;
    form.reset();form.classList.add('hidden');$('registrationMessage').textContent=result.message+' Your requested username: '+body.username+'.';
    $('registrationSuccess').classList.remove('hidden');$('registrationDone').focus();
  }catch(err){$('registrationError').textContent=err.message}
  finally{button.disabled=false;}
};


async function api(path, opts={}){
  const requestToken=token;
  const controller=typeof AbortController==='function'?new AbortController():null;
  let timer;
  try{
    const request=fetch('/api'+path,{...opts,...(controller?{signal:controller.signal}:{}),headers:{'Content-Type':'application/json',...(token?{'Authorization':'Bearer '+token}:{}),...(opts.headers||{})}});
    const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>{if(controller)controller.abort();reject(new Error('The server is taking too long to respond. Please try again.'));},35000)});
    const res=await Promise.race([request,deadline]);
    let data;
    try{data=await Promise.race([res.json(),deadline])}catch(err){if(res.ok)throw new Error('The server returned an unexpected response. Please try again.');}
    if(requestToken!==token)throw new Error('Session changed');
    if(!res.ok){
      if(res.status===401&&path!='/auth/login')signOutLocal();
      throw new Error(typeof data?.detail==='string'?data.detail:res.status>=500?'The server is starting or temporarily unavailable. Please try again.':'Request could not be completed.');
    }
    return data;
  }catch(err){if(err.name==='AbortError'||err instanceof TypeError)throw new Error('Could not connect to the school server. Check your connection and try again.');throw err}
  finally{clearTimeout(timer)}
}
function signOutLocal(){if(typeof resetTimetable==='function')resetTimetable();token=null;currentUser=null;modules=[];cache={};records=[];currentModule=null;editId=null;writeSession(null);$('editor').close?.();$('passwordDialog').close?.();$('productionDialog').close?.();$('content').replaceChildren();$('navigation').replaceChildren();$('formFields').replaceChildren();$('passwordForm').reset();$('loginForm').reset();$('loginPassword').type='password';$('togglePassword').textContent='Show';$('togglePassword').setAttribute('aria-label','Show password');selectPortal('admin');closeNav();$('shell').classList.add('hidden');$('login').classList.remove('hidden');}
function toast(msg){$('toast').textContent=msg;$('toast').classList.remove('hidden');clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').classList.add('hidden'),3500)}
function closeNav(){$('sidebar').classList.remove('open');$('overlay').classList.add('hidden')}
$('menuToggle').onclick=()=>{$('sidebar').classList.add('open');$('overlay').classList.remove('hidden')};$('closeNav').onclick=closeNav;$('overlay').onclick=closeNav;
$('logout').onclick=async()=>{try{await api('/auth/logout',{method:'POST'})}finally{signOutLocal()}};
$('loginForm').onsubmit=async e=>{e.preventDefault();if(!connectionReady||connecting)return;$('loginError').textContent='';const btn=e.target.querySelector('button[type=submit]');btn.disabled=true;try{const credentials=Object.fromEntries(new FormData(e.target));if(demoMode&&roles[credentials.portal])credentials.username=credentials.portal;if(demoMode&&credentials.portal==='individual')delete credentials.portal;const data=await api('/auth/login',{method:'POST',body:JSON.stringify(credentials)});token=data.token;writeSession(token);await boot(data.user)}catch(err){$('loginError').textContent=err.message}finally{btn.disabled=!connectionReady}};
async function boot(user){currentUser=user;cache={};records=[];$('roleLabel').textContent=roles[user.role]||user.role;$('profileAvatar').textContent=$('topAvatar').textContent=user.username[0].toUpperCase();modules=await api('/modules');$('username').textContent=user.username;$('login').classList.add('hidden');$('shell').classList.remove('hidden');$('currentDate').textContent=new Date().toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});const order=['students','classes','staff','terms','subjects','class_register','attendance','fees','exams','formal_exams','report_cards','transcripts','timetable','school_services','workload','performance','accounts','school_settings','audit_history','recovery'];$('navigation').innerHTML=[{slug:'dashboard',label:'Overview',icon:'dashboard'},...order.map(s=>navModules().find(m=>m.slug===s)).filter(Boolean)].map(m=>'<button class="nav-item" data-nav="'+m.slug+'">'+icon(m.icon)+esc(m.label)+'</button>').join('');await go('dashboard')}
$('navigation').onclick=e=>{const btn=e.target.closest('[data-nav]');if(btn)go(btn.dataset.nav)};
async function go(slug){if(slug!=='dashboard'&&!navModules().some(m=>m.slug===slug))return;if(slug==='timetable'&&active!=='timetable'&&typeof resetTimetable==='function')resetTimetable();active=slug;currentModule=null;closeNav();document.querySelectorAll('[data-nav]').forEach(x=>x.classList.toggle('active',x.dataset.nav===slug));$('breadcrumb').textContent=slug==='dashboard'?'Overview':navModules().find(m=>m.slug===slug).label;$('content').innerHTML='<div class="empty">Loading…</div>';try{if(slug==='dashboard')await dashboard();else if(slug==='class_register')await academicPage('register');else if(slug==='report_cards')await academicPage('report');else if(slug==='formal_exams')await examinationPage();else if(slug==='fees')await financePage();else if(slug==='timetable')await timetablePage();else if(slug==='school_settings')await schoolSettingsPage();else if(slug==='audit_history')await auditHistoryPage();else if(slug==='recovery')await recoveryPage();else if(slug==='school_services')servicePage();else if(slug==='workload')await workloadPage();else if(slug==='performance')await performancePage();else if(slug==='generator')await generatorPage();else if(slug==='transcripts')await transcriptPage();else if(slug==='reconciliation')await bankPage();else await loadModule(slug)}catch(err){if(active===slug&&currentUser)$('content').innerHTML='<div class="panel empty">'+esc(err.message)+'</div>'}}
$('content').onclick=e=>{const action=e.target.closest('[data-production]');if(action){productionAction(action.dataset.production,Number(action.dataset.id));return;}const goto=e.target.closest('[data-go]');if(goto)go(goto.dataset.go);const add=e.target.closest('[data-add]');if(add)openEditor();const edit=e.target.closest('[data-edit]');if(edit)openEditor(Number(edit.dataset.edit));const del=e.target.closest('[data-delete]');if(del)removeRecord(Number(del.dataset.delete));}
function stat(label,value,sub,type){return '<div class="stat"><div class="stat-top">'+esc(label)+'<div class="stat-icon">'+icon(type)+'</div></div><div class="stat-value">'+esc(value)+'</div><div class="stat-sub">'+esc(sub)+'</div></div>'}
async function dashboard(){
const d=await api('/dashboard');if(active!=='dashboard'||!currentUser)return;
const scoped=['teacher','student','parent'].includes(d.role), studentView=['student','parent'].includes(d.role);
const cards=[];
if('students' in d)cards.push(stat(studentView?'Linked learners':'Active students',d.students,scoped?'Within your assigned scope':'Currently enrolled','students'));
if('staff' in d)cards.push(stat('Active staff',d.staff,'School personnel','staff'));
if('classes' in d)cards.push(stat(scoped?'Assigned forms':'Forms',d.classes,'Class groups','class'));
if('attendance_today' in d)cards.push(stat('Attendance today',d.attendance_today===null?'—':d.attendance_today+'%',d.attendance_marked+' records marked','attendance'));
if(d.role==='bursar'&&d.fees)cards.push(stat('Collected fees',money(d.fees.paid),'All recorded terms','fees'),stat('Outstanding',money(d.fees.due-d.fees.paid),'All recorded terms','fees'));
const panels=[];
if(d.attendance_history){const history=d.attendance_history.map(x=>({date:x.date,rate:Math.round(x.attended/x.total*100)}));panels.push('<section class="panel"><div class="panel-heading"><div><h2>Attendance trend</h2><p class="subtle">Latest recorded school days</p></div><button class="text-link" data-go="attendance">View records →</button></div>'+
(history.length?'<div class="chart"><div class="chart-axis"><span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0%</span></div><div class="plot">'+history.map(x=>'<div class="bar-group"><div class="bar-track"><div class="bar" style="height:'+x.rate+'%" title="'+esc(x.date)+' · '+x.rate+'%" aria-label="'+esc(x.date)+' '+x.rate+'%"></div></div><div class="bar-label">'+new Date(x.date+'T00:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short'})+'</div></div>').join('')+'</div></div>':'<div class="empty">No attendance recorded yet.</div>')+'</section>');}
if(d.fees){const pct=d.fees.due?Math.round(d.fees.paid/d.fees.due*100):0;panels.push('<section class="panel"><div class="panel-heading"><div><h2>'+(studentView?'My fees':'Fee collection')+'</h2><p class="subtle">All recorded terms</p></div><button class="text-link" data-go="fees">View fees →</button></div><div class="fee-visual"><div class="ring" style="--pct:'+pct+'%"><div class="ring-inner"><b>'+pct+'%</b><small>Paid</small></div></div><div class="fee-legend"><div><div class="legend-label"><i class="dot"></i>Paid</div><div class="legend-value">'+money(d.fees.paid)+'</div></div><div><div class="legend-label"><i class="dot gray"></i>Outstanding</div><div class="legend-value">'+money(d.fees.due-d.fees.paid)+'</div></div></div></div><div class="panel-foot"><span>Total billed</span><b>'+money(d.fees.due)+'</b></div></section>');}
if(d.lessons)panels.push('<section class="panel"><div class="panel-heading"><h2>Today’s timetable</h2><button class="text-link" data-go="timetable">Full timetable →</button></div>'+(d.lessons.length?d.lessons.map(l=>'<div class="lesson"><div class="lesson-time">'+esc(l.start_time)+'<small>'+esc(l.end_time)+'</small></div><div class="lesson-subject">'+esc(l.subject)+'<small>'+esc(l.teacher_name)+' · '+esc(l.room)+'</small></div><span class="pill">'+esc(l.class_name)+'</span></div>').join(''):'<div class="empty small">No lessons scheduled today.</div>')+'</section>');
if(d.class_sizes)panels.push('<section class="panel"><div class="panel-heading"><h2>Form enrolment</h2><button class="text-link" data-go="classes">View forms →</button></div>'+(d.class_sizes.length?d.class_sizes.map(c=>'<div class="class-progress"><div class="class-label"><b>'+esc(c.name)+'</b><span>'+c.students+' / '+c.capacity+'</span></div><div class="progress"><span style="width:'+Math.min(100,c.students/c.capacity*100)+'%"></span></div></div>').join(''):'<div class="empty small">No forms yet.</div>')+'</section>');
const title=scoped?(d.role==='teacher'?'Class overview':'Learner overview'):d.role==='bursar'?'Finance overview':'School overview';
const writable=modules.find(m=>m.slug==='students'&&m.can_write)||modules.find(m=>m.can_write);
$('content').innerHTML='<div class="page-heading"><div><h1>'+title+'</h1><p>'+esc(roles[d.role])+' · '+(scoped?'Assigned records only':'School workspace')+'</p></div>'+(writable?'<button class="primary" data-go="'+writable.slug+'">Open '+esc(writable.label)+'</button>':'')+'</div><div class="stats">'+cards.join('')+'</div><div class="dashboard-grid">'+panels.join('')+'</div>';
}
const descriptions={admissions:'Review applications, verify applicant details and record decisions before enrolling approved learners.',teacher_assignments:'Set target teaching periods by teacher, subject, form and term.',substitutions:'Assign dated cover against the existing timetable. The base weekly schedule is unchanged.',learner_events:'Maintain a learner history and follow-up record. Enrolment status is maintained in Students.',dormitories:'Configure dormitories and available beds.',boarding:'Allocate learners to beds and end allocations when they leave.',boarding_roll:'Record morning or evening boarding attendance.',leave_register:'Record and track approved leave and return dates.',visitors:'Record visits and arrival/departure times.',school_events:'Manage dates, examinations, meetings and holidays.',notices:'Publish school or form notices inside the app.',learning_tasks:'Share classroom notes, instructions and assignment due dates.',assignment_submissions:'Submit or review short written responses for assigned classroom tasks.',library_copies:'Catalogue individual book copies by accession number.',library_loans:'Issue book copies and record their return dates.',assets:'Track equipment, quantities, condition and location.',budget_lines:'Record planned amounts; these do not post expenses.',payroll_plans:'Record gross pay and deductions for planning only; no money is transferred.',terms:'Configure non-overlapping term dates for academic reports.',subjects:'Manage the subjects available for assessments and lessons.',students:'Manage admissions, guardians and enrolment status.',classes:'Organize Forms 1–4, rooms and capacity.',staff:'Manage school personnel and departments.',attendance:'Record and review daily learner attendance.',fees:'Track term fees, collected amounts and balances.',exams:'Record assessment scores and maximum marks.',timetable:'Schedule lessons by class, teacher and room.',accounts:'Verify pending registrations before selecting Active. Assign the appropriate class or linked learner; use Inactive to reject access.'};
function relationLabel(slug,id){const row=(cache[slug]||[]).find(r=>r.id===Number(id));if(!row)return '—';return row.first_name?row.first_name+' '+row.last_name+' · '+(row.admission_no||row.application_no||''):row.name?row.name+(row.academic_year?' · '+row.academic_year:row.accession?' · '+row.accession:''):row.month?row.month+' · '+(cache.staff?.find(s=>s.id===row.staff_id)?.name||'#'+row.staff_id):row.phone?row.phone+' · '+row.channel:row.subject?row.day+' · '+row.start_time+'–'+row.end_time+' · '+row.subject+' · '+relationLabel('classes',row.class_id):'#'+row.id;}
function display(f,val){if(f.kind==='multirelation')return (val||[]).map(id=>relationLabel(f.relation,id)).join(', ')||'—';if(f.relation)return relationLabel(f.relation,val);if(f.key.startsWith('amount_')||['amount','planned','gross','deductions'].includes(f.key))return money(val);return val??'—'}
function cell(f,val){const v=display(f,val);if(f.key==='status')return '<span class="pill '+(['Absent','Inactive'].includes(v)?'red':(['Late','Excused','Transferred','Pending approval'].includes(v)?'warn':''))+'">'+esc(v)+'</span>';return esc(v)}
async function loadModule(slug){
 const m=modules.find(m=>m.slug===slug);const next=await api('/records/'+slug);
 const related={};await Promise.all([...new Set([...m.fields.map(f=>f.relation||f.choices_from).filter(Boolean),...(slug==='substitutions'?['classes']:[])])].map(async r=>{related[r]=await api('/records/'+r)}));
 if(active!==slug||!currentUser)return;currentModule=m;records=next;cache={...cache,...related,[slug]:records};
 const visible=tableFields(m);
 $('content').innerHTML=(serviceModules.includes(slug)?'<button class="secondary service-back" data-go="school_services">‹ School services</button>':'')+'<div class="page-heading"><div><h1>'+esc(m.label)+'</h1><p>'+esc(m.can_write?(descriptions[slug]||'Manage records.'):'View records within your permitted scope.')+'</p></div>'+(slug==='admissions'?'<a class="secondary" href="/admissions.html" target="_blank" rel="noopener">Application form</a>':'')+(m.can_write?'<button class="primary" data-add>＋ Add '+esc(m.singular)+'</button>':'<span class="pill">Read only</span>')+'</div><section class="panel table-panel"><div class="toolbar"><input id="search" class="search" type="search" placeholder="Search '+esc(m.label.toLowerCase())+'..." aria-label="Search records"><span class="subtle" id="recordCount"></span></div><div class="table-scroll"><table class="records"><thead><tr>'+visible.map(f=>'<th>'+esc(f.label)+'</th>').join('')+(slug==='fees'?'<th>Balance (MWK)</th>':'')+(slug==='exams'?'<th>Percentage</th>':'')+(m.can_write?'<th>Actions</th>':'')+'</tr></thead><tbody id="recordRows"></tbody></table></div></section>'; $('search').oninput=renderRows;renderRows();
}
function tableFields(m){return m.fields.filter(f=>!f.sensitive&&(m.slug!=='admissions'||['application_no','first_name','last_name','class_id','academic_year','guardian','status'].includes(f.key)))}
function renderRows(){let query=$('search').value.toLowerCase(), visible=tableFields(currentModule);let filtered=records.filter(r=>visible.some(f=>String(display(f,r[f.key])).toLowerCase().includes(query)));$('recordCount').textContent=filtered.length+' of '+records.length+' records';$('recordRows').innerHTML=filtered.map(r=>'<tr>'+visible.map(f=>'<td>'+cell(f,r[f.key])+'</td>').join('')+(active==='fees'?'<td>'+esc(money(r.amount_due-r.amount_paid))+'</td>':'')+(active==='exams'?'<td>'+Math.round(r.score/r.max_score*100)+'%</td>':'')+(currentModule.can_write?'<td><div class="actions"><button class="row-btn" data-edit="'+r.id+'">Edit</button>'+(active==='admissions'&&r.status==='Approved'?'<button class="row-btn" data-production="enroll" data-id="'+r.id+'">Enroll</button>':'')+(active==='accounts'&&r.role!=='admin'&&r.status==='Active'?'<button class="row-btn" data-production="issue" data-id="'+r.id+'">Recovery code</button>':'')+(active==='payroll_disbursements'?'<button class="row-btn" data-production="payslip" data-id="'+r.id+'">Payslip</button>':'')+(active==='notification_queue'&&r.status==='Draft'?'<button class="row-btn" data-production="message" data-id="'+r.id+'">Prepare message</button>':'')+(currentModule.can_delete?'<button class="row-btn delete" data-delete="'+r.id+'">Delete</button>':'')+'</div></td>':'')+'</tr>').join('')||'<tr><td colspan="'+(visible.length+2)+'" class="empty">No matching records.</td></tr>'}
function closeEditor(){$('editor').close();$('recordForm').reset();$('formFields').replaceChildren()};$('closeEditor').onclick=closeEditor;$('cancelEditor').onclick=closeEditor;
function openEditor(id=null,defaults={}){if(!currentModule?.can_write)return;editId=id;let r=records.find(x=>x.id===id)||defaults;const deleteLesson=$('deleteLesson');if(deleteLesson){deleteLesson.classList.toggle('hidden',active!=='timetable'||!id||!currentModule.can_delete);deleteLesson.onclick=()=>removeRecord(id);}$('dialogTitle').textContent=(id?'Edit ':'Add ')+currentModule.singular;$('formError').textContent='';$('formFields').innerHTML='';
for(const f of currentModule.fields){const lab=document.createElement('label');lab.textContent=f.label+(f.required?' *':'');let input;if(f.kind==='select'||f.kind==='relation'||f.kind==='multirelation'||f.choices_from){input=document.createElement('select');if(f.kind==='multirelation'){input.multiple=true;input.size=5}else input.add(new Option('Select…',''));let options=f.choices_from?(cache[f.choices_from]||[]).filter(x=>x.status==='Active'||x.name===r[f.key]).map(x=>[x.name,x.name]):f.relation?(cache[f.relation]||[]).map(x=>[String(x.id),relationLabel(f.relation,x.id)]):f.options.map(x=>[x,x]);for(const [value,text] of options){if(active==='accounts'&&f.key==='status'&&value==='Pending approval'&&r.status!=='Pending approval')continue;input.add(new Option(text,value));}}else{input=document.createElement('input');input.type=({integer:'number',number:'number',date:'date',time:'time',email:'email',password:'password'})[f.kind]||'text';if(f.kind==='number')input.step='0.01';if(f.kind==='integer')input.step='1';if(f.minimum!==null)input.min=f.minimum;if(f.maximum!==null)input.max=f.maximum;input.maxLength=250;}
input.name=f.key;input.required=f.required||(f.kind==='password'&&!id);if(f.kind==='password'){input.minLength=8;input.autocomplete='new-password'}if(f.kind==='multirelation'){for(const option of input.options)option.selected=(r[f.key]||[]).includes(Number(option.value));}else input.value=r[f.key]??f.default??(f.kind==='date'&&f.key!=='date_of_birth'?localDate():'');lab.append(input);$('formFields').append(lab);}
if(active==='timetable'&&Array.isArray(cache.lessonPeriods)&&cache.lessonPeriods.length){
 const label=document.createElement('label');label.textContent='Lesson period (optional)';
 const picker=document.createElement('select');picker.add(new Option('Custom time',''));
 for(const p of cache.lessonPeriods)picker.add(new Option(p.name+' · '+p.start_time+'–'+p.end_time,String(p.id)));
 const selected=cache.lessonPeriods.find(p=>p.start_time===r.start_time&&p.end_time===r.end_time);if(selected)picker.value=String(selected.id);
 picker.onchange=()=>{const p=cache.lessonPeriods.find(x=>String(x.id)===picker.value);if(p){$('recordForm').elements.start_time.value=p.start_time;$('recordForm').elements.end_time.value=p.end_time}};
 label.append(picker);$('formFields').prepend(label);
}
if(active==='accounts'){const form=$('recordForm'),role=form.elements.role;
 const sync=()=>{for(const [name,allowed] of [['class_ids',role.value==='teacher'],['student_ids',['student','parent'].includes(role.value)]]){const select=form.elements[name];select.disabled=!allowed;select.parentElement.classList.toggle('hidden',!allowed);if(!allowed)for(const o of select.options)o.selected=false;}};
 role.addEventListener('change',sync);sync();}
$('editor').showModal()}
$('recordForm').onsubmit=async e=>{e.preventDefault();$('formError').textContent='';const btn=e.target.querySelector('[type=submit]');btn.disabled=true;try{const form=new FormData(e.target),body=Object.fromEntries(form);for(const f of currentModule.fields){if(f.kind==='multirelation')body[f.key]=form.getAll(f.key).map(Number)}await api('/records/'+active+(editId?'/'+editId:''),{method:editId?'PUT':'POST',body:JSON.stringify(body)});closeEditor();toast('Record saved');await refreshCurrentModule()}catch(err){$('formError').textContent=err.message}finally{btn.disabled=false}};
async function refreshCurrentModule(){if(active==='timetable')await timetablePage();else await loadModule(active)}
async function removeRecord(id){if(!currentModule?.can_delete)return;if(!confirm('Delete this '+currentModule.singular+'? This cannot be undone.'))return;try{await api('/records/'+active+'/'+id,{method:'DELETE'});if($('editor').open)closeEditor();toast('Record deleted');await refreshCurrentModule()}catch(err){toast(err.message)}}
$('passwordTrigger').onclick=()=>{$('passwordForm').reset();$('passwordError').textContent='';$('passwordDialog').showModal()};
$('closePassword').onclick=()=>$('passwordDialog').close();
$('passwordForm').onsubmit=async e=>{e.preventDefault();const btn=e.target.querySelector('[type=submit]');btn.disabled=true;try{await api('/auth/password',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});signOutLocal();toast('Password updated. Sign in again.')}catch(err){$('passwordError').textContent=err.message}finally{btn.disabled=false}};
async function connectSchool(){
  if(connecting)return;
  connecting=true;connectionReady=false;
  const panel=$('connectionPanel'),message=$('connectionMessage'),retry=$('connectionRetry'),btn=$('signInButton');
  panel.classList.remove('hidden');panel.classList.remove('connection-failed');retry.classList.add('hidden');message.textContent='Connecting to the school server…';btn.disabled=true;$('openRegistration').disabled=true;
  const slow=setTimeout(()=>{message.textContent='The server may be waking up. Please wait a little longer…'},6000);
  try{
    const health=await api('/health');
    if(health?.status!=='ok')throw new Error('Server not ready');
    clearTimeout(slow);
    demoMode=health.demo===true;applySchoolProfile(health.school);
    $('demoBanner').classList.add('hidden');
    $('individualOption').hidden=!demoMode;$('individualOption').disabled=!demoMode;
    selectPortal($('loginForm').elements.portal.value);
    connectionReady=true;
    if(token){
      message.textContent='Restoring your session…';
      try{await boot(await api('/auth/me'));}catch{signOutLocal();}
    }
    panel.classList.add('hidden');btn.disabled=false;$('openRegistration').disabled=false;
  }catch{
    panel.classList.add('connection-failed');message.textContent='The server has not responded yet. Check your connection and retry.';retry.textContent='Retry connection';retry.classList.remove('hidden');
  }finally{clearTimeout(slow);connecting=false;}
}
$('connectionRetry').onclick=e=>{e.preventDefault();connectSchool()};
connectSchool();

// Academic workflows use the same authorized records as the standard module editor.
const attendanceStatuses=['Present','Absent','Late','Excused'];
async function academicPage(kind){
 const register=kind==='register', slug=register?'class_register':'report_cards';
 const [people,terms,defaults]=await Promise.all([api('/records/'+(register?'classes':'students')),register?Promise.resolve([]):api('/records/terms'),register?Promise.resolve({}):api('/operations/defaults')]);
 if(active!==slug||!currentUser)return;
 const options=(items,name)=>items.map(r=>'<option value="'+Number(r.id)+'">'+esc(name(r))+'</option>').join('');
 $('content').innerHTML='<div class="page-heading"><div><h1>'+(register?'Class attendance register':'Learner report cards')+'</h1><p>'+(register?'Mark an entire class for a selected day. Unmarked learners stay unmarked.':'View a learner’s recorded marks and attendance for an academic term.')+'</p></div></div>'+
 '<section class="panel academic-controls"><form id="academicFilters"><label>'+(register?'Form':'Learner')+'<select name="person" required><option value="">Select…</option>'+options(people,r=>register?r.name:r.first_name+' '+r.last_name+' · '+r.admission_no)+'</select></label>'+
 (register?'<label>Date<input name="date" type="date" required value="'+localDate()+'"></label>':'<label>Academic term<select name="term" required><option value="">Select…</option>'+options(terms,r=>r.academic_year+' · '+r.name)+'</select></label>')+
 '<button class="primary" type="submit">'+(register?'Load register':'View report')+'</button></form><p id="academicError" class="error" role="alert"></p></section><div id="academicResult"></div>';
 const filters=$('academicFilters'),result=$('academicResult');
 if(register&&typeof addOfflineSync==='function')addOfflineSync(filters);
 if(people.length===1)filters.elements.person.value=people[0].id;
 if(!register){const today=localDate(),term=terms.find(t=>t.id===defaults.active_term?.id)||terms.find(t=>t.start_date<=today&&today<=t.end_date);if(term||terms.length===1)filters.elements.term.value=(term||terms[0]).id;}
 filters.onchange=()=>{result.replaceChildren();$('academicError').textContent='';};
 filters.onsubmit=async e=>{
   e.preventDefault();
   const f=new FormData(filters),btn=filters.querySelector('button');btn.disabled=true;result.innerHTML='<div class="panel empty">Loading…</div>';$('academicError').textContent='';
   for(const control of filters.elements)control.disabled=true;
   try{
     const path=register?'/academic/register?class_id='+encodeURIComponent(f.get('person'))+'&date='+encodeURIComponent(f.get('date')):'/academic/report?student_id='+encodeURIComponent(f.get('person'))+'&term_id='+encodeURIComponent(f.get('term'));
     const data=await api(path);
     if(active!==slug||!result.isConnected||!currentUser)return;
     if(register)renderRegister(data,result);else renderReport(data,result);
   }catch(err){if(result.isConnected){result.replaceChildren();$('academicError').textContent=err.message;}}
   finally{for(const control of filters.elements)control.disabled=false;}
 };
}
function renderRegister(data,result){
 const rows=data.records;
 if(!rows.length){result.innerHTML='<section class="panel empty">No active learners in this form.</section>';return;}
 result.innerHTML='<section class="panel table-panel"><form id="registerForm"><div class="toolbar"><span class="subtle" id="markCount"></span><button type="button" id="markPresent" class="row-btn">Mark unmarked present</button></div><div class="table-scroll"><table class="records"><thead><tr><th>Learner</th><th>Status</th><th>Note (optional)</th></tr></thead><tbody>'+
 rows.map(r=>'<tr data-student="'+Number(r.student_id)+'"><td><b>'+esc(r.first_name+' '+r.last_name)+'</b><div class="subtle">'+esc(r.admission_no)+'</div></td><td><label class="register-field"><select class="mark-status" aria-label="Attendance for '+esc(r.first_name+' '+r.last_name)+'"><option value="">Unmarked</option>'+attendanceStatuses.map(status=>'<option value="'+status+'"'+(r.status===status?' selected':'')+'>'+status+'</option>').join('')+'</select></label></td><td><label class="register-field"><input class="mark-note" aria-label="Note for '+esc(r.first_name+' '+r.last_name)+'" maxlength="250" value="'+esc(r.note??'')+'"></label></td></tr>').join('')+
 '</tbody></table></div><div class="toolbar"><p class="error" id="registerError" role="alert"></p><button class="primary" type="submit">Save marked attendance</button></div></form></section>';
 const form=$('registerForm');if(typeof addOfflineDraft==='function')addOfflineDraft(form,data);const updateCount=()=>{$('markCount').textContent=[...form.querySelectorAll('.mark-status')].filter(s=>s.value).length+' / '+rows.length+' marked'};
 form.onchange=updateCount;updateCount();
 $('markPresent').onclick=()=>{for(const field of form.querySelectorAll('.mark-status'))if(!field.value)field.value='Present';updateCount()};
 form.onsubmit=async e=>{
   e.preventDefault();const btn=form.querySelector('[type=submit]');btn.disabled=true;$('registerError').textContent='';
   // Unmarked entries are not saved or treated as absences. Existing marks cannot be erased here.
   const marks=[...form.querySelectorAll('[data-student]')].map(tr=>({student_id:Number(tr.dataset.student),status:tr.querySelector('.mark-status').value,note:tr.querySelector('.mark-note').value}));
   if(rows.some(r=>r.status&&!marks.find(m=>m.student_id===r.student_id).status)){$('registerError').textContent='Use Attendance records to remove an existing mark.';btn.disabled=false;return}
   const records=marks.filter(m=>m.status);
   if(!records.length){$('registerError').textContent='Mark at least one learner.';btn.disabled=false;return}
   for(const field of form.elements)field.disabled=true;
   for(const field of $('academicFilters').elements)field.disabled=true;
   try{const saved=await api('/academic/register',{method:'PUT',body:JSON.stringify({class_id:data.class_id,date:data.date,records})});if(active==='class_register'&&result.isConnected){renderRegister(saved,result);toast('Attendance register saved');}}
   catch(err){if(form.isConnected)$('registerError').textContent=err.message}
   finally{if(form.isConnected)for(const field of form.elements)field.disabled=false;if(result.isConnected)for(const field of $('academicFilters').elements)field.disabled=false;}
 };
}
function renderReport(d,result){
 const s=d.student,t=d.term,a=d.attendance,pct=n=>n===null?'Not recorded':n+'%';
 result.innerHTML='<div class="report-actions"><button class="primary" id="printReport">Print / Save PDF</button></div><article class="panel report-card" id="printableReport">'+
 '<header class="report-header"><div>'+schoolDocumentBrand(d.school||schoolProfile)+'<h2>Academic term report</h2><p>'+esc(t.academic_year+' · '+t.name)+'</p><p class="subtle">'+esc(t.start_date)+' to '+esc(t.end_date)+'</p></div><div class="report-summary"><span class="subtle">Overall recorded marks</span><strong>'+esc(pct(d.overall_percentage))+'</strong></div></header>'+
 '<div class="report-identity"><div><span class="subtle">Learner</span><b>'+esc(s.first_name+' '+s.last_name)+'</b></div><div><span class="subtle">Admission no.</span><b>'+esc(s.admission_no)+'</b></div><div><span class="subtle">Current form</span><b>'+esc(s.class_name)+'</b></div></div>'+
 '<h3>Subject achievement</h3><div class="table-scroll"><table class="records"><thead><tr><th>Subject</th><th>Assessments</th><th>Marks obtained</th><th>Maximum marks</th><th>Percentage</th></tr></thead><tbody>'+
 (d.subjects.length?d.subjects.map(s=>'<tr><td>'+esc(s.subject)+'</td><td>'+s.assessments+'</td><td>'+esc(s.score)+'</td><td>'+esc(s.max_score)+'</td><td><b>'+esc(pct(s.percentage))+'</b></td></tr>').join(''):'<tr><td colspan="5" class="empty">No assessments recorded for this term.</td></tr>')+
 '</tbody></table></div><p class="subtle">Percentages use total marks obtained divided by total maximum marks. No marks are assumed for missing assessments.</p>'+
 '<h3>Attendance</h3><div class="report-attendance">'+attendanceStatuses.map(s=>'<div><span class="subtle">'+s+'</span><b>'+a[s]+'</b></div>').join('')+'<div><span class="subtle">Marked days</span><b>'+a.marked_days+'</b></div><div><span class="subtle">Attendance rate</span><b>'+pct(a.percentage)+'</b></div></div><p class="subtle">Present and late days count as attended. Rate is based on marked days only, including excused days in the denominator.</p>'+
 (demoMode?'<p class="subtle">Demonstration report — fictional learner records.</p>':'')+'</article>';
 $('printReport').onclick=()=>window.print();
}
