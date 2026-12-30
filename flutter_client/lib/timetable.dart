import 'dart:math' as math;
import 'package:flutter/material.dart';

const teachingDays=['Monday','Tuesday','Wednesday','Thursday','Friday'];

String shortDay(String day)=>day.substring(0,3).toUpperCase();
String currentSchoolDay(){final weekday=DateTime.now().toUtc().add(const Duration(hours:2)).weekday;return weekday<=5?teachingDays[weekday-1]:'Monday';}

/// Master timetable worksheet. The same API supplies the saved period configuration
/// and scoped lesson records to the native client and the responsive web app.
class TimetableView extends StatefulWidget{
  const TimetableView({super.key,required this.rows,required this.classes,required this.staff,required this.subjects,required this.periods,required this.canWrite,required this.canDelete,required this.loading,required this.error,required this.onAdd,required this.onEdit,required this.onDelete,required this.onReload});
  final List<Map<String,dynamic>> rows,classes,staff,subjects,periods;
  final bool canWrite,canDelete,loading;
  final String error;
  final VoidCallback onAdd;
  final Future<void> Function() onReload;
  final void Function(Map<String,dynamic>) onEdit,onDelete;
  @override State<TimetableView> createState()=>_TimetableViewState();
}
class _TimetableViewState extends State<TimetableView>{
  String form='',teacher='',query='',day=currentSchoolDay();
  bool week=false;
  final horizontal=ScrollController();
  final green=const Color(0xff205942),line=const Color(0xffb9c8c0);
  final palette=const [Color(0xff278474),Color(0xff4c78bb),Color(0xff9261af),Color(0xffb78038),Color(0xff3f8398),Color(0xff9c596b)];
  @override void dispose(){horizontal.dispose();super.dispose();}
  String name(List<Map<String,dynamic>> list,dynamic id,String fallback){for(final r in list){if(r['id'].toString()==id.toString())return r['name'].toString();}return fallback;}
  String formName(Map<String,dynamic> r)=>name(widget.classes,r['class_id'],'Form unavailable');
  String subjectCode(Map<String,dynamic> r){for(final subject in widget.subjects){if(subject['name']==r['subject']&&(subject['code']??'').toString().trim().isNotEmpty)return subject['code'].toString().trim();}return r['subject'].toString();}
  String teacherName(Map<String,dynamic> r)=>name(widget.staff,r['teacher_id'],'Teacher unavailable');
  String get formLabel=>form.isEmpty?(widget.classes.length==1?widget.classes.first['name'].toString():'All forms'):name(widget.classes,form,'Selected form');
  String key(Map<String,dynamic>r)=>'${r['start_time']}|${r['end_time']}';
  bool isBreak(dynamic text)=>RegExp(r'^(?:morning |afternoon )?(?:break|recess|lunch(?: break)?|prayer(?: break)?|interval)$',caseSensitive:false).hasMatch(text.toString().trim());
  List<Map<String,dynamic>> get all=>widget.rows.where((r)=>teachingDays.contains(r['day'])).toList()..sort((a,b){final d=teachingDays.indexOf(a['day']).compareTo(teachingDays.indexOf(b['day']));return d!=0?d:key(a).compareTo(key(b));});
  List<Map<String,dynamic>> get visible=>all.where((r)=>(form.isEmpty||r['class_id'].toString()==form)&&(teacher.isEmpty||r['teacher_id'].toString()==teacher)&&('${r['subject']} ${subjectCode(r)} ${formName(r)} ${teacherName(r)} ${r['room']??''} ${r['day']} ${r['start_time']} ${r['end_time']}').toLowerCase().contains(query.trim().toLowerCase())).toList();
  List<Map<String,dynamic>> get slots{
    final map=<String,Map<String,dynamic>>{for(final p in widget.periods)key(p):{...p,'kind':isBreak(p['name'])?'break':'period'}};
    for(final r in all){final k=key(r);if(!map.containsKey(k)){map[k]={'start_time':r['start_time'],'end_time':r['end_time'],'name':widget.periods.isEmpty?'':'Custom time','kind':widget.periods.isEmpty?'period':'custom'};}else if(map[k]!['kind']=='break'){map[k]={...map[k]!, 'kind':'custom','name':'${map[k]!['name']} (lesson)'};}}
    final result=map.values.toList()..sort((a,b)=>key(a).compareTo(key(b)));
    for(var i=0;i<result.length;i++){if(result[i]['name']=='')result[i]['name']='Period ${i+1}';}return result;
  }
  List<Map<String,dynamic>> get teachers=>widget.staff.where((s)=>all.any((r)=>r['teacher_id'].toString()==s['id'].toString())).toList()..sort((a,b)=>a['name'].toString().compareTo(b['name'].toString()));
  @override void didUpdateWidget(covariant TimetableView oldWidget){super.didUpdateWidget(oldWidget);if(form.isNotEmpty&&!widget.classes.any((c)=>c['id'].toString()==form))form='';if(teacher.isNotEmpty&&!teachers.any((s)=>s['id'].toString()==teacher))teacher='';}
  Color tone(String text)=>palette[text.toLowerCase().codeUnits.fold<int>(0,(h,c)=>(h*31+c)&0xffffffff)%palette.length];
  Widget lesson(Map<String,dynamic>r){final c=tone(r['subject'].toString());final child=Container(width:double.infinity,constraints:const BoxConstraints(minHeight:64),padding:const EdgeInsets.all(4),decoration:BoxDecoration(color:Color.alphaBlend(c.withOpacity(.10),Colors.white),border:Border(left:BorderSide(color:c,width:3),bottom:BorderSide(color:line))),child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisSize:MainAxisSize.min,children:[Tooltip(message:r['subject'].toString(),child:Text(subjectCode(r),style:const TextStyle(fontWeight:FontWeight.bold,fontSize:12))),Text(teacherName(r),style:const TextStyle(fontSize:11)),if((r['room']??'').toString().isNotEmpty)Text(r['room'].toString(),style:const TextStyle(fontSize:10,color:Color(0xff526c7a))),if(widget.canDelete)Align(alignment:Alignment.centerRight,child:InkWell(onTap:()=>widget.onDelete(r),child:const Padding(padding:EdgeInsets.all(4),child:Icon(Icons.delete_outline,size:15))))]));return widget.canWrite?InkWell(onTap:()=>widget.onEdit(r),child:child):child;}
  Widget header(String title,{String? time,Color? color})=>Container(color:color??green,padding:const EdgeInsets.symmetric(horizontal:2,vertical:10),child:Column(mainAxisSize:MainAxisSize.min,children:[Text(title,textAlign:TextAlign.center,style:const TextStyle(fontWeight:FontWeight.bold,fontSize:12,color:Colors.white)),if(time!=null)Text(time,textAlign:TextAlign.center,style:const TextStyle(fontSize:10,color:Colors.white70))]));
  String time(Map<String,dynamic>p)=>'${p['start_time']}–${p['end_time']}';
  Widget label(String title,{String? detail})=>Container(color:const Color(0xffe3ede7),padding:const EdgeInsets.all(3),child:Column(mainAxisSize:MainAxisSize.min,children:[Text(title.toUpperCase(),textAlign:TextAlign.center,style:const TextStyle(fontSize:11,fontWeight:FontWeight.bold,color:Color(0xff234c3a))),if(detail!=null)Text(detail,style:const TextStyle(fontSize:10,color:Color(0xff526c7a)))]));
  List<Map<String,dynamic>> get forms=>widget.classes.where((c)=>form.isEmpty||c['id'].toString()==form).toList()..sort((a,b)=>a['name'].toString().compareTo(b['name'].toString()));
  Widget cell(List<Map<String,dynamic>> shown,String d,Map<String,dynamic> p,Map<String,dynamic> f){
    final entries=shown.where((r)=>r['day']==d&&key(r)==key(p)&&r['class_id'].toString()==f['id'].toString()).toList();
    if(entries.isNotEmpty)return Column(mainAxisSize:MainAxisSize.min,children:entries.map(lesson).toList());
    return Container(color:p['kind']=='break'?const Color(0xffeaf0e9):Colors.white,constraints:BoxConstraints(minHeight:p['kind']=='break'?28:64),alignment:Alignment.center);
  }
  Widget masterTable(List<Map<String,dynamic>> shown,double width){
    final p=slots,f=forms.isEmpty?[<String,dynamic>{'id':'','name':'No forms'}]:forms;
    final days=week?teachingDays:[day];
    return Scrollbar(controller:horizontal,thumbVisibility:true,child:SingleChildScrollView(controller:horizontal,scrollDirection:Axis.horizontal,child:SizedBox(
      width:f.length<=4?width:math.max(width,100.0+f.length*112.0),
      child:Table(border:TableBorder.all(color:line),columnWidths:week?{0:FixedColumnWidth(width<600?32:45),1:FixedColumnWidth(width<600?68:99)}:{0:FixedColumnWidth(width<600?68:99)},defaultVerticalAlignment:TableCellVerticalAlignment.middle,children:[
        TableRow(children:[if(week)header('DAY'),header('PERIOD / TIME'),for(final c in f)header(c['name'].toString())]),
        for(final d in days)for(var i=0;i<p.length;i++)TableRow(children:[if(week)label(i==0?shortDay(d):''),label(p[i]['name'].toString(),detail:time(p[i])),for(final c in f)cell(shown,d,p[i],c)])
      ])
    )));
  }
  Widget weekdays()=>Row(children:[for(final d in [...teachingDays,'week'])Expanded(child:Padding(padding:const EdgeInsets.symmetric(horizontal:2),child:OutlinedButton(
    style:OutlinedButton.styleFrom(backgroundColor:(d=='week'?week:!week&&day==d)?green:Colors.white,foregroundColor:(d=='week'?week:!week&&day==d)?Colors.white:green,padding:const EdgeInsets.symmetric(horizontal:1),minimumSize:const Size(0,34),textStyle:const TextStyle(fontSize:10,fontWeight:FontWeight.bold)),
    onPressed:()=>setState((){week=d=='week';if(!week)day=d;}),child:Text(d=='week'?'WEEK':shortDay(d)))))]);
  Future<void> options() async{final forms=[...widget.classes]..sort((a,b)=>a['name'].toString().compareTo(b['name'].toString()));await showDialog<bool>(context:context,builder:(dialogContext)=>Dialog(alignment:Alignment.centerRight,insetPadding:EdgeInsets.zero,shape:const RoundedRectangleBorder(),child:SizedBox(width:340,height:MediaQuery.sizeOf(dialogContext).height,child:StatefulBuilder(builder:(context,update){void change(VoidCallback fn){setState(fn);update((){});}return ListView(padding:const EdgeInsets.all(18),children:[Row(children:[const Expanded(child:Text('Timetable options',style:TextStyle(fontWeight:FontWeight.bold,fontSize:19))),IconButton(onPressed:()=>Navigator.pop(dialogContext),icon:const Icon(Icons.close))]),const SizedBox(height:12),DropdownButtonFormField<String>(value:form,isExpanded:true,decoration:const InputDecoration(labelText:'Form',border:OutlineInputBorder()),items:[const DropdownMenuItem(value:'',child:Text('All forms')),for(final c in forms)DropdownMenuItem(value:c['id'].toString(),child:Text(c['name'].toString()))],onChanged:(v)=>change(()=>form=v??'')),const SizedBox(height:12),DropdownButtonFormField<String>(value:teacher,isExpanded:true,decoration:const InputDecoration(labelText:'Teacher',border:OutlineInputBorder()),items:[const DropdownMenuItem(value:'',child:Text('All teachers')),for(final s in teachers)DropdownMenuItem(value:s['id'].toString(),child:Text(s['name'].toString()))],onChanged:(v)=>change(()=>teacher=v??'')),const SizedBox(height:12),TextFormField(initialValue:query,onChanged:(v)=>change(()=>query=v),decoration:const InputDecoration(labelText:'Search lessons',border:OutlineInputBorder())),const SizedBox(height:12),DropdownButtonFormField<bool>(value:week,decoration:const InputDecoration(labelText:'View',border:OutlineInputBorder()),items:const [DropdownMenuItem(value:true,child:Text('Weekly spreadsheet')),DropdownMenuItem(value:false,child:Text('Single day'))],onChanged:(v)=>change(()=>week=v??true)),if(!week)...[const SizedBox(height:12),DropdownButtonFormField<String>(value:day,decoration:const InputDecoration(labelText:'Day',border:OutlineInputBorder()),items:teachingDays.map((d)=>DropdownMenuItem(value:d,child:Text(shortDay(d)))).toList(),onChanged:(v)=>change(()=>day=v??'Monday'))],const SizedBox(height:18),if(widget.canWrite)FilledButton.icon(onPressed:()=>Navigator.pop(dialogContext,true),icon:const Icon(Icons.add),label:const Text('Add lesson')),OutlinedButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Done'))]);})))).then((value){if(value==true&&mounted)widget.onAdd();});}
  @override Widget build(BuildContext context){final shown=visible;final count=week?shown.length:shown.where((r)=>r['day']==day).length;return LayoutBuilder(builder:(context,size)=>RefreshIndicator(onRefresh:widget.onReload,child:ListView(padding:const EdgeInsets.all(8),children:[Row(children:[Expanded(child:Text('$formLabel · ${week?'Weekly timetable':shortDay(day)}',style:const TextStyle(fontWeight:FontWeight.bold,fontSize:19,color:Color(0xff193e32)))),OutlinedButton.icon(onPressed:options,icon:const Icon(Icons.tune,size:18),label:const Text('Options'))]),const SizedBox(height:8),weekdays(),const SizedBox(height:8),if(widget.loading)const LinearProgressIndicator(),if(widget.error.isNotEmpty)Text(widget.error,style:const TextStyle(color:Colors.red)),if(!widget.loading&&slots.isEmpty)const Padding(padding:EdgeInsets.all(18),child:Text('No periods defined. Configure school periods on the web app.')),if(!widget.loading&&slots.isNotEmpty)masterTable(shown,size.maxWidth-16),const SizedBox(height:8),Text('$count lessons · ${slots.where((s)=>s['kind']!='break').length} periods',style:const TextStyle(fontSize:12,color:Color(0xff536d5e))) ])));}
}
