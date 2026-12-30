/* Read-only branding smoke test; run against a disposable demo instance. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const logo=async selector=>{
   const img=page.locator(selector).first();
   await img.waitFor({state:'visible'});
   const result=await img.evaluate(async el=>{await el.decode();const b=el.getBoundingClientRect();return {natural:el.naturalWidth,ratio:b.width/b.height,src:el.getAttribute('src')}});
   assert.equal(result.natural,1254);
   assert.ok(Math.abs(result.ratio-1)<.02,'Crest remains square and undistorted');
   assert.equal(result.src,'/assets/school-logo.png?v=0.5.2');
  };
  await page.goto(process.env.SMS_TEST_URL||'http://127.0.0.1:8000');
  await logo('.school-logo-login');
  if(process.env.SMS_SCREENSHOT_DIR) await page.screenshot({path:process.env.SMS_SCREENSHOT_DIR+'/school-logo-desktop.png',fullPage:true});
  await page.setViewportSize({width:360,height:780});
  await logo('.school-logo-login');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false,'Mobile login overflow');
  if(process.env.SMS_SCREENSHOT_DIR) await page.screenshot({path:process.env.SMS_SCREENSHOT_DIR+'/school-logo-mobile.png',fullPage:true});
  await page.getByLabel('Portal',{exact:true}).selectOption('admin');
  await page.getByLabel('Password',{exact:true}).fill('tayob');
  await page.getByRole('button',{name:'Sign in'}).click();
  await page.getByRole('heading',{name:'School overview'}).waitFor();
  await page.getByRole('button',{name:'Open menu'}).click();
  await logo('.school-logo-nav');
  await page.setViewportSize({width:1440,height:900});
  await logo('.school-logo-nav');
  await page.getByRole('navigation').getByRole('button',{name:'Report cards',exact:true}).click();
  await page.getByLabel('Learner',{exact:true}).selectOption({index:1});
  await page.getByLabel('Academic term',{exact:true}).selectOption({index:1});
  await page.getByRole('button',{name:'View report'}).click();
  await logo('#printableReport .school-logo-document');
  await page.getByRole('navigation').getByRole('button',{name:'School finance'}).click();
  await page.getByRole('button',{name:'Financial reports',exact:true}).click();
  await page.getByRole('button',{name:'Generate report'}).click();
  await logo('.finance-printable .school-logo-document');
  await page.getByRole('navigation').getByRole('button',{name:'Timetable'}).click();
  await page.getByRole('table',{name:'Monday to Friday lesson timetable'}).waitFor();
  await page.evaluate(()=>{window.print=()=>{const el=document.querySelector('#ttPrintTarget .school-logo-document');window.printedLogo=el?.getAttribute('src')}});
  await page.getByRole('button',{name:'Timetable options'}).click();
  await page.locator('#ttPrint').click();
  assert.equal(await page.evaluate(()=>window.printedLogo),'/assets/school-logo.png?v=0.5.2');
  assert.deepEqual(errors,[]);
  console.log('PASS: desktop/mobile login, sidebar, academic report, financial report and timetable print crest');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
