import 'package:flutter/material.dart';
import 'api.dart';
import 'academic.dart';
import 'examinations.dart';
import 'finance.dart';
import 'timetable.dart';

void main() => runApp(const SchoolApp());
final api=SchoolApi();
const accent=Color(0xff227f76);
const schoolName='Abubaker Tayob Girls Islamic Education Center';
const schoolLocation='Salima, Malawi';
const schoolLogoAsset='assets/school-logo.png';
class SchoolApp extends StatefulWidget {
  const SchoolApp({super.key});
  @override State<SchoolApp> createState()=>_SchoolAppState();
}
class _SchoolAppState extends State<SchoolApp>{
  bool signedIn=false;
  @override void initState(){super.initState();api.onUnauthorized=(){if(mounted)setState(()=>signedIn=false);};}
  @override void dispose(){api.onUnauthorized=null;super.dispose();}
  @override Widget build(BuildContext context)=>MaterialApp(
    debugShowCheckedModeBanner:false,title:'$schoolName | School Management System',
    theme:ThemeData(useMaterial3:true,colorScheme:ColorScheme.fromSeed(seedColor:accent),scaffoldBackgroundColor:const Color(0xfff5f7fa)),
    home:signedIn?SchoolHome(onLogout:()=>setState(()=>signedIn=false)):LoginPage(onLogin:()=>setState(()=>signedIn=true)));
}
class LoginPage extends StatefulWidget{
  const LoginPage({super.key,required this.onLogin}); final VoidCallback onLogin;
  @override State<LoginPage> createState()=>_LoginPageState();
}
class _LoginPageState extends State<LoginPage>{
  final user=TextEditingController(),pass=TextEditingController(); String error='';bool busy=false;bool demo=false;String portal='admin';
  static const portals={'student':'Student','teacher':'Teacher','admin':'Administrator','headteacher':'Headteacher','bursar':'Bursar','parent':'Parent / guardian'};
  @override void initState(){super.initState();_loadDemo();}
  Future<void> _loadDemo() async {try{final h=await api.request('/health');if(mounted){api.demoMode=h['demo']==true;setState((){demo=api.demoMode;if(demo)user.text=portal;});}}catch(_){}}
  @override void dispose(){user.dispose();pass.dispose();super.dispose();}
  Future<void> login() async{
    setState((){busy=true;error='';});
    try{await api.login(demo&&portal!='individual'?portal:user.text,pass.text,portal:portal=='individual'?null:portal);if(mounted)widget.onLogin();}
    catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>Scaffold(body:Center(child:SingleChildScrollView(padding:const EdgeInsets.all(24),child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:420),child:Card(child:Padding(padding:const EdgeInsets.all(28),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    Center(child:Image.asset(schoolLogoAsset,width:110,height:110,fit:BoxFit.contain,semanticLabel:'School crest')),
    const SizedBox(height:12),
    Text(schoolName,style:Theme.of(context).textTheme.headlineSmall,textAlign:TextAlign.center),
    const SizedBox(height:6),const Text(schoolLocation,textAlign:TextAlign.center),const SizedBox(height:8),const Text('School Management System',textAlign:TextAlign.center),
    const SizedBox(height:18),Text('Portal',style:Theme.of(context).textTheme.titleSmall),
    const SizedBox(height:8),DropdownButtonFormField<String>(value:portal,isExpanded:true,decoration:const InputDecoration(border:OutlineInputBorder()),items:[...portals.entries.map((e)=>DropdownMenuItem(value:e.key,child:Text(e.value))),if(demo)const DropdownMenuItem(value:'individual',child:Text('Individual account'))],onChanged:busy?null:(value){if(value!=null)setState((){portal=value;if(demo)user.text=portal=='individual'?'':portal;error='';});}),
    const SizedBox(height:18),if(!demo||portal=='individual')... [TextField(controller:user,decoration:const InputDecoration(labelText:'Username',border:OutlineInputBorder())),const SizedBox(height:14)],
    TextField(controller:pass,obscureText:true,decoration:const InputDecoration(labelText:'Password',border:OutlineInputBorder()),onSubmitted:(_)=>busy?null:login()),
    if(error.isNotEmpty)Padding(padding:const EdgeInsets.only(top:10),child:Text(error,style:const TextStyle(color:Colors.red))),
    const SizedBox(height:20),FilledButton(onPressed:busy?null:login,child:Text(busy?'Signing in…':'Sign in'))
  ])))))));
}
class SchoolHome extends StatefulWidget{
  const SchoolHome({super.key,required this.onLogout});final VoidCallback onLogout;
  @override State<SchoolHome> createState()=>_SchoolHomeState();
}
class _SchoolHomeState extends State<SchoolHome>{
  List<Map<String,dynamic>> modules=[];int selected=0;String error='';bool loading=true;
  @override void initState(){super.initState();loadModules();}
  Future<void> loadModules() async{try{final value=await api.list('/modules');if(mounted)setState((){modules=value;loading=false;});}catch(e){if(mounted)setState((){error=e.toString();loading=false;});}}
  IconData moduleIcon(String slug)=>switch(slug){'classes'=>Icons.class_,'students'=>Icons.people_outline,'staff'=>Icons.badge_outlined,'attendance'=>Icons.how_to_reg,'fees'=>Icons.payments_outlined,'exams'=>Icons.assignment_outlined,'timetable'=>Icons.calendar_month,_=>Icons.dashboard_outlined};
  Future<void> logout() async{try{await api.logout();}catch(_){}if(mounted)widget.onLogout();}
  Future<void> changePassword() async {
    final changed=await showDialog<bool>(context:context,builder:(context)=>const PasswordDialog());
    if(changed==true){api.token=null;api.user=null;if(mounted)widget.onLogout();}
  }
  void choose(int i){setState(()=>selected=i);}
  @override Widget build(BuildContext context){
    final options=[{'slug':'dashboard','label':'Overview'},...modules,
      if(modules.any((m)=>m['slug']=='attendance'&&m['can_write']==true)) {'slug':'class_register','label':'Class register'},
      if(modules.any((m)=>m['slug']=='exams')) {'slug':'report_cards','label':'Report cards'},
      if(modules.any((m)=>m['slug']=='exams')) {'slug':'formal_exams','label':'Examinations & results'}];
    final label=options[selected]['label'].toString();
    return LayoutBuilder(builder:(context,size){
      final wide=size.maxWidth>=840&&options[selected]['slug']!='timetable';
      final nav=ListView(children:[Padding(padding:const EdgeInsets.fromLTRB(18,24,18,20),child:Row(crossAxisAlignment:CrossAxisAlignment.center,children:[Image.asset(schoolLogoAsset,width:52,height:52,fit:BoxFit.contain,semanticLabel:'School crest'),const SizedBox(width:10),const Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(schoolName,style:TextStyle(fontSize:15,fontWeight:FontWeight.bold)),SizedBox(height:6),Text(schoolLocation,style:TextStyle(fontSize:12))]))])),for(var i=0;i<options.length;i++)ListTile(leading:Icon(moduleIcon(options[i]['slug'].toString())),title:Text(options[i]['label'].toString()),selected:selected==i,onTap:(){choose(i);if(!wide)Navigator.pop(context);}),const Divider(),ListTile(title:Text('Signed in as ${api.user?['role']??''}'),dense:true),ListTile(leading:const Icon(Icons.lock_outline),title:const Text('Change password'),onTap:changePassword),ListTile(leading:const Icon(Icons.logout),title:const Text('Sign out'),onTap:logout)]);
      final body=loading?const Center(child:CircularProgressIndicator()):error.isNotEmpty?Center(child:Column(mainAxisSize:MainAxisSize.min,children:[Text(error),TextButton(onPressed:loadModules,child:const Text('Retry'))])):selected==0?const OverviewPage():options[selected]['slug']=='fees'?FinancePage(key:const ValueKey('fees'),api:api):options[selected]['slug']=='formal_exams'?ExaminationsPage(key:const ValueKey('formal_exams'),api:api):['class_register','report_cards'].contains(options[selected]['slug'])?AcademicPage(key:ValueKey(options[selected]['slug']),api:api,register:options[selected]['slug']=='class_register'):ModulePage(key:ValueKey(options[selected]['slug']),module:modules[selected-1]);
      return Scaffold(appBar:AppBar(title:Text(label),actions:[if(wide)IconButton(onPressed:logout,tooltip:'Sign out',icon:const Icon(Icons.logout))]),drawer:wide?null:Drawer(child:nav),body:Row(children:[if(wide)SizedBox(width:240,child:Material(color:Colors.white,child:nav)),if(wide)const VerticalDivider(width:1),Expanded(child:Column(children:[if(api.demoMode)Container(width:double.infinity,color:const Color(0xfffff2da),padding:const EdgeInsets.symmetric(horizontal:16,vertical:8),child:const Text('Demo mode · Fictional records only. Data may reset.',style:TextStyle(color:Color(0xff79551c)))),Expanded(child:body)]))]));
    });
  }
}
class OverviewPage extends StatefulWidget{
 const OverviewPage({super.key});@override State<OverviewPage> createState()=>_OverviewPageState();
}
class _OverviewPageState extends State<OverviewPage>{
 late Future<dynamic> future;
 @override void initState(){super.initState();future=api.request('/dashboard');}
 @override Widget build(BuildContext context)=>FutureBuilder<dynamic>(future:future,builder:(context,snap){
  if(snap.hasError)return Center(child:Column(mainAxisSize:MainAxisSize.min,children:[Text(snap.error.toString()),TextButton(onPressed:()=>setState(()=>future=api.request('/dashboard')),child:const Text('Retry'))]));
  if(!snap.hasData)return const Center(child:CircularProgressIndicator());
  final d=snap.data as Map;final fees=d['fees'] as Map?;final cards=[
    if(d.containsKey('students')) ('Learners','${d['students']}',Icons.people),
    if(d.containsKey('staff')) ('Active staff','${d['staff']}',Icons.badge),
    if(d.containsKey('classes')) ('Classes','${d['classes']}',Icons.class_),
    if(d.containsKey('attendance_today')) ('Attendance today',d['attendance_today']==null?'—':'${d['attendance_today']}%',Icons.how_to_reg)];
  final title=switch(d['role']){'teacher'=>'Class overview','student'||'parent'=>'Learner overview','bursar'=>'Finance overview',_=>'School overview'};
  return SingleChildScrollView(padding:const EdgeInsets.all(20),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
   Text(title,style:Theme.of(context).textTheme.headlineMedium),const SizedBox(height:16),
   LayoutBuilder(builder:(context,box)=>Wrap(spacing:12,runSpacing:12,children:cards.map((c)=>SizedBox(width:(box.maxWidth-(box.maxWidth>780?36:12))/(box.maxWidth>780?4:2),child:Card(child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(c.$3,color:accent),const SizedBox(height:8),Text(c.$1),Text(c.$2,style:Theme.of(context).textTheme.headlineMedium)]))))).toList())),
   if(fees!=null) const SizedBox(height:16),if(fees!=null) Card(child:ListTile(title:const Text('Fee collection'),subtitle:Text('Paid: MWK ${fees['paid']} · Outstanding: MWK ${fees['due']-fees['paid']}'))),
   if(d['lessons']!=null)const SizedBox(height:12),if(d['lessons']!=null)Card(child:Column(children:[const ListTile(title:Text('Today’s timetable',style:TextStyle(fontWeight:FontWeight.bold))),for(final l in d['lessons'])ListTile(leading:Text(l['start_time']),title:Text(l['subject']),subtitle:Text('${l['class_name']} · ${l['teacher_name']}')),if((d['lessons'] as List).isEmpty)const ListTile(title:Text('No lessons scheduled'))])),
   if(d['class_sizes']!=null)const SizedBox(height:12),if(d['class_sizes']!=null)Card(child:Column(children:[const ListTile(title:Text('Class enrolment',style:TextStyle(fontWeight:FontWeight.bold))),for(final c in d['class_sizes'])ListTile(title:Text(c['name']),subtitle:LinearProgressIndicator(value:(c['students']/c['capacity']).clamp(0.0,1.0).toDouble()),trailing:Text('${c['students']} / ${c['capacity']}'))]))
  ]));
 });
}
class ModulePage extends StatefulWidget{
 const ModulePage({super.key,required this.module});final Map<String,dynamic> module;
 @override State<ModulePage> createState()=>_ModulePageState();
}
class _ModulePageState extends State<ModulePage>{
 List<Map<String,dynamic>> rows=[],periods=[];Map<String,List<Map<String,dynamic>>> relations={};String query='',error='';bool loading=true;
 bool get canWrite=>widget.module['can_write']==true;bool get canDelete=>widget.module['can_delete']==true;
 String get slug=>widget.module['slug'];List<Map<String,dynamic>> get fields=>List<Map<String,dynamic>>.from(widget.module['fields']);
 @override void initState(){super.initState();load();}
 Future<void> load() async{try{final next=await api.list('/records/$slug');final relationData=<String,List<Map<String,dynamic>>>{};for(final f in fields){final rel=f['relation']??f['choices_from'];if(rel!=null&&!relationData.containsKey(rel))relationData[rel]=await api.list('/records/$rel');}final periodData=slug=='timetable'?List<Map<String,dynamic>>.from((await api.request('/operations/defaults'))['periods'] as List):<Map<String,dynamic>>[];if(mounted)setState((){rows=next;relations=relationData;periods=periodData;loading=false;error='';});}catch(e){if(mounted)setState((){error=e.toString();loading=false;});}}
 String relationName(Map<String,dynamic> r){
  if(r['subject']!=null&&r['day']!=null)return '${r['day']} · ${r['start_time']}–${r['end_time']} · ${r['subject']} · #${r['id']}';
  if(r['name']!=null)return '${r['name']}${r['accession']!=null?' · ${r['accession']}':r['academic_year']!=null?' · ${r['academic_year']}':''}';
  return '${r['first_name']} ${r['last_name']} · ${r['admission_no']}';
 }
 String display(Map<String,dynamic> f,dynamic value){if(f['kind']=='multirelation'){final ids=(value as List?)??[];return (relations[f['relation']]??[]).where((r)=>ids.contains(r['id'])).map(relationName).join(', ');}if(f['relation']!=null){for(final r in relations[f['relation']]??[]){if(r['id'].toString()==value.toString())return relationName(r);}return '—';}return value?.toString()??'—';}
 Future<void> edit([Map<String,dynamic>? row]) async{
  final result=await showDialog<Map<String,dynamic>>(context:context,builder:(context)=>RecordEditor(fields:fields,relations:relations,row:row,relationName:relationName,title:'${row==null?'Add':'Edit'} ${widget.module['singular']}',onSave:(data)async{await api.request('/records/$slug${row==null?'':'/${row['id']}'}',method:row==null?'POST':'PUT',body:data);}));
  if(result!=null)await load();
 }
 Future<void> remove(Map<String,dynamic> row) async{
  final yes=await showDialog<bool>(context:context,builder:(context)=>AlertDialog(title:const Text('Delete record?'),content:const Text('This action cannot be undone.'),actions:[TextButton(onPressed:()=>Navigator.pop(context,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(context,true),child:const Text('Delete'))]));
  if(yes!=true)return;try{await api.request('/records/$slug/${row['id']}',method:'DELETE');await load();}catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(e.toString())));}
 }
 @override Widget build(BuildContext context){
  if(slug=='timetable')return TimetableView(rows:rows,classes:relations['classes']??[],staff:relations['staff']??[],subjects:relations['subjects']??[],periods:periods,canWrite:canWrite,canDelete:canDelete,loading:loading,error:error,onAdd:()=>edit(),onEdit:(r)=>edit(r),onDelete:(r)=>remove(r),onReload:()=>load());
  final filtered=rows.where((r)=>fields.any((f)=>display(f,r[f['key']]).toLowerCase().contains(query.toLowerCase()))).toList();
  return Padding(padding:const EdgeInsets.all(16),child:Column(children:[
   Row(children:[Expanded(child:TextField(onChanged:(v)=>setState(()=>query=v),decoration:const InputDecoration(prefixIcon:Icon(Icons.search),hintText:'Search records',border:OutlineInputBorder()))),if(canWrite)const SizedBox(width:10),if(canWrite)FilledButton.icon(onPressed:loading?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('Add'))]),
   const SizedBox(height:14),if(loading)const LinearProgressIndicator(),
   if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
   Expanded(child:loading?const SizedBox():filtered.isEmpty?const Center(child:Text('No matching records')):ListView.builder(itemCount:filtered.length,itemBuilder:(context,i){final r=filtered[i];return Card(child:ExpansionTile(title:Text(display(fields.first,r[fields.first['key']])),subtitle:fields.length>1?Text(display(fields[1],r[fields[1]['key']])):null,children:[for(final f in fields.where((f)=>f['sensitive']!=true))ListTile(dense:true,title:Text(f['label']),trailing:FlexibleValue(value:display(f,r[f['key']]))),if(canWrite)ButtonBar(children:[TextButton(onPressed:()=>edit(r),child:const Text('Edit')),if(canDelete)TextButton(onPressed:()=>remove(r),child:const Text('Delete'))]) ]));})),
  ]));
 }
}
class FlexibleValue extends StatelessWidget{
 const FlexibleValue({super.key,required this.value});final String value;
 @override Widget build(BuildContext context)=>ConstrainedBox(constraints:const BoxConstraints(maxWidth:160),child:Text(value,maxLines:2,overflow:TextOverflow.ellipsis));
}
class RecordEditor extends StatefulWidget{
 const RecordEditor({super.key,required this.fields,required this.relations,required this.row,required this.title,required this.relationName,required this.onSave});
 final List<Map<String,dynamic>> fields;final Map<String,List<Map<String,dynamic>>> relations;final Map<String,dynamic>? row;final String title;final String Function(Map<String,dynamic>) relationName;final Future<void> Function(Map<String,dynamic>) onSave;
 @override State<RecordEditor> createState()=>_RecordEditorState();
}
class _RecordEditorState extends State<RecordEditor>{
 final form=GlobalKey<FormState>();final Map<String,dynamic> values={};String error='';bool busy=false;
 @override void initState(){super.initState();for(final f in widget.fields){values[f['key']]=f['kind']=='multirelation'?List<int>.from(widget.row?[f['key']]??[]):widget.row?[f['key']]?.toString()??f['default']?.toString()??'';}}
 Future<void> save() async{if(!form.currentState!.validate())return;form.currentState!.save();setState(()=>busy=true);try{await widget.onSave(values);if(mounted)Navigator.pop(context,values);}catch(e){if(mounted)setState((){busy=false;error=e.toString();});}}
 @override Widget build(BuildContext context)=>AlertDialog(title:Text(widget.title),content:SizedBox(width:450,child:Form(key:form,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
  for(final f in widget.fields) if(f['key']!='class_ids'||values['role']=='teacher') if(f['key']!='student_ids'||['student','parent'].contains(values['role'])) Padding(padding:const EdgeInsets.symmetric(vertical:7),child:field(f)),if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red))
 ])))),actions:[TextButton(onPressed:busy?null:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:busy?null:save,child:Text(busy?'Saving…':'Save'))]);
 Widget field(Map<String,dynamic> f){final key=f['key'] as String;final kind=f['kind'];
 if(kind=='multirelation'){
   final selected=values[key] as List<int>;
   return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(f['label']),for(final r in widget.relations[f['relation']]??[])CheckboxListTile(dense:true,controlAffinity:ListTileControlAffinity.leading,title:Text(widget.relationName(r)),value:selected.contains(r['id']),onChanged:(v)=>setState((){if(v==true){selected.add(r['id'] as int);}else{selected.remove(r['id']);}}))]);
 }
 final initial=values[key] as String;final decoration=InputDecoration(labelText:f['label'],border:const OutlineInputBorder(),helperText:kind=='date'?'YYYY-MM-DD':kind=='time'?'HH:MM':null);
 String? validator(String? v)=>f['required']==true&&(v==null||v.trim().isEmpty)?'Required':null;
 if(kind=='select'||kind=='relation'||f['choices_from']!=null){
  final choices=<String,String>{};
  if(f['choices_from']!=null){for(final r in widget.relations[f['choices_from']]??[]){if(r['status']=='Active'||r['name']==initial)choices[r['name'].toString()]=r['name'].toString();}}
  else if(kind=='relation'){for(final r in widget.relations[f['relation']]??[]){choices[r['id'].toString()]=widget.relationName(r);}}
  else{for(final o in f['options']){choices[o.toString()]=o.toString();}}
  return DropdownButtonFormField<String>(value:choices.containsKey(initial)?initial:null,isExpanded:true,decoration:decoration,items:choices.entries.map((x)=>DropdownMenuItem(value:x.key,child:Text(x.value,overflow:TextOverflow.ellipsis))).toList(),onChanged:(v)=>values[key]=v??'',validator:kind=='password'?(v)=>((widget.row==null||(v??'').isNotEmpty)&&(v??'').length<8)?'At least 8 characters':null:validator,onSaved:(v)=>values[key]=v??'');
 }
 return TextFormField(initialValue:initial,obscureText:kind=='password',decoration:decoration,keyboardType:kind=='integer'||kind=='number'?const TextInputType.numberWithOptions(decimal:true):TextInputType.text,validator:kind=='password'?(v)=>((widget.row==null||(v??'').isNotEmpty)&&(v??'').length<8)?'At least 8 characters':null:validator,onSaved:(v)=>values[key]=v??'');
 }
}

class PasswordDialog extends StatefulWidget {
 const PasswordDialog({super.key});
 @override State<PasswordDialog> createState()=>_PasswordDialogState();
}
class _PasswordDialogState extends State<PasswordDialog> {
 final current=TextEditingController(), next=TextEditingController();
 bool busy=false; String error='';
 @override void dispose(){current.dispose();next.dispose();super.dispose();}
 Future<void> save() async {
  if(next.text.length<8){setState(()=>error='Use at least 8 characters');return;}
  setState(()=>busy=true);
  try{await api.request('/auth/password',method:'POST',body:{'current_password':current.text,'new_password':next.text});if(mounted)Navigator.pop(context,true);}
  catch(e){if(mounted)setState((){busy=false;error=e.toString();});}
 }
 @override Widget build(BuildContext context)=>AlertDialog(title:const Text('Change password'),content:Column(mainAxisSize:MainAxisSize.min,children:[
  TextField(controller:current,obscureText:true,decoration:const InputDecoration(labelText:'Current password')),
  TextField(controller:next,obscureText:true,decoration:const InputDecoration(labelText:'New password (8+ characters)')),
  if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
 ]),actions:[TextButton(onPressed:busy?null:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:busy?null:save,child:const Text('Update password'))]);
}
