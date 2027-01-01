const form=document.getElementById('applicationForm'),statusText=document.getElementById('admissionsStatus'),submit=document.getElementById('submitApplication'),errorText=document.getElementById('applicationError'),receipt=document.getElementById('applicationReceipt');
let preview=false,ready=false;
const status=(msg,kind='')=>{statusText.textContent=msg;statusText.className='admission-status'+(kind?' '+kind:'')};
async function setup(){
 try{
  const r=await fetch('/api/production/admissions/public',{cache:'no-store'}),d=await r.json();
  if(!r.ok)throw new Error();
  if(!d.enabled&&!d.preview){status('Online applications are not currently open. Please contact the school for admission enquiries.','closed');return;}
  preview=d.preview===true;
  if(!d.forms.length){status('No forms are available for admission at present.','closed');return}
  for(const f of d.forms){const opt=document.createElement('option');opt.value=f.id;opt.textContent=f.name;form.elements.class_id.append(opt)}
  const year=Number(d.today.slice(0,4));
  for(let y=year;y<=year+2;y++){const opt=document.createElement('option');opt.value=String(y);opt.textContent=String(y);form.elements.academic_year.append(opt)}
  form.elements.academic_year.value=String(year);
  const day=new Date(d.today+'T00:00:00Z');day.setUTCDate(day.getUTCDate()-1);form.elements.date_of_birth.max=day.toISOString().slice(0,10);
  if(preview){status('Application preview — use fictional details only. Test submissions are not sent or stored.','preview');submit.textContent='Test application'}
  else {status('Applications are open. Complete the form and submit it for review.','open')}
  ready=true;form.classList.remove('hidden')
 }catch{status('The admissions server is unavailable. Please refresh and try again.','closed')}
}
setup();
function resetForm(){form.reset();form.elements.academic_year.selectedIndex=1;errorText.textContent=''}
function showReceipt(ref){
 document.getElementById('receiptTitle').textContent=preview?'Test application completed':'Application received';
 document.getElementById('receiptMessage').textContent=preview?'Your preview was completed. Nothing was sent to the school.':'Your application has been submitted for review.';
 document.getElementById('referenceNo').textContent=ref;
 document.getElementById('receiptInstructions').textContent=preview?'This is a sample reference, not an official application number.':'Keep this reference for enquiries about your application.';
 resetForm();form.classList.add('hidden');receipt.classList.remove('hidden');receipt.focus();
}
form.onsubmit=async e=>{
 e.preventDefault();if(!ready||submit.disabled)return;
 errorText.textContent='';submit.disabled=true;
 try{
  const data=Object.fromEntries(new FormData(form));data.class_id=Number(data.class_id);data.consent=form.elements.consent.checked;
  if(!/^\+[1-9][0-9]{7,14}$/.test(data.phone))throw new Error('Enter a valid international telephone number (e.g. +265…).');
  if(![data.first_name,data.last_name,data.guardian].every(x=>x.trim()))throw new Error('Enter the learner and guardian names.');
  if(preview){showReceipt('PREVIEW-'+Math.random().toString(36).slice(2,10).toUpperCase());return;}
  const r=await fetch('/api/production/admissions/public',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),d=await r.json();
  if(!r.ok)throw new Error(typeof d.detail==='string'?d.detail:'Check your application details.');
  showReceipt(d.application_no)
 }catch(err){errorText.textContent=err instanceof TypeError?'Unable to connect. Please try again.':err.message}
 finally{submit.disabled=false}
};
document.getElementById('printApplication').onclick=()=>window.print();
document.getElementById('printReceipt').onclick=()=>window.print();
document.getElementById('newApplication').onclick=()=>{receipt.classList.add('hidden');form.classList.remove('hidden');form.elements.first_name.focus()};
