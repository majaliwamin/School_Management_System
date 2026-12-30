/* Requires Playwright + Chromium. Run ONLY against a disposable local demo database. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1366,height:900}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',d=>d.accept());
  await page.goto('http://127.0.0.1:8000');
  await page.getByLabel('Portal',{exact:true}).selectOption('bursar');
  await page.getByLabel('Username').fill('bursar');await page.getByLabel('Password',{exact:true}).fill('tayob');
  await page.getByRole('button',{name:'Sign in'}).click();
  await page.getByRole('navigation').getByRole('button',{name:'School finance'}).click();
  await page.getByRole('button',{name:'Issue fees'}).click();
  const form=page.locator('#financeForm');
  await form.getByLabel('Learner',{exact:true}).selectOption({index:1});
  const term='UI Finance '+Date.now();
  await form.getByLabel('Term label').fill(term);
  await form.getByLabel('Fee per learner').fill('1000.50');
  await form.getByRole('button',{name:'Issue invoice(s)'}).click();
  await page.getByRole('row').filter({hasText:term}).getByRole('button',{name:'View'}).click();
  await page.getByRole('button',{name:'Record payment'}).click();
  await form.getByLabel('Received (MWK)').fill('400.25');
  await form.getByRole('button',{name:'Post payment & create receipt'}).click();
  await page.getByRole('heading',{name:/School fee receipt/}).waitFor();
  await page.getByText('MWK 400.25',{exact:true}).first().waitFor();
  await page.getByRole('button',{name:'Expenditure',exact:true}).click();
  await page.getByRole('button',{name:'Record expenditure'}).click();
  await form.getByLabel('Payee').fill('Synthetic smoke test supplier');
  await form.getByLabel('Description').fill('Demo test');
  await form.getByLabel('Amount spent (MWK)').fill('50');
  await form.getByRole('button',{name:'Post expense voucher'}).click();
  await page.getByRole('heading',{name:/Expenditure voucher/}).waitFor();
  await page.getByRole('button',{name:'Financial reports',exact:true}).click();
  await page.getByRole('button',{name:'Generate report'}).click();
  await page.getByRole('heading',{name:'Finance statement'}).waitFor();
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth),false,'mobile overflow');
  assert.deepEqual(errors,[]);
  console.log('PASS: finance browser billing, receipt, expense, report and mobile layout');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
