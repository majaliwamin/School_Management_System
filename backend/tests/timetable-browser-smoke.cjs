/* UI workflow against a disposable local demo database, not the deployed school's data. */
const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 await page.goto('http://127.0.0.1:8000');await page.getByLabel('Portal',{exact:true}).selectOption('admin');await page.getByLabel('Password',{exact:true}).fill('tayob');await page.getByRole('button',{name:'Sign in'}).click();await page.getByRole('navigation').getByRole('button',{name:'Timetable',exact:true}).click();
 const dayName=await page.evaluate(()=>{const today=new Intl.DateTimeFormat('en-GB',{weekday:'long',timeZone:'Africa/Blantyre'}).format(new Date());return ['Saturday','Sunday'].includes(today)?'Monday':today});
 await page.getByRole('table',{name:dayName+' lesson timetable',exact:true}).waitFor();
 assert.equal(await page.locator('[data-tt-day="'+dayName+'"]').getAttribute('aria-pressed'),'true');
 await page.getByRole('button',{name:'Full week',exact:true}).click();
 const table=page.getByRole('table',{name:'Monday to Friday lesson timetable'});await table.waitFor();
 assert.deepEqual(await table.locator('tbody .tt-day-head span').allTextContents(),['MON','TUE','WED','THU','FRI']);
 assert.equal(await table.locator('tbody tr').count(),45);assert.equal(await table.locator('.tt-lesson').count(),140);
 for(const f of ['Form 1','Form 2','Form 3','Form 4'])await table.getByRole('columnheader',{name:f,exact:true}).waitFor();
 for(const p of ['Period 1','Period 7','Lunch'])await table.getByRole('rowheader',{name:new RegExp(p)}).first().waitFor();
 assert.equal(await page.locator('#ttDrawer').isVisible(),false);const switchForm=async(value)=>{await page.getByRole('button',{name:'Timetable options'}).click();await page.getByLabel('Form',{exact:true}).selectOption(value);await page.getByRole('button',{name:'Close timetable options'}).click()};
 await switchForm('4');assert.equal(await table.locator('.tt-lesson').count(),35);
 // All standard teaching cells are filled. Test CRUD in the 08:45–09:00 gap instead.
 await page.getByRole('button',{name:'Timetable options'}).click();await page.locator('#ttAdd').click();
 const dialog=page.getByRole('dialog');await dialog.waitFor();assert.equal(await dialog.getByLabel('Form *').inputValue(),'4');
 await dialog.getByLabel('Day *').selectOption('Tuesday');await dialog.getByLabel('Start time *').fill('08:45');await dialog.getByLabel('End time *').fill('09:00');
 await dialog.getByLabel('Subject *').selectOption('Biology');await dialog.getByLabel('Teacher *').selectOption('2');await dialog.getByLabel('Room').fill('UI Timetable');await dialog.getByRole('button',{name:'Save record'}).click();
 const card=page.getByRole('button',{name:/Edit Biology, Form 4, Tuesday 08:45/});await card.waitFor();await card.click();await dialog.getByLabel('Room').fill('UI Timetable Edited');await dialog.getByRole('button',{name:'Save record'}).click();await page.getByText('UI Timetable Edited',{exact:true}).waitFor();await card.click();await dialog.getByRole('button',{name:'Delete lesson'}).click();await page.getByText(/35 lessons/).waitFor();
 await switchForm('');
 for(const width of [320,360,390,768,1440]){
  await page.setViewportSize({width,height:844});
  await page.getByRole('button',{name:'Wednesday',exact:true}).click();
  const daily=page.getByRole('table',{name:'Wednesday lesson timetable',exact:true});
  await daily.waitFor();
  for(const form of ['Form 1','Form 2','Form 3','Form 4'])await daily.getByRole('columnheader',{name:form,exact:true}).waitFor();
  const geometry=await page.locator('.tt-grid-scroll').evaluate(el=>({width:el.clientWidth,scroll:el.scrollWidth,viewport:innerWidth,page:document.documentElement.scrollWidth,header:[...el.querySelectorAll('.tt-form-head')].map(h=>({left:h.getBoundingClientRect().left,right:h.getBoundingClientRect().right})),box:el.getBoundingClientRect().toJSON()}));
  assert.ok(geometry.scroll<=geometry.width+1,'All form columns must fit');assert.ok(geometry.page<=geometry.viewport,'Page must not scroll sideways');assert.ok(geometry.header.every(h=>h.left>=geometry.box.left-1&&h.right<=geometry.box.right+1),'Every form header must be on screen');
 }
 await page.getByRole('button',{name:'Monday',exact:true}).click();assert.equal(await page.getByRole('table',{name:'Monday lesson timetable'}).locator('.tt-lesson').count(),28);
 await page.getByRole('button',{name:'Friday',exact:true}).click();assert.equal(await page.getByRole('table',{name:'Friday lesson timetable'}).locator('.tt-lesson').count(),28);
 await page.getByRole('button',{name:'Full week',exact:true}).click();assert.equal(await table.locator('tbody tr').count(),45);assert.deepEqual(errors,[]);console.log('PASS: today view, weekday navigation, all four forms visible, CRUD, full week and mobile layout.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
