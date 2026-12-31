function servicePage(){
 const groups=[
  ['Teaching',['teacher_assignments','substitutions','generator','exam_preparation','learning_tasks','assignment_submissions','staff_attendance']],
  ['Learners and boarding',['admissions','discipline','learner_events','dormitories','boarding','boarding_roll','leave_register','visitors']],
  ['School communication',['school_events','notices','guardian_contacts','notification_queue']],
  ['Resources',['library_copies','library_loans','assets']],
  ['Finance planning',['budget_lines','payroll_plans','payroll_disbursements','bank_entries','reconciliation']]
 ];
 $('content').innerHTML='<div class="page-heading"><h1>School services</h1></div><div class="service-groups">'+groups.map(([label,slugs])=>{
  const visible=slugs.map(slug=>navModules().find(m=>m.slug===slug)).filter(Boolean);
  if(!visible.length)return '';
  return '<section class="panel"><div class="panel-heading"><h2>'+esc(label)+'</h2></div><div class="service-links">'+visible.map(m=>'<button class="service-link" data-go="'+esc(m.slug)+'">'+icon(m.icon)+'<span>'+esc(m.label)+'</span><span aria-hidden="true">›</span></button>').join('')+'</div></section>';
 }).join('')+'</div>';
}
function insightTable(headers,rows){
 return '<div class="table-scroll"><table class="records"><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
async function workloadPage(){
 const d=await api('/insights/workload');if(active!=='workload'||!currentUser)return;
 $('content').innerHTML='<div class="page-heading"><div><h1>Teaching workload</h1><p>Weekly timetable compared with allocations for '+esc(d.term?.name||'no active term')+'</p></div><button class="primary" data-go="teacher_assignments">Manage allocations</button></div><section class="panel table-panel">'+insightTable(['Teacher','Subjects','Scheduled periods','Teaching minutes','Target periods','Difference'],d.teachers.map(x=>[x.teacher,x.subjects,x.scheduled_periods,x.minutes,x.target_periods,x.difference]))+'</section>';
}
async function performancePage(){
 const sessions=await api('/insights/performance');if(active!=='performance'||!currentUser)return;
 $('content').innerHTML='<div class="page-heading"><div><h1>Performance analytics</h1><p>Published examination results only. Rankings exclude incomplete results; equal percentages share a rank.</p></div></div><section class="panel"><label>Examination<select id="performanceSelect">'+sessions.map((s,i)=>'<option value="'+i+'">'+esc(s.class_name+' · '+s.name+' · '+s.exam_date)+'</option>').join('')+'</select></label></section><div id="performanceDetails"></div>';
 const select=$('performanceSelect'),detail=$('performanceDetails');
 function render(){
  const x=sessions[Number(select.value)];
  if(!x){detail.innerHTML='<div class="panel empty">No published examinations.</div>';return;}
  detail.innerHTML='<div class="stats service-stats">'+stat('Learners',x.roster_count,'Exam roster','students')+stat('Ranked learners',x.ranked_count,'Fully scored','students')+stat('Class mean',x.mean===null?'—':x.mean+'%','Fully scored learners only','exams')+'</div><section class="panel service-section"><div class="panel-heading"><h2>Subject performance</h2></div>'+insightTable(['Subject','Scored learners','Mean (%)'],x.subjects.map(s=>[s.subject,s.scored,s.mean]))+'</section><section class="panel service-section"><div class="panel-heading"><h2>Class rankings</h2></div>'+insightTable(['Rank','Learner','Admission no.','Percentage'],x.rankings.map(r=>[r.rank,r.learner,r.admission_no,r.percentage+'%']))+'</section>';
 }
 select.onchange=render;render();
}
