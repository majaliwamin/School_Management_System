import 'package:flutter/material.dart';
import 'api.dart';

class ExaminationsPage extends StatefulWidget {
  const ExaminationsPage({super.key,required this.api});
  final SchoolApi api;
  @override State<ExaminationsPage> createState()=>_ExaminationsPageState();
}

class _ExaminationsPageState extends State<ExaminationsPage>{
  List<Map<String,dynamic>> sessions=[];
  Map<String,dynamic>? detail;
  bool busy=true;
  String error='';
  int? paperId;
  final statuses=<int,String>{}, scores=<int,String>{};
  bool get manager=>['admin','headteacher'].contains(widget.api.user?['role']);
  bool get staff=>manager||widget.api.user?['role']=='teacher';
  SchoolApi get api=>widget.api;
  @override void initState(){super.initState();load();}
  Future<void> run(Future<void> Function() fn) async{
    setState((){busy=true;error='';});
    try{await fn();}catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> load()async{
    await run(()async{
      final rows=await api.list('/examinations/sessions');
      if(mounted)setState(()=>sessions=rows);
    });
  }
  Future<void> open(int id)async{
    await run(()async{
      final d=Map<String,dynamic>.from(await api.request('/examinations/sessions/$id'));
      if(mounted)setState((){detail=d;final papers=d['papers'] as List;paperId=papers.isEmpty?null:papers.first['id'] as int;syncMarks();});
    });
  }
  void syncMarks(){
    statuses.clear();scores.clear();
    for(final l in (detail?['learners'] as List?)??[]){
      final p=(l['papers'] as List).firstWhere((x)=>x['id']==paperId,orElse:()=>null);
      if(p==null)continue;
      statuses[l['student_id'] as int]=p['status'].toString();
      scores[l['student_id'] as int]=p['score']?.toString()??'';
    }
  }
  String pct(dynamic n)=>n==null?'—':'$n%';
  Future<void> save()async{
    final sid=detail!['session']['id'];
    final records=<Map<String,dynamic>>[];
    for(final entry in statuses.entries){
      final score=entry.value=='Scored'?double.tryParse(scores[entry.key]??''):null;
      if(entry.value=='Scored'&&score==null){setState(()=>error='Enter a numeric score for every scored learner.');return;}
      records.add({'student_id':entry.key,'status':entry.value,'score':score});
    }
    await run(()async{
      final d=Map<String,dynamic>.from(await api.request('/examinations/sessions/$sid/papers/$paperId/marks',method:'PUT',body:{'records':records}));
      if(mounted){setState((){detail=d;syncMarks();});ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Paper marks saved')));}
    });
  }
  Future<void> action(String action)async{
    final confirmed=await showDialog<bool>(context:context,builder:(context)=>AlertDialog(title:Text(action=='publish'?'Publish results?':action=='reopen'?'Reopen examination?':action=='delete'?'Delete draft?':'Submit for review?'),content:Text(action=='reopen'?'Published results are hidden until approved again.':action=='delete'?'This removes the draft and its marks.':''),actions:[TextButton(onPressed:()=>Navigator.pop(context,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(context,true),child:const Text('Confirm'))]));
    if(confirmed!=true||!mounted)return;
    final id=detail!['session']['id'] as int;
    await run(()async{
      if(action=='delete'){
        await api.request('/examinations/sessions/$id',method:'DELETE');
        final rows=await api.list('/examinations/sessions');
        if(mounted)setState((){detail=null;sessions=rows;});
      }else{
        await api.request('/examinations/sessions/$id/$action',method:'POST');
        final rows=await api.list('/examinations/sessions');
        final d=Map<String,dynamic>.from(await api.request('/examinations/sessions/$id'));
        if(mounted)setState((){sessions=rows;detail=d;syncMarks();});
      }
    });
  }
  Future<void> create()async{
    await run(()async{
      final terms=await api.list('/records/terms'), forms=await api.list('/records/classes'), subjects=await api.list('/records/subjects');
      if(!mounted)return;
      final data=await showDialog<Map<String,dynamic>>(context:context,builder:(context)=>_ExamCreator(terms:terms,forms:forms,subjects:subjects.where((s)=>s['status']=='Active').toList()));
      if(data==null)return;
      final created=await api.request('/examinations/sessions',method:'POST',body:data);
      final rows=await api.list('/examinations/sessions');
      final next=Map<String,dynamic>.from(await api.request('/examinations/sessions/${created['id']}'));
      if(mounted)setState((){sessions=rows;detail=next;paperId=(next['papers'] as List).first['id'] as int;syncMarks();});
    });
  }
  Future<void> editScale()async{
    await run(()async{
      final bands=await api.list('/examinations/grade-bands');if(!mounted)return;
      final data=await showDialog<List<Map<String,dynamic>>>(context:context,builder:(context)=>_GradeEditor(bands:bands));
      if(data==null)return;
      await api.request('/examinations/grade-bands',method:'PUT',body:{'bands':data});
      final id=detail?['session']?['id'];
      if(id!=null){final d=Map<String,dynamic>.from(await api.request('/examinations/sessions/$id'));if(mounted)setState(()=>detail=d);}
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Grade boundaries saved')));
    });
  }
  @override Widget build(BuildContext context){
    final s=detail?['session'];final draft=s?['status']=='Draft';
    return ListView(padding:const EdgeInsets.all(16),children:[
      Text(staff?'Examinations and results':'Published results',style:Theme.of(context).textTheme.headlineSmall),
      if(manager)Wrap(spacing:8,runSpacing:8,children:[FilledButton(onPressed:busy?null:create,child:const Text('New examination')),OutlinedButton(onPressed:busy?null:editScale,child:const Text('Grade boundaries'))]),
      if(busy)const LinearProgressIndicator(),
      if(error.isNotEmpty)Padding(padding:const EdgeInsets.all(8),child:Text(error,style:const TextStyle(color:Colors.red))),
      if(sessions.isEmpty&&!busy)const Card(child:ListTile(title:Text('No examination sessions available'))),
      for(final row in sessions)Card(child:ListTile(title:Text(row['name'].toString()),subtitle:Text("${row['class_name']} · ${row['term_label']} · ${row['exam_date']}"),trailing:Text(row['status'].toString()),selected:s?['id']==row['id'],onTap:busy?null:()=>open(row['id'] as int))),
      if(detail!=null)...[
        const Divider(),Text(s['name'].toString(),style:Theme.of(context).textTheme.titleLarge),
        Text("${s['class_name']} · ${s['term_label']} · ${s['status']}"),
        if(staff&&detail!['summary']!=null)Text("Recorded: ${detail!['summary']['marked']} / ${detail!['summary']['expected']} · Class mean: ${pct(detail!['summary']['mean_percentage'])}"),
        if(staff)Wrap(spacing:8,runSpacing:8,children:[
          if(draft)FilledButton(onPressed:busy?null:()=>action('submit'),child:const Text('Submit for review')),
          if(manager&&s['status']=='Submitted')FilledButton(onPressed:busy?null:()=>action('publish'),child:const Text('Approve & publish')),
          if(manager&&!draft)OutlinedButton(onPressed:busy?null:()=>action('reopen'),child:Text(s['status']=='Published'?'Withdraw & reopen':'Return for correction')),
          if(manager&&draft)TextButton(onPressed:busy?null:()=>action('delete'),child:const Text('Delete draft')),
        ]),
        if(staff&&draft)...markWidgets(),
        const SizedBox(height:12),const Text('Calculated results',style:TextStyle(fontWeight:FontWeight.bold)),
        for(final l in detail!['learners'])Card(child:ExpansionTile(title:Text("${l['first_name']} ${l['last_name']}"),subtitle:Text("${l['admission_no']} · ${pct(l['overall_percentage'])} · ${l['overall_grade']??'Incomplete / absent'}"),children:[
          for(final p in l['papers'])ListTile(title:Text(p['subject']),subtitle:Text("${p['status']} · ${p['score']??'—'} / ${p['max_score']}"),trailing:Text("${pct(p['percentage'])} · ${p['grade']??'—'}")),
        ])),
        const Text('Overall grade is available only when every paper is scored. Grade boundaries are configurable, not official national grading thresholds.'),
      ],
    ]);
  }
  List<Widget> markWidgets(){
    final papers=detail!['papers'] as List;
    if(paperId==null)return [];
    final paper=papers.firstWhere((p)=>p['id']==paperId);
    return [
      const SizedBox(height:12),DropdownButtonFormField<int>(value:paperId,decoration:const InputDecoration(labelText:'Subject paper'),isExpanded:true,items:papers.map((p)=>DropdownMenuItem<int>(value:p['id'] as int,child:Text("${p['subject']} / ${p['max_score']}"))).toList(),onChanged:busy?null:(v)=>setState((){paperId=v;syncMarks();})),
      for(final l in detail!['learners'])Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text("${l['first_name']} ${l['last_name']}"),
        DropdownButtonFormField<String>(key:ValueKey("status-$paperId-${l['student_id']}"),value:statuses[l['student_id']],items:['Unmarked','Scored','Absent'].map((v)=>DropdownMenuItem(value:v,child:Text(v))).toList(),onChanged:busy?null:(v)=>setState((){statuses[l['student_id'] as int]=v!;if(v!='Scored')scores[l['student_id'] as int]='';})),
        TextFormField(key:ValueKey("score-$paperId-${l['student_id']}-${statuses[l['student_id']]}"),initialValue:scores[l['student_id']],enabled:!busy&&statuses[l['student_id']]=='Scored',keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:"Score / ${paper['max_score']}"),onChanged:(v)=>scores[l['student_id'] as int]=v),
      ]))),
      FilledButton(onPressed:busy?null:save,child:const Text('Save paper marks')),
    ];
  }
}

