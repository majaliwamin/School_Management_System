const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:8000');
  await page.getByLabel('Portal',{exact:true}).selectOption('admin');await page.getByLabel('Password',{exact:true}).fill('tayob');await page.getByRole('button',{name:'Sign in'}).click();
  const nav=page.getByRole('navigation');await nav.getByRole('button',{name:'School services',exact:true}).click();
  await page.getByRole('heading',{name:'School services',exact:true}).waitFor();
  assert.equal(await page.locator('#demoBanner').isVisible(),false);
  for(const width of [1440,390,320]){
   await page.setViewportSize({width,height:844});
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'School services page overflows');
   assert.equal(await page.locator('.service-link').count(),27);
  }
  await page.setViewportSize({width:1440,height:900});
  await page.locator('[data-go="dormitories"]').click();
  await page.getByRole('heading',{name:'Dormitories',exact:true}).waitFor();
  await page.locator('[data-add]').click();
  await page.getByRole('dialog').waitFor();await page.getByRole('button',{name:'Cancel'}).click();
  await page.locator('[data-go="school_services"]').click();
  await nav.getByRole('button',{name:'Teaching workload',exact:true}).click();
  await page.getByRole('heading',{name:'Teaching workload',exact:true}).waitFor();
  await page.getByRole('columnheader',{name:'Scheduled periods'}).waitFor();
  await nav.getByRole('button',{name:'Performance analytics',exact:true}).click();
  await page.getByRole('heading',{name:'Performance analytics',exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('PASS: services navigation, 27 module links, 320/390/1440px layout, dormitory editor, workload and analytics.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
