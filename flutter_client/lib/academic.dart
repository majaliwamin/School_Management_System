import 'package:flutter/material.dart';
import 'api.dart';

class AcademicPage extends StatefulWidget {
  const AcademicPage({super.key, required this.api, required this.register});
  final SchoolApi api;
  final bool register;
  @override State<AcademicPage> createState() => _AcademicPageState();
}

class _AcademicPageState extends State<AcademicPage> {
  static const statuses = ['Present', 'Absent', 'Late', 'Excused'];
  List<Map<String,dynamic>> people = [], terms = [];
  int? person, term;
  DateTime day = DateTime.now();
  Map<String,dynamic>? result;
  final marks = <int,String>{};
  final notes = <int,String>{};
  bool busy = true;
  String error = '';
  String get date => day.toIso8601String().substring(0,10);
  @override void initState() { super.initState(); setup(); }

  Future<void> setup() async {
    try {
      final p = await widget.api.list(widget.register ? '/records/classes' : '/records/students');
      final t = widget.register ? <Map<String,dynamic>>[] : await widget.api.list('/records/terms');
      if(!mounted) return;
      setState(() {
        people=p; terms=t; busy=false;
        if(p.length==1) person=p.first['id'] as int;
        if(t.length==1) term=t.first['id'] as int;
      });
    } catch(e) { if(mounted) setState((){busy=false;error=e.toString();}); }
  }

  void resetResult() { result=null; marks.clear(); notes.clear(); error=''; }

  Future<void> load() async {
    if(person==null || (!widget.register && term==null)) return;
    setState((){busy=true;resetResult();});
    try {
      final data=Map<String,dynamic>.from(await widget.api.request(widget.register
        ? '/academic/register?class_id=$person&date=$date'
        : '/academic/report?student_id=$person&term_id=$term'));
      if(!mounted) return;
      setState(() {
        result=data;
        if(widget.register) for(final row in data['records']){
          final id=row['student_id'] as int;
          marks[id]=row['status']?.toString()??'';
          notes[id]=row['note']?.toString()??'';
        }
      });
    } catch(e) {if(mounted)setState(()=>error=e.toString());}
    finally {if(mounted)setState(()=>busy=false);}
  }
  Future<void> save() async {
    final rows=result!['records'] as List;
    if(rows.any((r)=>r['status']!=null && marks[r['student_id']]=='')){
      setState(()=>error='Use individual attendance records to remove an existing mark.');return;
    }
    final records=marks.entries.where((e)=>e.value.isNotEmpty).map((e)=>
      {'student_id':e.key,'status':e.value,'note':notes[e.key]??''}).toList();
    if(records.isEmpty){setState(()=>error='Mark at least one learner.');return;}
    setState((){busy=true;error='';});
    try {
      final saved=Map<String,dynamic>.from(await widget.api.request('/academic/register',method:'PUT',
        body:{'class_id':person,'date':date,'records':records}));
      if(mounted){
        setState(()=>result=saved);
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Attendance saved')));
      }
    } catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }

  String learner(Map<String,dynamic> row)=>'${row['first_name']} ${row['last_name']} · ${row['admission_no']}';
  String percent(dynamic v)=>v==null?'Not recorded':'$v%';
  @override Widget build(BuildContext context) {
    return ListView(padding:const EdgeInsets.all(16),children:[
      DropdownButtonFormField<int>(value:person,isExpanded:true,decoration:InputDecoration(labelText:widget.register?'Form':'Learner',border:const OutlineInputBorder()),
        items:people.map((r)=>DropdownMenuItem<int>(value:r['id'] as int,child:Text(widget.register?r['name'].toString():learner(r),overflow:TextOverflow.ellipsis))).toList(),
        onChanged:busy?null:(v)=>setState((){person=v;resetResult();})),
      const SizedBox(height:12),
      if(widget.register) OutlinedButton.icon(icon:const Icon(Icons.calendar_month),label:Text(date),onPressed:busy?null:()async{
        final selected=await showDatePicker(context:context,initialDate:day,firstDate:DateTime(2000),lastDate:DateTime(2100));
        if(selected!=null&&mounted)setState((){day=selected;resetResult();});
      }) else DropdownButtonFormField<int>(value:term,isExpanded:true,decoration:const InputDecoration(labelText:'Academic term',border:OutlineInputBorder()),
        items:terms.map((r)=>DropdownMenuItem<int>(value:r['id'] as int,child:Text("${r['academic_year']} · ${r['name']}",overflow:TextOverflow.ellipsis))).toList(),
        onChanged:busy?null:(v)=>setState((){term=v;resetResult();})),
      const SizedBox(height:12),
      FilledButton(onPressed:busy||person==null||(!widget.register&&term==null)?null:load,child:Text(widget.register?'Load register':'View report')),
      if(busy)const LinearProgressIndicator(),
      if(error.isNotEmpty)Padding(padding:const EdgeInsets.all(10),child:Text(error,style:const TextStyle(color:Colors.red))),
      if(result!=null) ... (widget.register?registerWidgets():reportWidgets()),
    ]);
  }

