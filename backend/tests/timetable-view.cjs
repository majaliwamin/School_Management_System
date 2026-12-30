/* Schedule model and spreadsheet HTML tests, independent of browser installation. */
const {test}=require('node:test'),assert=require('node:assert/strict');
const {TIMETABLE_DAYS,timetableModel,timetableWeek,timetableDay,timetableTone,timetableBreak}=require('../app/static/timetable.js');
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
test('spreadsheet: Monday–Friday rows, defined period headers, empty cells, writable actions',()=>{
 const m=timetableModel(rows,classes,staff,{},periods),html=timetableWeek(m,{canWrite:true,today:'Monday'});
 assert.match(html,/DAY \/ PERIOD/);for(const d of TIMETABLE_DAYS)assert.match(html,new RegExp('scope="row" class="tt-day-head"><span>'+d+'</span>'));
 const body=html.split('<tbody>')[1].split('</tbody>')[0];assert.equal((body.match(/<tr(?:\s|>)/g)||[]).length,5);
 assert.match(html,/tt-today-row/);assert.match(html,/Period 1/);assert.match(html,/Period 3/);assert.match(html,/08:00–08:45/);assert.match(html,/tt-break-label">Break/);assert.match(html,/data-edit="1"/);assert.match(html,/data-edit="2"/);assert.match(html,/data-tt-add="Friday" data-start="10:15" data-end="11:00"/);assert.match(html,/Mariam Banda/);assert.match(html,/Form 2/);
 assert.doesNotMatch(timetableWeek(m,{canWrite:false}),/data-edit|data-tt-add|<button/);
});
test('day grid retains every period, not only occupied slots',()=>{
 const m=timetableModel(rows,classes,staff,{},periods),html=timetableDay(m,{day:'Tuesday',showForm:false});assert.match(html,/Chemistry/);assert.match(html,/Period 3/);assert.match(html,/Break/);assert.doesNotMatch(html,/Mathematics|Biology|tt-form-label/);assert.equal((html.split('<tbody>')[1].match(/<tr>/g)||[]).length,6);
});
test('filtered lessons are not rendered as free additions; break cells stay non-teaching',()=>{
 const html=timetableWeek(timetableModel(rows,classes,staff,{query:'zzz'},periods),{canWrite:true,filtered:true});assert.doesNotMatch(html,/data-tt-add/);assert.match(html,/Lesson outside current selection/);assert.equal(timetableBreak('Lunch break'),true);assert.equal(timetableBreak('Period 1'),false);
});
test('safe rendering, deterministic subject colors, no records or configured periods',()=>{
 const danger={...rows[0],subject:'<script>alert(1)</script>',room:'<img src=x onerror=x>'};const html=timetableWeek(timetableModel([danger],classes,staff),{canWrite:true});assert.doesNotMatch(html,/<script>|<img/);assert.match(html,/&lt;script&gt;/);assert.equal(timetableTone('Biology'),timetableTone('biology'));
 assert.match(timetableWeek(timetableModel([],classes,staff)),/No periods defined/);assert.match(timetableWeek(timetableModel([],classes,staff,{},periods)),/Period 1/);
});
