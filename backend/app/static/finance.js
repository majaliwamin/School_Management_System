/* Dedicated finance workspace, mounted for the existing fees navigation item. */
async function financePage() {
  const root=document.createElement('div');root.className='finance-workspace';
  $('content').replaceChildren(root);
  const here=()=>active==='fees'&&currentUser&&root.isConnected;
  const req=(path,method='GET',body)=>api('/finance'+path,{method,...(body===undefined?{}:{body:JSON.stringify(body)})});
  const opt=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
  const cash=value=>money(value??0);
  const amountField=(name,label,value='',max='1000000000000')=>'<label>'+label+'<input name="'+name+'" type="number" min="0.01" max="'+max+'" step="0.01" required value="'+esc(value)+'"></label>';
  const dateField=(name,label,value=localDate(),past=false)=>'<label>'+label+'<input name="'+name+'" type="date" required value="'+esc(value)+'"'+(past?' max="'+localDate()+'"':'')+'></label>';
  const input=(name,label,value='',required=true,max=160)=>'<label>'+label+'<input name="'+name+'" maxlength="'+max+'" '+(required?'required ':'')+'value="'+esc(value)+'"></label>';
  const select=(name,label,choices)=>'<label>'+label+'<select name="'+name+'" required>'+choices+'</select></label>';
  const table=(heads,rows)=>'<div class="table-scroll"><table class="records"><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+(rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')||'<tr><td colspan="'+heads.length+'" class="empty">No records found.</td></tr>')+'</tbody></table></div>';
  const badge=status=>'<span class="pill '+(['Overdue','Voided'].includes(status)?'red':status==='Part paid'?'warn':'')+'">'+esc(status)+'</span>';
  const guid=()=>typeof crypto!=='undefined'&&typeof crypto.randomUUID==='function'?crypto.randomUUID():Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)+'-'+Math.random().toString(36).slice(2);
  let billingDefaults={fee_templates:[]};
  let summary, invoices=[],receipts=[],expenses=[],tab='invoices',studentRows=[],classRows=[],selectedId=null;
  let reportRange={start:localDate().slice(0,7)+'-01',end:localDate()},report=null,search='',term='',form='',onlyArrears=false;
  root.innerHTML='<div class="page-heading"><div><h1>School finance</h1><p>Fees, instalments and transaction records · MWK</p></div></div><div id="financeTotals" class="stats finance-stats"></div><div id="financeTabs" class="finance-tabs" role="group" aria-label="Finance sections"></div><p id="financeError" class="error" role="alert"></p><div id="financeEditor"></div><div id="financeBody"></div><div id="financeDetail"></div>';
  const $f=id=>root.querySelector('#'+id);
  const body=$f('financeBody'), detail=$f('financeDetail'), editor=$f('financeEditor');
  const fail=e=>{if(here())$f('financeError').textContent=e.message||String(e)};
  const lock=async(btn,fn)=>{if(btn.disabled)return;btn.disabled=true;$f('financeError').textContent='';try{await fn()}catch(e){fail(e)}finally{btn.disabled=false}};
  function cards(){
    const t=summary.totals;
    $f('financeTotals').innerHTML=[
      stat('Total billed',cash(t.billed),'All terms','fees'),stat('Total paid',cash(t.paid),'Includes opening credits','fees'),
      stat('Outstanding',cash(t.outstanding),'Unpaid billed fees','fees'),stat('Arrears',cash(t.arrears),summary.overdue_count+' overdue invoice(s)','fees')
    ].join('');
  }
  function tabs(){
    const items=[['invoices','Fee invoices'],['receipts','Receipts'],...(summary.can_report?[['expenses','Expenditure'],['reports','Financial reports']]:[])];
    $f('financeTabs').innerHTML=items.map(([id,label])=>'<button type="button" class="secondary '+(tab===id?'finance-active':'')+'" data-tab="'+id+'" aria-pressed="'+(tab===id)+'">'+label+'</button>').join('');
    $f('financeTabs').querySelectorAll('button').forEach(btn=>btn.onclick=()=>{tab=btn.dataset.tab;selectedId=null;detail.replaceChildren();editor.replaceChildren();$f('financeError').textContent='';render()});
  }
  async function reload(){
    const [s,i,r]=await Promise.all([req('/overview'),req('/invoices'),req('/receipts')]);
    if(!here())return;summary=s;invoices=i;receipts=r;report=null;
    if(summary.can_report){const e=await req('/expenses');if(!here())return;expenses=e}
    if(here()){cards();tabs();render();if(selectedId!==null&&tab==='invoices')showInvoice(selectedId)}
  }
  function action(id,text){return '<button class="row-btn" type="button" data-fin-id="'+Number(id)+'">'+text+'</button>'}
  function render(){if(!here())return;tabs();if(tab==='invoices')renderInvoices();else if(tab==='receipts')renderReceipts();else if(tab==='expenses')renderExpenses();else renderReports()}
  function renderInvoices(){
    body.innerHTML='<section class="panel"><div class="panel-heading"><div><h2>Term fee invoices</h2><p class="subtle">Opening credits: '+cash(summary.totals.opening_paid)+' · historical totals without receipt dates.</p></div>'+(summary.can_write?'<button class="primary" id="issueFee">＋ Issue fees</button>':'')+'</div><div class="finance-filters"><label>Search learner or admission number<input id="financeSearch" type="search" value="'+esc(search)+'" placeholder="Search invoices"></label><label>Term<select id="feeTerm">'+opt('','All terms')+[...new Set(invoices.map(x=>x.term))].sort().map(x=>opt(x,x)).join('')+'</select></label><label>Form<select id="feeForm">'+opt('','All forms')+[...new Set(invoices.map(x=>x.form))].sort().map(x=>opt(x,x)).join('')+'</select></label><label class="finance-check"><input id="onlyArrears" type="checkbox" '+(onlyArrears?'checked':'')+'> Arrears only</label></div><div id="invoiceTable"></div></section>';
    $f('feeTerm').value=term;$f('feeForm').value=form;
    const draw=()=>{search=$f('financeSearch').value;term=$f('feeTerm').value;form=$f('feeForm').value;onlyArrears=$f('onlyArrears').checked;
      const rows=invoices.filter(x=>(!term||x.term===term)&&(!form||x.form===form)&&(!onlyArrears||x.arrears>0)&&(x.learner+' '+x.admission_no).toLowerCase().includes(search.toLowerCase()));
      $f('invoiceTable').innerHTML='<p class="subtle">'+rows.length+' invoice(s)</p>'+table(['Learner','Term / form','Billed','Paid','Balance','Arrears','Status',''],rows.map(x=>['<b>'+esc(x.learner)+'</b><div class="subtle">'+esc(x.admission_no)+'</div>',esc(x.term)+'<div class="subtle">'+esc(x.form)+'</div>',cash(x.amount_due),cash(x.amount_paid),cash(x.balance),cash(x.arrears),badge(x.status),action(x.id,'View')]));
      $f('invoiceTable').querySelectorAll('[data-fin-id]').forEach(btn=>btn.onclick=()=>showInvoice(Number(btn.dataset.finId)));
    };
    $f('financeSearch').oninput=draw;$f('feeTerm').onchange=draw;$f('feeForm').onchange=draw;$f('onlyArrears').onchange=draw;draw();
    if(summary.can_write)$f('issueFee').onclick=e=>lock(e.currentTarget,async()=>{[studentRows,classRows,billingDefaults]=await Promise.all([api('/records/students'),api('/records/classes'),api('/operations/defaults')]);if(here())issueForm()});
  }
  function formPanel(title,fields,submit,handler){
    editor.innerHTML='<section class="panel finance-editor"><div class="panel-heading"><h2>'+esc(title)+'</h2><button type="button" class="row-btn" id="closeFinanceEditor">Cancel</button></div><form id="financeForm"><div class="finance-form-grid">'+fields+'</div><p id="financeFormError" class="error" role="alert"></p><button class="primary" type="submit">'+esc(submit)+'</button></form></section>';
    $f('closeFinanceEditor').onclick=()=>editor.replaceChildren();
    const form=$f('financeForm'),btn=form.querySelector('[type=submit]');
    form.onsubmit=async e=>{e.preventDefault();if(btn.disabled)return;btn.disabled=true;$f('financeFormError').textContent='';try{await handler(Object.fromEntries(new FormData(form)),form)}catch(err){if(form.isConnected)$f('financeFormError').textContent=err.message||String(err)}finally{btn.disabled=false}};
    editor.scrollIntoView({behavior:'smooth',block:'start'});return form;
  }
  function issueForm(){
    const target=select('target','Bill to',opt('student','Individual learner')+opt('class','All active learners in a form'));
    const student=select('student_id','Learner',opt('','Select learner')+studentRows.filter(x=>x.status==='Active').map(x=>opt(x.id,x.first_name+' '+x.last_name+' · '+x.admission_no)).join(''));
    const klass=select('class_id','Form',opt('','Select form')+classRows.map(x=>opt(x.id,x.name)).join(''));
    const templates=billingDefaults.fee_templates.length?'<label>Fee template (optional)<select id="feeTemplateChoice">'+opt('','Custom fee')+billingDefaults.fee_templates.map(t=>opt(t.id,t.form+' · '+t.academic_year+' · '+t.term_name+' · '+cash(t.amount))).join('')+'</select></label>':'';
    const issueEditor=formPanel('Issue school fees',target+student+klass+templates+input('term','Term label (e.g. 2027 · Term 1)','',true,120)+amountField('amount','Fee per learner (MWK)')+dateField('due_date','Due date'),'Issue invoice(s)',async(data)=>{
      if(data.target==='class'&&!confirm('Issue this amount to every active learner in the selected form? Existing invoices for the term will be skipped.'))return;
      const result=await req('/invoices','POST',{term:data.term,amount:data.amount,due_date:data.due_date,...(data.target==='class'?{class_id:Number(data.class_id)}:{student_id:Number(data.student_id)})});
      if(!here())return;editor.replaceChildren();toast(result.created+' issued · '+result.skipped+' duplicates skipped');search='';term='';form='';onlyArrears=false;await reload();
    });
    const sync=()=>{for(const [name,show] of [['student_id',issueEditor.elements.target.value==='student'],['class_id',issueEditor.elements.target.value==='class']]){issueEditor.elements[name].disabled=!show;issueEditor.elements[name].parentElement.classList.toggle('hidden',!show)}};
    issueEditor.elements.target.onchange=sync;sync();
    const template=issueEditor.querySelector('#feeTemplateChoice');
    if(template)template.onchange=()=>{const t=billingDefaults.fee_templates.find(x=>String(x.id)===template.value);if(!t)return;issueEditor.elements.target.value='class';sync();issueEditor.elements.class_id.value=String(t.class_id);issueEditor.elements.term.value=t.academic_year+' · '+t.term_name;issueEditor.elements.amount.value=t.amount;issueEditor.elements.due_date.value=t.due_date;};

  }
  function showInvoice(id){
    const x=invoices.find(i=>i.id===id);if(!x)return;selectedId=id;
    const related=receipts.filter(r=>r.fee_id===id);
    detail.innerHTML='<section class="panel"><div class="panel-heading"><div><h2>'+esc(x.learner)+'</h2><p class="subtle">'+esc(x.admission_no+' · '+x.form+' · '+x.term)+'</p></div><button type="button" id="closeInvoice" class="row-btn">Close</button></div><div class="finance-summary">'+[['Billed',x.amount_due],['Paid',x.amount_paid],['Balance',x.balance],['Arrears',x.arrears]].map(([l,v])=>'<div><span class="subtle">'+l+'</span><b>'+cash(v)+'</b></div>').join('')+'</div><p class="subtle">Opening credit: '+cash(x.opening_paid)+'. Instalments allocate payments to the earliest due date first; overdue amounts are those unpaid after their due date.</p><div class="finance-actions">'+(summary.can_write?(x.balance>0?'<button id="postReceipt" class="primary">Record payment</button>':'')+'<button id="planFee" class="secondary">Manage instalments</button>'+(!x.billing_locked?'<button id="editFee" class="secondary">Edit invoice</button><button id="deleteFee" class="row-btn delete">Delete unpaid invoice</button>':''):'')+'</div><h3>Instalment schedule</h3>'+table(['Due date','Amount','Paid','Balance','Status'],x.installments.map(i=>[esc(i.due_date),cash(i.amount),cash(i.paid),cash(i.balance),badge(i.overdue?'Overdue':i.balance?'Unpaid':'Paid')]))+'<h3>Receipt history</h3>'+table(['Receipt','Date','Amount','Status',''],related.map(r=>[esc(r.receipt_no),esc(r.payment_date),cash(r.amount),badge(r.status),action(r.id,'Receipt')]))+'</section><div id="receiptDetail"></div>';
    $f('closeInvoice').onclick=()=>{selectedId=null;detail.replaceChildren();editor.replaceChildren()};
    detail.querySelectorAll('[data-fin-id]').forEach(b=>b.onclick=()=>showReceipt(Number(b.dataset.finId),$f('receiptDetail')));
    if(summary.can_write){
      if($f('postReceipt'))$f('postReceipt').onclick=()=>paymentForm(x);
      $f('planFee').onclick=()=>planForm(x);
      if($f('editFee'))$f('editFee').onclick=()=>editInvoice(x);
      if($f('deleteFee'))$f('deleteFee').onclick=e=>lock(e.currentTarget,async()=>{if(!confirm('Delete this unpaid invoice?'))return;await api('/records/fees/'+id,{method:'DELETE'});if(here()){selectedId=null;detail.replaceChildren();toast('Invoice deleted');await reload()}});
    }
    detail.scrollIntoView({behavior:'smooth',block:'start'});
  }
  function editInvoice(x){
    formPanel('Edit unpaid invoice',input('term','Term',x.term,true,120)+amountField('amount_due','Amount billed (MWK)',x.amount_due)+dateField('due_date','Due date',x.due_date),'Save invoice',async(data)=>{
      await api('/records/fees/'+x.id,{method:'PUT',body:JSON.stringify({...data,student_id:x.student_id,amount_paid:0})});
      if(here()){editor.replaceChildren();toast('Invoice updated');await reload()}
    });
  }
  function paymentFields(firstDate,label){return dateField(firstDate,label,localDate(),true)+select('method','Payment method',summary.methods.map(m=>opt(m,m)).join(''))+input('reference','Transaction reference (required for bank, mobile money or cheque)','',false,100)}
  function paymentForm(x){
    const requestId=guid();
    formPanel('Record payment · '+x.learner,amountField('amount','Received (MWK)','',x.balance)+paymentFields('payment_date','Payment date'),'Post payment & create receipt',async(data)=>{
      const r=await req('/receipts','POST',{...data,fee_id:x.id,request_id:requestId});
      if(here()){editor.replaceChildren();toast('Payment recorded · '+r.receipt_no);await reload();if(here()&&$f('receiptDetail'))showReceipt(r.id,$f('receiptDetail'))}
    });
  }
  function planForm(x){
    editor.innerHTML='<section class="panel finance-editor"><div class="panel-heading"><div><h2>Instalment plan</h2><p class="subtle">Total must match '+cash(x.amount_due)+'. Leave no rows to restore the original due date.</p></div><button class="row-btn" id="closeFinanceEditor">Cancel</button></div><form id="planForm"><div id="planRows"></div><p id="financeFormError" role="alert" class="error"></p><div class="finance-actions"><button class="secondary" type="button" id="addInstalment">＋ Add instalment</button><button class="secondary" type="button" id="clearInstalments">Use single due date</button><button class="primary" type="submit">Save plan</button></div></form></section>';
    const rows=$f('planRows');const add=i=>{if(rows.children.length>=24)return;const r=document.createElement('div');r.className='finance-plan-row';r.innerHTML=dateField('due_date','Due date',i.due_date??x.due_date)+amountField('amount','Amount (MWK)',i.amount??'')+'<button type="button" class="row-btn delete">Remove</button>';r.querySelector('button').onclick=()=>r.remove();rows.append(r)};
    (x.custom_plan?x.installments:[{due_date:x.due_date,amount:x.amount_due}]).forEach(add);
    $f('closeFinanceEditor').onclick=()=>editor.replaceChildren();$f('addInstalment').onclick=()=>add({});$f('clearInstalments').onclick=()=>rows.replaceChildren();
    $f('planForm').onsubmit=e=>{e.preventDefault();const btn=e.target.querySelector('[type=submit]');lock(btn,async()=>{
      const installments=[...rows.children].map(r=>({due_date:r.querySelector('[name=due_date]').value,amount:r.querySelector('[name=amount]').value}));
      if(!confirm('Save the revised due-date schedule? This may change arrears.'))return;
      await req('/invoices/'+x.id+'/installments','PUT',{installments});if(here()){editor.replaceChildren();toast('Instalment plan saved');await reload()}
    })};editor.scrollIntoView({behavior:'smooth',block:'start'});
  }
  function renderReceipts(){
    body.innerHTML='<section class="panel"><div class="panel-heading"><div><h2>Payment receipts</h2><p class="subtle">Posted and voided receipts. Opening credits have no invented receipt.</p></div></div>'+table(['Receipt','Learner','Date','Method','Amount','Status',''],receipts.map(r=>[esc(r.receipt_no),esc(r.learner),esc(r.payment_date),esc(r.method),cash(r.amount),badge(r.status),action(r.id,'View')]))+'</section>';
    body.querySelectorAll('[data-fin-id]').forEach(b=>b.onclick=()=>showReceipt(Number(b.dataset.finId),detail));
  }
  function printable(box,title,content){
    box.innerHTML='<section class="panel finance-print-panel"><div class="finance-actions no-fin-print"><button class="row-btn" data-fin-close>Close</button><button class="secondary" data-fin-print>Print / save PDF</button></div><article class="finance-printable"><header>'+schoolDocumentBrand()+'<h2>'+esc(title)+'</h2>'+(demoMode?'<p class="finance-demo-text">DEMO · Fictional transaction — not an official school document</p>':'')+'</header>'+content+'</article></section>';
    box.querySelector('[data-fin-close]').onclick=()=>box.replaceChildren();
    box.querySelector('[data-fin-print]').onclick=()=>{const target=box.querySelector('.finance-printable');const print=document.createElement('div');print.id='financePrintTarget';print.append(target.cloneNode(true));document.body.append(print);document.body.classList.add('finance-print');try{window.print()}finally{document.body.classList.remove('finance-print');print.remove()}};
    box.scrollIntoView({behavior:'smooth',block:'start'});
  }
  function showReceipt(id,box){
    const r=receipts.find(p=>p.id===id);if(!r)return;
    printable(box,'School fee receipt · '+r.receipt_no,'<div class="finance-summary"><div><span class="subtle">Amount received</span><b>'+cash(r.amount)+'</b></div><div><span class="subtle">Status</span><b>'+esc(r.status)+'</b></div></div>'+table(['Details','Value'],[['Learner',esc(r.learner)],['Admission / form',esc(r.admission_no+' · '+r.form)],['Term',esc(r.term)],['Payment date',esc(r.payment_date)],['Method',esc(r.method)],['Reference',esc(r.reference||'—')],['Invoice amount at posting',cash(r.amount_billed)],['Remaining balance at posting',cash(r.balance_after)],['Recorded by',esc(r.created_by)],...(r.void_date?[['Voided on',esc(r.void_date)],['Reason',esc(r.void_reason)]]:[])])+'<p class="subtle">Balance shown is the historical balance at posting, not a current statement.</p>');
    if(summary.can_write&&r.status==='Posted'){const btn=document.createElement('button');btn.className='row-btn delete no-fin-print';btn.textContent='Void receipt';box.querySelector('.finance-actions').append(btn);btn.onclick=()=>voidForm('receipts',r.id,r.receipt_no)}
  }
  function voidForm(kind,id,number){
    formPanel('Void '+number,input('reason','Reason for correction','',true,250),'Confirm void',async(data)=>{
      if(!confirm('Void this record? The original transaction remains in the audit trail. No money will be transferred.'))return;
      await req('/'+kind+'/'+id+'/void','POST',data);
      if(here()){editor.replaceChildren();detail.replaceChildren();toast('Transaction voided');await reload()}
    });
  }
  function renderExpenses(){
    body.innerHTML='<section class="panel"><div class="panel-heading"><div><h2>Expenditure</h2><p class="subtle">Record money actually spent. No payments are initiated here.</p></div>'+(summary.can_write?'<button class="primary" id="newExpense">＋ Record expenditure</button>':'')+'</div>'+table(['Voucher','Date','Category','Payee','Amount','Status',''],expenses.map(r=>[esc(r.voucher_no),esc(r.expense_date),esc(r.category),esc(r.payee),cash(r.amount),badge(r.status),action(r.id,'View')]))+'</section>';
    body.querySelectorAll('[data-fin-id]').forEach(b=>b.onclick=()=>showExpense(Number(b.dataset.finId)));
    if(summary.can_write)$f('newExpense').onclick=()=>{
      const requestId=guid();
      formPanel('Record expenditure',select('category','Category',summary.categories.map(c=>opt(c,c)).join(''))+input('payee','Payee','',true,120)+input('description','Description','',true,250)+amountField('amount','Amount spent (MWK)')+paymentFields('expense_date','Expense date'),'Post expense voucher',async data=>{
        const r=await req('/expenses','POST',{...data,request_id:requestId});if(here()){editor.replaceChildren();toast('Expense recorded · '+r.voucher_no);await reload();if(here())showExpense(r.id)}
      });
    }
  }
  function showExpense(id){
    const r=expenses.find(p=>p.id===id);if(!r)return;
    printable(detail,'Expenditure voucher · '+r.voucher_no,table(['Details','Value'],[['Status',esc(r.status)],['Amount',cash(r.amount)],['Date',esc(r.expense_date)],['Category',esc(r.category)],['Payee',esc(r.payee)],['Description',esc(r.description)],['Method',esc(r.method)],['Reference',esc(r.reference||'—')],['Recorded by',esc(r.created_by)],...(r.void_date?[['Voided on',esc(r.void_date)],['Reason',esc(r.void_reason)]]:[])]));
    if(summary.can_write&&r.status==='Posted'){const btn=document.createElement('button');btn.className='row-btn delete no-fin-print';btn.textContent='Void voucher';detail.querySelector('.finance-actions').append(btn);btn.onclick=()=>voidForm('expenses',id,r.voucher_no)}
  }
  function reportContent(r){
    return '<p class="subtle">Cash movements from '+esc(r.start)+' to '+esc(r.end)+' inclusive. Outstanding and arrears are current as of '+esc(r.balance_as_of)+', across all terms.</p><div class="finance-summary">'+[['Net fee collections',r.totals.collections],['Net expenditure',r.totals.expenditure],['Net cash movement',r.totals.net_cash],['Current arrears',r.balances.arrears]].map(([l,v])=>'<div><span class="subtle">'+l+'</span><b>'+cash(v)+'</b></div>').join('')+'</div><h3>Cash movement breakdown</h3>'+table(['Description','MWK'],[['Receipt postings',cash(r.totals.receipts)],['Receipt reversals',cash(r.totals.receipt_voids)],['Expense postings',cash(r.totals.expenses_posted)],['Expense reversals',cash(r.totals.expense_voids)],['Net movement',cash(r.totals.net_cash)]])+'<p class="subtle">Opening credits ('+cash(r.balances.opening_paid)+') are excluded from cash movements because their dates are unknown. Net cash movement is not a bank balance or profit figure.</p><h3>Expenditure by category</h3>'+table(['Category','Net expense'],r.categories.map(c=>[esc(c.category),cash(c.net_expense)]))+'<h3>Current balances by form and term</h3>'+table(['Term','Form','Billed','Paid','Outstanding','Arrears'],r.by_form_term.map(x=>[esc(x.term),esc(x.form),cash(x.billed),cash(x.paid),cash(x.outstanding),cash(x.arrears)]))+'<h3>Arrears register</h3>'+table(['Learner','Admission','Form','Term','Arrears','Balance'],r.arrears.map(x=>[esc(x.learner),esc(x.admission_no),esc(x.form),esc(x.term),cash(x.arrears),cash(x.balance)]))+'<h3>Cash transactions in period</h3>'+table(['Date','Type','Number','Party','Cash movement'],r.transactions.map(x=>[esc(x.date),esc(x.type),esc(x.number),esc(x.party),cash(x.cash_change)]));
  }
  function renderReports(){
    body.innerHTML='<section class="panel"><div class="panel-heading"><h2>Financial reports</h2></div><form id="reportFilter" class="finance-filters">'+dateField('start','From',reportRange.start,true)+dateField('end','To',reportRange.end,true)+'<button type="submit" class="primary">Generate report</button></form></section>';
    const f=$f('reportFilter');f.onsubmit=e=>{e.preventDefault();lock(e.target.querySelector('[type=submit]'),async()=>{
      reportRange=Object.fromEntries(new FormData(f));const r=await req('/reports?'+new URLSearchParams(reportRange));if(here()&&tab==='reports'){report=r;drawReport()}
    })};if(report)drawReport();
  }
  function drawReport(){
    printable(detail,'Finance statement',reportContent(report));
    const download=document.createElement('button');download.className='secondary no-fin-print';download.textContent='Export transactions CSV';detail.querySelector('.finance-actions').append(download);
    const reportData=report;
    download.onclick=()=>{
      const csvCell=value=>{let v=String(value??'');if(typeof value!=='number'&&/^[\s]*[=+\-@]/.test(v))v="'"+v;return '"'+v.replaceAll('"','""')+'"'};
      const lines=[['Date','Type','Number','Party','Cash movement (MWK)'],...reportData.transactions.map(x=>[x.date,x.type,x.number,x.party,x.cash_change])];
      const blob=new Blob([lines.map(line=>line.map(csvCell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8;'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='school-finance-'+reportData.start+'-to-'+reportData.end+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    };
  }
  try{await reload()}catch(e){fail(e)}
}