  List<Widget> registerWidgets(){
    final rows=result!['records'] as List;
    if(rows.isEmpty)return [const Card(child:ListTile(title:Text('No active learners in this form')))];
    return [
      Row(children:[Expanded(child:Text('${marks.values.where((m)=>m.isNotEmpty).length} / ${rows.length} marked')),
        TextButton(onPressed:busy?null:()=>setState((){marks.updateAll((_,v)=>v.isEmpty?'Present':v);}),child:const Text('Mark unmarked present'))]),
      for(final r in rows) Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        Text("${r['first_name']} ${r['last_name']} · ${r['admission_no']}",style:const TextStyle(fontWeight:FontWeight.bold)),
        DropdownButtonFormField<String>(key:ValueKey("mark-${r['student_id']}-${marks[r['student_id']]}"),value:marks[r['student_id']],
          items:['',...statuses].map((s)=>DropdownMenuItem(value:s,child:Text(s.isEmpty?'Unmarked':s))).toList(),
          onChanged:busy?null:(v)=>setState(()=>marks[r['student_id'] as int]=v??'')),
        TextFormField(key:ValueKey("note-$date-${r['student_id']}"),initialValue:notes[r['student_id']],maxLength:250,
          enabled:!busy,decoration:const InputDecoration(labelText:'Note (optional)'),onChanged:(v)=>notes[r['student_id'] as int]=v),
      ]))),
      FilledButton(onPressed:busy?null:save,child:const Text('Save marked attendance')),
    ];
  }

  List<Widget> reportWidgets(){
    final data=result!, student=Map<String,dynamic>.from(data['student']), t=data['term'], a=data['attendance'];
    final school=data['school'];
    return [
      if(school!=null) ListTile(title:Text(school['name'].toString(),style:const TextStyle(fontWeight:FontWeight.bold)),subtitle:Text(school['location'].toString())),
      Card(child:ListTile(title:Text(learner(student)),subtitle:Text("${student['class_name']} · ${t['academic_year']} ${t['name']}\n${t['start_date']} to ${t['end_date']}"),trailing:Text(percent(data['overall_percentage'])))),
      const ListTile(title:Text('Subject achievement',style:TextStyle(fontWeight:FontWeight.bold))),
      if((data['subjects'] as List).isEmpty)const ListTile(title:Text('No assessments recorded for this term.')),
      for(final s in data['subjects'])Card(child:ListTile(title:Text(s['subject']),subtitle:Text("${s['assessments']} assessments · ${s['score']} / ${s['max_score']} marks"),trailing:Text(percent(s['percentage'])))),
      const Text('Percentages are weighted by available maximum marks. Missing assessments are not assumed.'),
      const ListTile(title:Text('Attendance',style:TextStyle(fontWeight:FontWeight.bold))),
      for(final s in statuses)ListTile(dense:true,title:Text(s),trailing:Text(a[s].toString())),
      ListTile(title:Text("${a['marked_days']} marked days"),trailing:Text(percent(a['percentage']))),
      const Text('Present and late days count as attended; the denominator includes all marked days.'),
    ];
  }
}
