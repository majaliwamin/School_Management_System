/* Schedule model and spreadsheet HTML tests, independent of browser installation. */
const {test}=require('node:test'),assert=require('node:assert/strict');
const {TIMETABLE_DAYS,timetableModel,timetableWeek,timetableDay,timetableTone,timetableBreak,timetableToday,timetableDefaultDay}=require('../app/static/timetable.js');
const classes=[{id:4,name:'Form 4'},{id:2,name:'Form 2'},{id:1,name:'Form 1'}];
const staff=[{id:1,name:'Amina Phiri'},{id:2,name:'Mariam Banda'}];
const rows=[
{id:10,class_id:1,teacher_id:1,day:'Friday',subject:'Mathematics',start_time:'08:00',end_time:'08:45',room:'A01'},
{id:2,class_id:2,teacher_id:2,day:'Monday',subject:'Biology',start_time:'08:00',end_time:'08:45',room:'Lab'},
{id:1,class_id:1,teacher_id:1,day:'Monday',subject:'Mathematics',start_time:'08:00',end_time:'08:45',room:'A01'},
{id:3,class_id:1,teacher_id:1,day:'Monday',subject:'Physics',start_time:'09:00',end_time:'10:15',room:'Lab 2'},
{id:4,class_id:2,teacher_id:2,day:'Tuesday',subject:'Chemistry',start_time:'08:30',end_time:'09:15',room:''}];
const periods=[{name:'Period 1',start_time:'08:00',end_time:'08:45'},{name:'Period 2',start_time:'09:00',end_time:'09:45'},{name:'Break',start_time:'09:45',end_time:'10:00'},{name:'Period 3',start_time:'10:15',end_time:'11:00'}];
test('configured periods retain empty and break columns plus exact custom times',()=>{
 const m=timetableModel(rows,classes,staff,{},periods);
 assert.deepEqual(m.slots.map(s=>s.key),['08:00|08:45','08:30|09:15','09:00|09:45','09:00|10:15','09:45|10:00','10:15|11:00']);
 assert.equal(m.slots.find(s=>s.name==='Period 3').kind,'period');assert.equal(m.slots.find(s=>s.name==='Break').kind,'break');assert.equal(m.customCount,2);
 assert.deepEqual(m.index.get('Monday|08:00|08:45').map(r=>r.id),[1,2]);assert.equal(m.visible.length,5);
});
test('form teacher and search filters preserve the same period grid',()=>{
 const m=timetableModel(rows,classes,staff,{form:'1',teacher:'1',query:'lab'},periods);assert.deepEqual(m.visible.map(r=>r.id),[3]);assert.equal(m.slots.length,6);
 const empty=timetableModel(rows,classes,staff,{form:'4'},periods);assert.equal(empty.visible.length,0);assert.equal(empty.slots.length,6);
});
test('master spreadsheet: form headers, abbreviated day groups, periods, editable slots',()=>{
 const m=timetableModel(rows,classes,staff,{},periods),html=timetableWeek(m,{canWrite:true,today:'Monday'});
 assert.deepEqual(m.forms.map(f=>f.name),['Form 1','Form 2','Form 4']);
 const head=html.split('<thead>')[1].split('</thead>')[0];assert.match(head,/DAY/);assert.match(head,/PERIOD \/ TIME/);
 assert.deepEqual([...head.matchAll(/class="tt-form-head">([^<]+)</g)].map(x=>x[1]),['Form 1','Form 2','Form 4']);
 assert.deepEqual([...html.matchAll(/class="tt-day-head" title="[^"]+"><span>([^<]+)</g)].map(x=>x[1]),['MON','TUE','WED','THU','FRI']);
 assert.equal((html.match(/<tbody /g)||[]).length,5);assert.equal((html.match(/<tr class=/g)||[]).length,5*m.slots.length);
 assert.match(html,/rowspan="6"/);assert.match(html,/tt-today-group/);assert.match(html,/Period 1/);assert.match(html,/Period 3/);assert.match(html,/08:00–08:45/);assert.match(html,/colspan="3" class="tt-sheet-cell tt-break-cell"/);
 assert.match(html,/data-edit="1"/);assert.match(html,/data-edit="2"/);assert.match(html,/data-tt-add="Friday" data-class-id="4" data-start="10:15" data-end="11:00"/);assert.match(html,/Mariam Banda/);
 assert.doesNotMatch(timetableWeek(m,{canWrite:false}),/data-edit|data-tt-add|<button/);
 const single=timetableWeek(timetableModel(rows,classes,staff,{form:'4'},periods),{canWrite:true});
 assert.deepEqual([...single.matchAll(/class="tt-form-head">([^<]+)</g)].map(x=>x[1]),['Form 4']);
 assert.doesNotMatch(single,/data-edit/);
});
test('day grid retains every period and the same form headings',()=>{
 const m=timetableModel(rows,classes,staff,{},periods),html=timetableDay(m,{day:'Tuesday'});
 assert.match(html,/Chemistry/);assert.match(html,/Period 3/);assert.match(html,/Break/);assert.match(html,/aria-label="Tuesday"/);assert.doesNotMatch(html,/class="tt-day-col"/);assert.doesNotMatch(html,/Mathematics|Biology|tt-form-label|<span>MON<\/span>/);assert.equal((html.match(/<tr class=/g)||[]).length,6);
});
test('role scoped forms and independent form occupancy',()=>{
 const m=timetableModel(rows.filter(r=>r.class_id===1),[classes[2]],staff,{},periods);
 assert.deepEqual(m.forms.map(f=>f.name),['Form 1']);
 const html=timetableWeek(timetableModel(rows,classes,staff,{},periods),{canWrite:true});
 assert.match(html,/data-tt-add="Monday" data-class-id="4" data-start="08:00"/);
 assert.doesNotMatch(html,/data-tt-add="Monday" data-class-id="1" data-start="08:00"/);
});
test('filtered lessons are not rendered as free additions; break cells stay non-teaching',()=>{
 const html=timetableWeek(timetableModel(rows,classes,staff,{query:'zzz'},periods),{canWrite:true,filtered:true});assert.doesNotMatch(html,/data-tt-add/);assert.match(html,/Lesson outside current selection/);assert.equal(timetableBreak('Lunch break'),true);assert.equal(timetableBreak('Period 1'),false);
});
test('safe rendering, deterministic subject colors, no records or configured periods',()=>{
 const danger={...rows[0],subject:'<script>alert(1)</script>',room:'<img src=x onerror=x>'};const html=timetableWeek(timetableModel([danger],classes,staff),{canWrite:true});assert.doesNotMatch(html,/<script>|<img/);assert.match(html,/&lt;script&gt;/);assert.equal(timetableTone('Biology'),timetableTone('biology'));
 assert.match(timetableWeek(timetableModel([],classes,staff)),/No periods defined/);assert.match(timetableWeek(timetableModel([],classes,staff,{},periods)),/Period 1/);
});

test('today is the first teaching day view in Malawi time; weekends open Monday',()=>{
 const week=TIMETABLE_DAYS.map((d,i)=>new Date(Date.UTC(2026,11,28+i,12)));
 assert.deepEqual(week.map(timetableDefaultDay),TIMETABLE_DAYS);
 assert.equal(timetableToday(new Date('2026-12-29T22:30:00Z')),'Wednesday');
 assert.equal(timetableDefaultDay(new Date('2027-01-02T12:00:00Z')),'Monday');
 assert.equal(timetableDefaultDay(new Date('2027-01-03T12:00:00Z')),'Monday');
});
test('daily and weekly fit all four forms, including empty Form 4, without hiding Form 3',()=>{
 const allForms=[...classes,{id:3,name:'Form 3'}],m=timetableModel(rows,allForms,staff,{},periods);
 for(const html of [timetableDay(m,{day:'Wednesday',canWrite:true}),timetableWeek(m,{canWrite:true})]){
  assert.match(html,/tt-fit/);
  assert.deepEqual([...html.matchAll(/class="tt-form-head">([^<]+)</g)].map(x=>x[1]),['Form 1','Form 2','Form 3','Form 4']);
  assert.match(html,/data-tt-add="Wednesday" data-class-id="4"/);
 }
 assert.match(timetableDay(m,{day:'Wednesday'}),/tt-daily tt-fit/);
});

test('subject codes render and filter without replacing canonical names, with compact room labels',()=>{
 const subjects=[{name:'Mathematics',code:'Mat'},{name:'Biology',code:'Bio'}];
 const m=timetableModel(rows.map(r=>r.id===1?{...r,room:'Block A · 01'}:r),classes,staff,{query:'Mat'},periods,subjects);
 const html=timetableWeek(m,{canWrite:true});
 assert.equal(m.visible.length,2);
 assert.match(html,/title="Mathematics" aria-label="Mathematics">Mat<\/span>/);
 assert.match(html,/title="Block A · 01">A01<\/span>/);
 assert.match(html,/Edit Mathematics/);
 const alias=timetableModel(rows,classes,staff,{query:'MTH'},periods,[{name:'Mathematics',code:'MTH'}]);
 assert.equal(alias.visible.length,2);
});
