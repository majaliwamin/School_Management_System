import 'dart:math';
import 'package:flutter/material.dart';
import 'api.dart';

String localFinanceDate(DateTime d) => '${d.year.toString().padLeft(4,'0')}-${d.month.toString().padLeft(2,'0')}-${d.day.toString().padLeft(2,'0')}';
String fc(dynamic value)=>'MWK ${(value as num? ?? 0).toStringAsFixed(2)}';
String requestId()=>List.generate(24,(_)=>Random.secure().nextInt(16).toRadixString(16)).join();

class FinancePage extends StatefulWidget{
  const FinancePage({super.key,required this.api});
  final SchoolApi api;
  @override State<FinancePage> createState()=>_FinancePageState();
}
class _FinancePageState extends State<FinancePage>{
  Map<String,dynamic> summary={};
  List<Map<String,dynamic>> invoices=[],receipts=[],expenses=[];
  Map<String,dynamic>? report;
  String tab='Invoices',query='',error='';
  bool loading=true,arrearsOnly=false;
  SchoolApi get api=>widget.api;
  bool get write=>summary['can_write']==true;
  bool get staff=>summary['can_report']==true;
  @override void initState(){super.initState();load();}
  Future<void> load() async {
    try{
      final s=Map<String,dynamic>.from(await api.request('/finance/overview'));
      final i=await api.list('/finance/invoices'),r=await api.list('/finance/receipts');
      final e=s['can_report']==true?await api.list('/finance/expenses'):<Map<String,dynamic>>[];
      if(mounted)setState((){summary=s;invoices=i;receipts=r;expenses=e;report=null;error='';loading=false;});
    }catch(e){if(mounted)setState((){error=e.toString();loading=false;});}
  }
  Future<void> form(String title,List<FinanceField> fields,Future<void> Function(Map<String,dynamic>) save) async{
    final ok=await showDialog<bool>(context:context,builder:(_)=>FinanceDialog(title:title,fields:fields,save:save));
    if(ok==true&&mounted)await load();
  }
  FinanceField text(String name,String label,{String value='',List<String>? choices,Map<String,String>? options,bool required=true})=>FinanceField(name,label,value:value,choices:choices==null?options:{for(final c in choices)c:c},required:required);
  FinanceField amount(String name,String label,{String value=''})=>FinanceField(name,label,value:value,number:true);
  FinanceField day(String name,String label,{String? value})=>FinanceField(name,label,value:value??localFinanceDate(DateTime.now()),date:true);
  List<String> get methods=>List<String>.from(summary['methods']);
  List<FinanceField> transaction(String dateKey,String dateLabel)=>[
    day(dateKey,dateLabel),text('method','Payment method',choices:methods,value:'Cash'),
    text('reference','Reference (bank, mobile money or cheque)',required:false)];
  Future<void> issue(bool bulk) async{
    try{
      final rows=await api.list('/records/${bulk?'classes':'students'}');if(!mounted)return;
      final options={for(final r in rows.where((r)=>bulk||r['status']=='Active')) '${r['id']}':bulk?'${r['name']}':'${r['first_name']} ${r['last_name']} · ${r['admission_no']}'};
      final key=bulk?'class_id':'student_id';
      await form(bulk?'Issue fees to all active learners in a form':'Issue individual fee invoice',[
        text(key,bulk?'Form':'Learner',options:options),text('term','Term (e.g. 2027 · Term 1)'),
        amount('amount','Fee per learner (MWK)'),day('due_date','Due date')
      ],(data)async{data[key]=int.parse(data[key]);await api.request('/finance/invoices',method:'POST',body:data);});
    }catch(e){if(mounted)setState(()=>error=e.toString());}
  }
  Future<void> payment(Map<String,dynamic> x) async{
    final id=requestId();
    await form('Record payment · ${x['learner']}',[amount('amount','Amount received (MWK)'),...transaction('payment_date','Payment date')],(data)async{
      await api.request('/finance/receipts',method:'POST',body:{...data,'fee_id':x['id'],'request_id':id});
    });
  }
  Future<void> plan(Map<String,dynamic> x) async{
    final rows=List<Map<String,dynamic>>.from(x['installments']);
    final ok=await showDialog<bool>(context:context,builder:(_)=>FinancePlanDialog(api:api,invoice:x,initial:rows));
    if(ok==true&&mounted)await load();
  }
  Future<void> editInvoice(Map<String,dynamic> x) async{
    await form('Edit unpaid invoice',[text('term','Term',value:'${x['term']}'),amount('amount_due','Fee (MWK)',value:'${x['amount_due']}'),day('due_date','Due date',value:'${x['due_date']}')],(d)async{
      await api.request('/records/fees/${x['id']}',method:'PUT',body:{...d,'student_id':x['student_id'],'amount_paid':0});
    });
  }
  Future<void> deleteInvoice(Map<String,dynamic> x) async{
    final yes=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title:const Text('Delete unpaid invoice?'),content:Text('${x['learner']} · ${x['term']}'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Delete'))]));
    if(yes!=true)return;
    try{await api.request('/records/fees/${x['id']}',method:'DELETE');await load();}catch(e){if(mounted)setState(()=>error=e.toString());}
  }
  Future<void> spend() async{
    final id=requestId();
    await form('Record expenditure',[
      text('category','Category',choices:List<String>.from(summary['categories'])),text('payee','Payee'),
      text('description','Description'),amount('amount','Amount spent (MWK)'),...transaction('expense_date','Expense date')
    ],(data)async{await api.request('/finance/expenses',method:'POST',body:{...data,'request_id':id});});
  }
  Future<void> voidRecord(String kind, Map<String,dynamic> r) async=>form('Void ${r['receipt_no']??r['voucher_no']} (audit history retained)',[text('reason','Correction reason')],(data)async{await api.request('/finance/$kind/${r['id']}/void',method:'POST',body:data);});
  Future<void> generate() async{
    final now=DateTime.now();
    final ok=await showDialog<bool>(context:context,builder:(_)=>FinanceDialog(title:'Financial report',fields:[
      day('start','From',value:localFinanceDate(DateTime(now.year,now.month,1))),day('end','To')
    ],save:(d)async{
      final result=Map<String,dynamic>.from(await api.request('/finance/reports?start=${Uri.encodeQueryComponent(d['start'])}&end=${Uri.encodeQueryComponent(d['end'])}'));
      if(mounted)setState(()=>report=result);
    }));
    if(ok!=true)return;
  }
  Widget metric(String name,dynamic value)=>Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(name),const SizedBox(height:5),Text(fc(value),style:const TextStyle(fontWeight:FontWeight.bold,fontSize:18))])));
  Widget fieldRow(String label,dynamic value)=>ListTile(dense:true,title:Text(label),subtitle:Text('${value??'—'}'));
  Widget invoiceCard(Map<String,dynamic>x)=>Card(child:ExpansionTile(
    title:Text('${x['learner']} · ${x['form']}'),subtitle:Text('${x['term']} · ${x['status']}\nBalance: ${fc(x['balance'])} · Arrears: ${fc(x['arrears'])}'),
    children:[fieldRow('Admission',x['admission_no']),fieldRow('Billed / paid','${fc(x['amount_due'])} / ${fc(x['amount_paid'])}'),fieldRow('Opening credit (undated)',fc(x['opening_paid'])),
      for(final p in x['installments'])fieldRow('Instalment due ${p['due_date']}','${fc(p['amount'])} · Paid ${fc(p['paid'])} · Balance ${fc(p['balance'])}'),
      if(write)Wrap(spacing:8,children:[if(x['balance']>0)FilledButton(onPressed:()=>payment(x),child:const Text('Record payment')),TextButton(onPressed:()=>plan(x),child:const Text('Instalments')),if(x['billing_locked']!=true)TextButton(onPressed:()=>editInvoice(x),child:const Text('Edit')),if(x['billing_locked']!=true)TextButton(onPressed:()=>deleteInvoice(x),child:const Text('Delete unpaid'))])
    ]));
  Widget txCard(Map<String,dynamic>r,bool receipt)=>Card(child:ExpansionTile(title:Text('${r['receipt_no']??r['voucher_no']} · ${fc(r['amount'])}'),subtitle:Text('${r['learner']??r['payee']} · ${r['payment_date']??r['expense_date']} · ${r['status']}'),children:[
    if(receipt)fieldRow('Admission / form','${r['admission_no']} · ${r['form']}'),
    if(receipt)fieldRow('Term',r['term']),
    if(receipt)fieldRow('Balance at posting',fc(r['balance_after'])),
    if(!receipt)fieldRow('Category',r['category']),if(!receipt)fieldRow('Description',r['description']),
    fieldRow('Method and reference','${r['method']} · ${r['reference']}'),fieldRow('Recorded by',r['created_by']),
    if(r['void_date']!=null)fieldRow('Void date and reason','${r['void_date']} · ${r['void_reason']}'),
    if(write&&r['status']=='Posted')TextButton(onPressed:()=>voidRecord(receipt?'receipts':'expenses',r),child:const Text('Void (correction)'))
  ]));
  List<Widget> reportWidgets(Map<String,dynamic> r)=>[
    Text('Cash movement: ${r['start']} to ${r['end']}'),
    for(final key in ['collections','expenditure','net_cash','receipt_voids','expense_voids'])fieldRow(key.replaceAll('_',' '),fc(r['totals'][key])),
    const Text('Undated opening credits are excluded from dated cash movements. Net movement is not a bank balance.'),
    Text('Current balances as of ${r['balance_as_of']}'),
    for(final g in r['by_form_term'])fieldRow('${g['form']} · ${g['term']}','Billed ${fc(g['billed'])} · Outstanding ${fc(g['outstanding'])} · Arrears ${fc(g['arrears'])}'),
    const Text('Arrears register',style:TextStyle(fontWeight:FontWeight.bold)),
    for(final p in r['arrears'])fieldRow('${p['learner']} · ${p['form']} · ${p['term']}',fc(p['arrears'])),
    const Text('Expenditure by category',style:TextStyle(fontWeight:FontWeight.bold)),
    for(final p in r['categories'])fieldRow(p['category'],fc(p['net_expense'])),
    const Text('Dated cash transactions',style:TextStyle(fontWeight:FontWeight.bold)),
    for(final p in r['transactions'])fieldRow('${p['date']} · ${p['number']} · ${p['type']}','${p['party']} · ${fc(p['cash_change'])}')
  ];
  @override Widget build(BuildContext context){
    if(loading)return const Center(child:CircularProgressIndicator());
    if(summary.isEmpty)return Center(child:Column(mainAxisSize:MainAxisSize.min,children:[Text(error),TextButton(onPressed:load,child:const Text('Retry'))]));
    final tabs=['Invoices','Receipts',if(staff)'Expenditure',if(staff)'Reports'];final t=summary['totals'];
    final filtered=invoices.where((x)=>(!arrearsOnly||x['arrears']>0)&&('${x['learner']} ${x['term']} ${x['form']} ${x['admission_no']}').toLowerCase().contains(query.toLowerCase()));
    return RefreshIndicator(onRefresh:load,child:ListView(padding:const EdgeInsets.all(16),children:[
      const Text('School finance · MWK',style:TextStyle(fontSize:22,fontWeight:FontWeight.bold)),
      Wrap(spacing:6,runSpacing:6,children:[for(final entry in [('Billed','billed'),('Paid','paid'),('Outstanding','outstanding'),('Arrears','arrears')])metric(entry.$1,t[entry.$2])]),
      const SizedBox(height:12),Wrap(spacing:8,children:[for(final name in tabs)ChoiceChip(label:Text(name),selected:tab==name,onSelected:(_)=>setState(()=>tab=name))]),
      if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
      if(tab=='Invoices')...[
        Text('Opening credits: ${fc(t['opening_paid'])} (undated historical paid totals)'),
        if(write)Wrap(spacing:8,children:[FilledButton(onPressed:()=>issue(false),child:const Text('Issue individual fee')),OutlinedButton(onPressed:()=>issue(true),child:const Text('Bill a form'))]),
        TextField(onChanged:(v)=>setState(()=>query=v),decoration:const InputDecoration(labelText:'Search learner, term, form or admission')),
        CheckboxListTile(title:const Text('Arrears only'),value:arrearsOnly,onChanged:(v)=>setState(()=>arrearsOnly=v??false)),
        for(final x in filtered)invoiceCard(x),if(filtered.isEmpty)const Text('No matching invoices.')
      ],
      if(tab=='Receipts')...[for(final r in receipts)txCard(r,true),if(receipts.isEmpty)const Text('No dated receipts yet. Opening credits have no receipt.')],
      if(tab=='Expenditure')...[if(write)FilledButton(onPressed:spend,child:const Text('Record expenditure')),for(final r in expenses)txCard(r,false),if(expenses.isEmpty)const Text('No expenses recorded.')],
      if(tab=='Reports')...[FilledButton(onPressed:generate,child:const Text('Generate date-filtered report')),if(report!=null)...reportWidgets(report!),const Text('Print / PDF and CSV exports are available in the responsive web app.')]
    ]));
  }
}