class _ExamCreator extends StatefulWidget{
  const _ExamCreator({required this.terms,required this.forms,required this.subjects});
  final List<Map<String,dynamic>> terms,forms,subjects;
  @override State<_ExamCreator> createState()=>_ExamCreatorState();
}
class _ExamCreatorState extends State<_ExamCreator>{
  final name=TextEditingController(),day=TextEditingController(text:DateTime.now().toIso8601String().substring(0,10));
  final selected=<int,bool>{};final maxima=<int,String>{};
  int? term,form;String error='';
  @override void dispose(){name.dispose();day.dispose();super.dispose();}
  void submit(){
    final papers=<Map<String,dynamic>>[];
    for(final s in widget.subjects){
      final id=s['id'] as int;
      if(selected[id]!=true)continue;
      final max=double.tryParse(maxima[id]??'100');
      if(max==null||max<=0){setState(()=>error='Enter positive maximum marks.');return;}
      papers.add({'subject_id':id,'max_score':max});
    }
    if(name.text.trim().isEmpty||term==null||form==null||papers.isEmpty||DateTime.tryParse(day.text)==null){setState(()=>error='Complete all fields and select at least one paper.');return;}
    Navigator.pop(context,{'name':name.text.trim(),'term_id':term,'class_id':form,'exam_date':day.text,'papers':papers});
  }
  @override Widget build(BuildContext context)=>AlertDialog(title:const Text('New examination'),content:SizedBox(width:460,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
    TextField(controller:name,decoration:const InputDecoration(labelText:'Examination name')),
    DropdownButtonFormField<int>(value:form,decoration:const InputDecoration(labelText:'Form'),items:widget.forms.map((r)=>DropdownMenuItem<int>(value:r['id'] as int,child:Text(r['name']))).toList(),onChanged:(v)=>setState(()=>form=v)),
    DropdownButtonFormField<int>(value:term,isExpanded:true,decoration:const InputDecoration(labelText:'Term'),items:widget.terms.map((r)=>DropdownMenuItem<int>(value:r['id'] as int,child:Text("${r['academic_year']} · ${r['name']}"))).toList(),onChanged:(v)=>setState(()=>term=v)),
    TextField(controller:day,decoration:const InputDecoration(labelText:'Examination date (YYYY-MM-DD)')),
    for(final s in widget.subjects) Row(children:[Expanded(child:CheckboxListTile(title:Text(s['name']),value:selected[s['id']]??false,onChanged:(v)=>setState(()=>selected[s['id'] as int]=v??false))),SizedBox(width:80,child:TextFormField(initialValue:'100',keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Max'),onChanged:(v)=>maxima[s['id'] as int]=v))]),
    if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
  ]))),actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:submit,child:const Text('Create draft'))]);
}
class _GradeEditor extends StatefulWidget{
  const _GradeEditor({required this.bands});final List<Map<String,dynamic>> bands;
  @override State<_GradeEditor> createState()=>_GradeEditorState();
}
class _GradeEditorState extends State<_GradeEditor>{
  final rows=<Map<String,TextEditingController>>[];String error='';
  @override void initState(){super.initState();for(final b in widget.bands){add(b['label'].toString(),b['minimum'].toString());}if(rows.isEmpty){add('','');add('','0');}}
  void add(String label,String min)=>rows.add({'label':TextEditingController(text:label),'minimum':TextEditingController(text:min)});
  @override void dispose(){for(final r in rows){r['label']!.dispose();r['minimum']!.dispose();}super.dispose();}
  void save(){
    final result=<Map<String,dynamic>>[];
    for(final r in rows){
      final min=double.tryParse(r['minimum']!.text);
      if(min==null||r['label']!.text.trim().isEmpty){setState(()=>error='Enter valid grade boundaries.');return;}
      result.add({'label':r['label']!.text,'minimum':min});
    }
    Navigator.pop(context,result);
  }
  @override Widget build(BuildContext context)=>AlertDialog(title:const Text('Grade boundaries'),content:SizedBox(width:420,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
    const Text('Include a minimum of 0%. Submitted and published results retain their previous scale.'),
    for(final r in rows)Row(key:ObjectKey(r),children:[Expanded(child:TextField(controller:r['label'],decoration:const InputDecoration(labelText:'Grade'))),const SizedBox(width:8),Expanded(child:TextField(controller:r['minimum'],decoration:const InputDecoration(labelText:'Minimum %'),keyboardType:const TextInputType.numberWithOptions(decimal:true))),IconButton(onPressed:()=>setState((){rows.remove(r);r['label']!.dispose();r['minimum']!.dispose();}),icon:const Icon(Icons.delete_outline))]),
    TextButton(onPressed:()=>setState(()=>add('','')),child:const Text('Add grade')),
    if(error.isNotEmpty)Text(error,style:const TextStyle(color:Colors.red)),
  ]))),actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancel')),FilledButton(onPressed:save,child:const Text('Save grade boundaries'))]);
}
