/* Pure schedule model & semantic HTML regression tests, no browser required. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {TIMETABLE_DAYS,timetableModel,timetableWeek,timetableDay,timetableTone}=require('../app/static/timetable.js');
const classes=[{id:4,name:'Form 4'},{id:2,name:'Form 2'},{id:1,name:'Form 1'}];
const staff=[{id:1,name:'Amina Phiri'},{id:2,name:'Mariam Banda'}];
const rows=[
 {id:10,class_id:1,teacher_id:1,day:'Friday',subject:'Mathematics',start_time:'08:00',end_time:'08:45',room:'A01'},
 {id:2,class_id:2,teacher_id:2,day:'Monday',subject:'Biology',start_time:'08:00',end_time:'08:45',room:'Lab'},
 {id:1,class_id:1,teacher_id:1,day:'Monday',subject:'Mathematics',start_time:'08:00',end_time:'08:45',room:'A01'},
 {id:3,class_id:1,teacher_id:1,day:'Monday',subject:'Physics',start_time:'09:00',end_time:'10:15',room:'Lab 2'},
 {id:4,class_id:2,teacher_id:2,day:'Tuesday',subject:'Chemistry',start_time:'08:30',end_time:'09:15',room:''}
];
test('time ranges unique, chronologically ordered and simultaneous forms grouped',()=>{
 const m=timetableModel(rows,classes,staff);
 assert.deepEqual(m.slots.map(s=>s.key),['08:00|08:45','08:30|09:15','09:00|10:15']);
 assert.deepEqual(m.index.get('Monday|08:00|08:45').map(r=>r.id),[1,2]);
 assert.equal(m.visible.length,5);
 assert.deepEqual(m.visible.map(r=>r.day),['Monday','Monday','Monday','Tuesday','Friday']);
});
test('form, teacher, subject/room filters retain actual school time ranges',()=>{
 const m=timetableModel(rows,classes,staff,{form:'1',teacher:'1',query:'lab'});
 assert.deepEqual(m.visible.map(r=>r.id),[3]);
 assert.equal(m.slots.length,3);
 const empty=timetableModel(rows,classes,staff,{form:'4'});
 assert.equal(empty.visible.length,0);assert.equal(empty.slots.length,3);
});
test('weekly table labels every weekday, correct time range, and actions only for authorized writers',()=>{
 const m=timetableModel(rows,classes,staff);
 const html=timetableWeek(m,{canWrite:true,today:'Monday'});
 assert.match(html,/scope="col" class="tt-time">Time/);
 for(const d of TIMETABLE_DAYS)assert.match(html,new RegExp('<span>'+d+'</span>'));
 assert.match(html,/tt-current-day/);assert.match(html,/08:00/);assert.match(html,/08:45/);
 assert.match(html,/data-edit="1"/);assert.match(html,/data-edit="2"/);
 assert.match(html,/Mariam Banda/);assert.match(html,/Form 2/);assert.match(html,/Lab/);
 const read=timetableWeek(m,{canWrite:false});assert.doesNotMatch(read,/data-edit|<button/);
 assert.match(read,/aria-label="Monday to Friday lesson timetable"/);
});
test('daily schedule only selected weekday and explicit empty state',()=>{
 const m=timetableModel(rows,classes,staff);
 const html=timetableDay(m,{day:'Tuesday',showForm:false,canWrite:false});
 assert.match(html,/Chemistry/);assert.match(html,/08:30/);assert.doesNotMatch(html,/Mathematics|Biology|tt-form-label/);
 assert.match(timetableDay(m,{day:'Wednesday'}),/No lessons scheduled/);
});
test('safe rendering, deterministic subject accents, empty database',()=>{
 const danger={...rows[0],subject:'<script>alert(1)</script>',room:'<img src=x onerror=x>'};
 const m=timetableModel([danger],classes,staff);
 const html=timetableWeek(m,{canWrite:true});assert.doesNotMatch(html,/<script>|<img/);
 assert.match(html,/&lt;script&gt;/);assert.equal(timetableTone('Biology'),timetableTone('biology'));
 const empty=timetableWeek(timetableModel([],classes,staff));assert.match(empty,/No teaching periods scheduled/);
});
