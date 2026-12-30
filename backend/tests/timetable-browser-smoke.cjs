/* UI workflow against a disposable local demo database, not the deployed school's data. */
const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 await page.goto('http://127.0.0.1:8000');await page.getByLabel('Portal',{exact:true}).selectOption('admin');await page.getByLabel('Password',{exact:true}).fill('tayob');await page.getByRole('button',{name:'Sign in'}).click();await page.getByRole('navigation').getByRole('button',{name:'Timetable',exact:true}).click();
 const table=page.getByRole('table',{name:'Monday to Friday lesson timetable'});await table.waitFor();
 for(const d of ['Monday','Tuesday','Wednesday','Thursday','Friday'])await table.getByRole('rowheader',{name:new RegExp(d,'i')}).waitFor();
 assert.equal(await table.locator('tbody tr').count(),5);assert.equal(await table.locator('.tt-lesson').count(),15);
 await table.getByRole('columnheader',{name:/Period 1/}).waitFor();await table.getByRole('columnheader',{name:/Period 7/}).waitFor();await table.getByRole('columnheader',{name:/Lunch/}).waitFor();
 assert.equal(await page.locator('#ttDrawer').isVisible(),false);const switchForm=async(value)=>{await page.getByRole('button',{name:'Timetable options'}).click();await page.getByLabel('Form',{exact:true}).selectOption(value);await page.getByRole('button',{name:'Close timetable options'}).click()};
 await switchForm('4');assert.equal(await table.locator('.tt-lesson').count(),0);await table.getByRole('button',{name:/Add lesson, Tuesday, Period 1/}).click();
 const dialog=page.getByRole('dialog');await dialog.waitFor();assert.equal(await dialog.getByLabel('Form *').inputValue(),'4');assert.equal(await dialog.getByLabel('Day *').inputValue(),'Tuesday');assert.equal(await dialog.getByLabel('Start time *').inputValue(),'08:00');assert.equal(await dialog.getByLabel('End time *').inputValue(),'08:45');
 await dialog.getByLabel('Subject *').selectOption('Biology');await dialog.getByLabel('Teacher *').selectOption('2');await dialog.getByLabel('Room').fill('UI Timetable');await dialog.getByRole('button',{name:'Save record'}).click();
 const card=page.getByRole('button',{name:/Edit Biology, Form 4, Tuesday/});await card.waitFor();await card.click();await dialog.getByLabel('Room').fill('UI Timetable Edited');await dialog.getByRole('button',{name:'Save record'}).click();await page.getByText('UI Timetable Edited',{exact:true}).waitFor();await card.click();await dialog.getByRole('button',{name:'Delete lesson'}).click();await page.getByText(/0 lessons .*No lessons scheduled/).waitFor();
 await switchForm('');await page.setViewportSize({width:390,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false,'Whole page must not scroll sideways');const day=table.locator('tbody th.tt-day-head').first(),before=await day.boundingBox();await page.locator('.tt-grid-scroll').evaluate(el=>el.scrollLeft=250);const after=await day.boundingBox();assert.ok(Math.abs(before.x-after.x)<2,'weekday column stays pinned');
 await page.getByRole('button',{name:'Timetable options'}).click();await page.getByLabel('View',{exact:true}).selectOption('day');await page.getByLabel('Day',{exact:true}).selectOption('Monday');await page.getByRole('button',{name:'Close timetable options'}).click();assert.equal(await page.getByRole('table',{name:'Monday lesson timetable'}).locator('.tt-lesson').count(),3);assert.deepEqual(errors,[]);console.log('PASS: periods/days spreadsheet, hidden drawer, form filter, add/edit/delete, phone scroll, pinned weekdays and daily grid.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
