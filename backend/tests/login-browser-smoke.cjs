const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--no-sandbox'],...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(process.env.SMS_TEST_URL||'http://127.0.0.1:8000');
  await page.locator('#signInButton:enabled').waitFor();
  for(const [width,height] of [[1440,900],[390,844],[320,568]]){
   await page.setViewportSize({width,height});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
   if(process.env.SMS_SCREENSHOT_DIR) await page.screenshot({path:process.env.SMS_SCREENSHOT_DIR+'/login-'+width+'.png',fullPage:true});
   await page.getByRole('button',{name:'Create account',exact:true}).click();
   await page.getByRole('dialog',{name:'Create account'}).waitFor();
   assert.equal(await page.locator('#registrationDialog').evaluate(e=>e.scrollWidth>e.clientWidth),false);
   if(process.env.SMS_SCREENSHOT_DIR) await page.screenshot({path:process.env.SMS_SCREENSHOT_DIR+'/register-'+width+'.png',fullPage:true});
   await page.getByRole('button',{name:'Close registration'}).click();
  }
  await page.setViewportSize({width:390,height:844});
  await page.getByRole('button',{name:'Create account'}).click();
  const dialog=page.locator('#registrationDialog');
  await dialog.getByLabel('Portal',{exact:true}).selectOption('parent');
  await dialog.getByLabel('Username',{exact:true}).fill('ui.parent.test');
  await dialog.getByLabel('Password',{exact:true}).fill('orchid-forest-135');
  await dialog.getByLabel('Confirm password',{exact:true}).fill('different-password');
  await dialog.getByRole('button',{name:'Request account'}).click();
  await dialog.getByText('Passwords do not match.').waitFor();
  await dialog.getByLabel('Confirm password',{exact:true}).fill('orchid-forest-135');
  await dialog.getByRole('button',{name:'Request account'}).click();
  await dialog.getByRole('heading',{name:'Account request received'}).waitFor();
  await dialog.getByRole('button',{name:'Back to sign in'}).click();
  await page.getByLabel('Portal',{exact:true}).selectOption('individual');
  await page.getByLabel('Username',{exact:true}).fill('ui.parent.test');
  await page.getByLabel('Password',{exact:true}).fill('orchid-forest-135');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByText('Incorrect username or password').waitFor();
  await page.getByLabel('Portal',{exact:true}).selectOption('admin');
  await page.getByLabel('Password',{exact:true}).fill('tayob');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByRole('heading',{name:'School overview'}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('PASS: desktop/mobile login and registration, no horizontal overflow, validation, pending access denied, existing login works');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