class FinanceField{
  const FinanceField(this.name,this.label,{this.value='',this.choices,this.required=true,this.number=false,this.date=false});
  final String name,label,value;final Map<String,String>? choices;final bool required,number,date;
}
class FinanceDialog extends StatefulWidget{
  const FinanceDialog({super.key,required this.title,required this.fields,required this.save});
  final String title;final List<FinanceField> fields;final Future<void> Function(Map<String,dynamic>) save;
  @override State<FinanceDialog> createState()=>_FinanceDialogState();
}
class _FinanceDialogState extends State<FinanceDialog>{
 final key=GlobalKey<FormState>();final values=<String,dynamic>{};bool busy=false;String error='';
 @override void initState(){super.initState();for(final f in widget.fields)values[f.name]=f.value;}
 Future<void> save()async{
   if(!key.currentState!.validate())return;key.currentState!.save();setState(()=>busy=true);
   try{await widget.save(Map<String,dynamic>.from(values));if(mounted)Navigator.pop(context,true);}
   catch(e){if(mounted)setState((){busy=false;error=e.toString();});}
 }
 @override Widget build(BuildContext context)=>PopScope(canPop:!busy,child:AlertDialog(title:Text(widget.title),content:SizedBox(width:440,child:SingleChildScrollView(child:Form(key:key,child:Column(mainAxisSize:MainAxisSize.min,children:[
   for(final f in widget.fields)Padding(padding:const EdgeInsets.only(bottom:12),child:f.choices!=null?DropdownButtonFormField<String>(
     value:f.choices!.containsKey(values[f.name])?values[f.name] as String:null,isExpanded:true,items:[for(final e in f.choices!.entries)DropdownMenuItem(value:e.key,child:Text(e.value,overflow:TextOverflow.ellipsis))],
     onChanged:busy?null:(v)=>values[f.name]=v,validator:(v)=>f.required&&(v==null||v.isEmpty)?'Required':null,decoration:InputDecoration(labelText:f.label)
   ):TextFormField(initialValue:f.value,enabled:!busy,keyboardType:f.number?const TextInputType.numberWithOptions(decimal:true):TextInputType.text,
     decoration:InputDecoration(labelText:f.label,helperText:f.date?'YYYY-MM-DD':null),validator:(v)=>f.required&&(v==null||v.trim().isEmpty)?'Required':null,onSaved:(v)=>values[f.name]=v??'')),
   if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red))
 ])))),actions:[TextButton(onPressed:busy?null:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:busy?null:save,child:Text(busy?'Saving…':'Confirm'))]));
}
class FinancePlanDialog extends StatefulWidget{
 const FinancePlanDialog({super.key,required this.api,required this.invoice,required this.initial});
 final SchoolApi api;final Map<String,dynamic> invoice;final List<Map<String,dynamic>> initial;
 @override State<FinancePlanDialog> createState()=>_FinancePlanDialogState();
}
class _FinancePlanDialogState extends State<FinancePlanDialog>{
 final rows=<List<TextEditingController>>[];bool busy=false;String error='';
 void add([String date='',String amount=''])=>rows.add([TextEditingController(text:date),TextEditingController(text:amount)]);
 @override void initState(){super.initState();for(final r in widget.initial)add('${r['due_date']}','${r['amount']}');}
 @override void dispose(){for(final row in rows){for(final c in row)c.dispose();}super.dispose();}
 void remove(int i){final r=rows.removeAt(i);for(final c in r)c.dispose();}
 Future<void> save()async{setState(()=>busy=true);try{
   await widget.api.request('/finance/invoices/${widget.invoice['id']}/installments',method:'PUT',body:{'installments':[for(final r in rows){'due_date':r[0].text,'amount':r[1].text}]});
   if(mounted)Navigator.pop(context,true);
 }catch(e){if(mounted)setState((){busy=false;error=e.toString();});}}
 @override Widget build(BuildContext context)=>PopScope(canPop:!busy,child:AlertDialog(title:const Text('Instalment plan'),content:SizedBox(width:420,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
    Text('Total must match ${fc(widget.invoice['amount_due'])}. Remove all rows to restore a single due date.'),
    for(int i=0;i<rows.length;i++)Column(key:ObjectKey(rows[i]),children:[TextField(controller:rows[i][0],enabled:!busy,decoration:const InputDecoration(labelText:'Due date (YYYY-MM-DD)')),TextField(controller:rows[i][1],enabled:!busy,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Amount (MWK)')),TextButton(onPressed:busy?null:()=>setState(()=>remove(i)),child:const Text('Remove instalment'))]),
    if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
    TextButton(onPressed:busy||rows.length>=24?null:()=>setState(()=>add()),child:const Text('Add instalment'))
 ]))),actions:[TextButton(onPressed:busy?null:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:busy?null:save,child:const Text('Save plan'))]));
}
