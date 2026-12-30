import 'dart:math';
import 'package:flutter/material.dart';

const teachingDays=['Monday','Tuesday','Wednesday','Thursday','Friday'];

/// Flutter counterpart to the responsive web timetable. All rows and lookups
/// come from the existing server-scoped module API.
class TimetableView extends StatefulWidget{
  const TimetableView({super.key,required this.rows,required this.classes,required this.staff,required this.canWrite,required this.canDelete,required this.loading,required this.error,required this.onAdd,required this.onEdit,required this.onDelete,required this.onReload});
  final List<Map<String,dynamic>> rows,classes,staff;
  final bool canWrite,canDelete,loading;
  final String error;
  final VoidCallback onAdd;
  final Future<void> Function() onReload;
  final void Function(Map<String,dynamic>) onEdit,onDelete;
  @override State<TimetableView> createState()=>_TimetableViewState();
}
class _TimetableViewState extends State<TimetableView>{
  String form='',teacher='',query='',day=teachingDays[(DateTime.now().weekday-1).clamp(0,4).toInt()];
  bool week=true;
  final horizontal=ScrollController();
  final palette=const [Color(0xff278474),Color(0xff4c78bb),Color(0xff9261af),Color(0xffb78038),Color(0xff3f8398),Color(0xff9c596b)];
  @override void dispose(){horizontal.dispose();super.dispose();}
  // Use scoped relation lookups; never guess a missing teacher or form name.
  String name(List<Map<String,dynamic>> list,dynamic id,String fallback){for(final r in list){if(r['id'].toString()==id.toString())return r['name'].toString();}return fallback;}
  String formName(Map<String,dynamic> r)=>name(widget.classes,r['class_id'],'Form unavailable');
  String teacherName(Map<String,dynamic> r)=>name(widget.staff,r['teacher_id'],'Teacher unavailable');
  String get formLabel=>form.isEmpty?(widget.classes.length==1?widget.classes.first['name'].toString():'All forms'):name(widget.classes,form,'Selected form');
  List<Map<String,dynamic>> get all=>widget.rows.where((r)=>teachingDays.contains(r['day'])).toList()..sort((a,b){
    final d=teachingDays.indexOf(a['day']).compareTo(teachingDays.indexOf(b['day']));
    if(d!=0)return d;
    final t=a['start_time'].toString().compareTo(b['start_time'].toString());if(t!=0)return t;
    final e=a['end_time'].toString().compareTo(b['end_time'].toString());if(e!=0)return e;
    return formName(a).compareTo(formName(b));
  });
  List<Map<String,dynamic>> get visible=>all.where((r)=>
    (form.isEmpty||r['class_id'].toString()==form)&&(teacher.isEmpty||r['teacher_id'].toString()==teacher)&&
    ('${r['subject']} ${formName(r)} ${teacherName(r)} ${r['room']??''} ${r['day']} ${r['start_time']} ${r['end_time']}').toLowerCase().contains(query.trim().toLowerCase())).toList();
  String key(Map<String,dynamic>r)=>'${r['start_time']}|${r['end_time']}';
  List<String> get slots=>all.map(key).toSet().toList()..sort();
  List<Map<String,dynamic>> get teachers=>widget.staff.where((s)=>all.any((r)=>r['teacher_id'].toString()==s['id'].toString())).toList()..sort((a,b)=>a['name'].toString().compareTo(b['name'].toString()));
  @override void didUpdateWidget(covariant TimetableView oldWidget){
    super.didUpdateWidget(oldWidget);
    if(form.isNotEmpty&&!widget.classes.any((c)=>c['id'].toString()==form))form='';
    if(teacher.isNotEmpty&&!teachers.any((s)=>s['id'].toString()==teacher))teacher='';
  }
  Color tone(String text)=>palette[text.toLowerCase().codeUnits.fold<int>(0,(h,c)=>(h*31+c)&0xffffffff)%palette.length];
  Widget lesson(Map<String,dynamic>r){
    final c=tone(r['subject'].toString());
    final child=Container(
      width:double.infinity,padding:const EdgeInsets.all(9),margin:const EdgeInsets.only(bottom:5),
      decoration:BoxDecoration(color:Color.alphaBlend(c.withOpacity(.10),Colors.white),borderRadius:BorderRadius.circular(7),border:Border(left:BorderSide(color:c,width:3))),
      child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisSize:MainAxisSize.min,children:[
        Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Expanded(child:Text(r['subject'].toString(),style:const TextStyle(fontWeight:FontWeight.bold,fontSize:13))),
          if(widget.canWrite||widget.canDelete)SizedBox(width:24,height:24,child:PopupMenuButton<String>(padding:EdgeInsets.zero,tooltip:'Lesson actions',iconSize:18,
            onSelected:(v){if(v=='edit')widget.onEdit(r);if(v=='delete')widget.onDelete(r);},
            itemBuilder:(_)=>[if(widget.canWrite)const PopupMenuItem(value:'edit',child:Text('Edit lesson')),if(widget.canDelete)const PopupMenuItem(value:'delete',child:Text('Delete lesson'))]))]),
        if(form.isEmpty&&widget.classes.length!=1)Text(formName(r),style:const TextStyle(fontSize:11,fontWeight:FontWeight.w600)),
        const SizedBox(height:3),Text(teacherName(r),style:const TextStyle(fontSize:11)),
        if((r['room']??'').toString().isNotEmpty)Text(r['room'].toString(),style:const TextStyle(fontSize:11,color:Color(0xff526c7a)))
      ]));
    return widget.canWrite?InkWell(onTap:()=>widget.onEdit(r),child:child):child;
  }
  Widget timeCell(String slot){
    final range=slot.split('|');
    return Padding(padding:const EdgeInsets.all(10),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(range[0],style:const TextStyle(fontWeight:FontWeight.bold,fontSize:13)),Text(range[1],style:const TextStyle(fontSize:11,color:Color(0xff526c7a)))]));
  }
  Widget weekTable(List<Map<String,dynamic>> shown,double width){
    final dayColor=const Color(0xffeaf1f4);
    return Scrollbar(controller:horizontal,thumbVisibility:true,child:SingleChildScrollView(controller:horizontal,scrollDirection:Axis.horizontal,child:SizedBox(width:max(790.0,width),child:Table(
      border:TableBorder.all(color:const Color(0xffdfe7eb),borderRadius:BorderRadius.circular(8)),
      columnWidths:const {0:FixedColumnWidth(81)},defaultVerticalAlignment:TableCellVerticalAlignment.top,
      children:[
        TableRow(decoration:BoxDecoration(color:dayColor),children:[for(final d in ['Time',...teachingDays])Padding(padding:const EdgeInsets.all(12),child:Text(d,textAlign:TextAlign.center,style:const TextStyle(fontWeight:FontWeight.bold,fontSize:12)))]),
        for(final slot in slots)TableRow(children:[
          TableCell(child:ColoredBox(color:dayColor,child:timeCell(slot))),
          for(final d in teachingDays)Padding(padding:const EdgeInsets.all(5),child:Column(mainAxisSize:MainAxisSize.min,children:[
            for(final r in shown.where((r)=>r['day']==d&&key(r)==slot))lesson(r),
            if(!shown.any((r)=>r['day']==d&&key(r)==slot))const Padding(padding:EdgeInsets.all(18),child:Text('—',style:TextStyle(color:Colors.black38)))
          ]))
        ])
      ]))));
  }
  Widget daySchedule(List<Map<String,dynamic>> shown){
    final activeSlots=slots.where((s)=>shown.any((r)=>r['day']==day&&key(r)==s));
    if(activeSlots.isEmpty)return const Padding(padding:EdgeInsets.all(24),child:Center(child:Text('No lessons scheduled for this day.')));
    return Column(children:[for(final s in activeSlots)Container(
      padding:const EdgeInsets.symmetric(vertical:6),decoration:const BoxDecoration(border:Border(top:BorderSide(color:Color(0xffdfe7eb)))),
      child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
        SizedBox(width:67,child:timeCell(s)),Expanded(child:Column(children:[for(final r in shown.where((r)=>r['day']==day&&key(r)==s))lesson(r)]))
      ]))]);
  }
  @override Widget build(BuildContext context){
    final shown=visible;
    final count=week?shown.length:shown.where((r)=>r['day']==day).length;
    final forms=[...widget.classes]..sort((a,b)=>a['name'].toString().compareTo(b['name'].toString()));
    return LayoutBuilder(builder:(context,size)=>RefreshIndicator(onRefresh:widget.onReload,child:ListView(padding:const EdgeInsets.all(16),children:[
      Row(children:[const Expanded(child:Text('Teaching timetable',style:TextStyle(fontWeight:FontWeight.bold,fontSize:23))),if(widget.canWrite)FilledButton.icon(onPressed:widget.loading?null:widget.onAdd,icon:const Icon(Icons.add),label:const Text('Add lesson'))]),
      const Text('Weekly schedule · Monday–Friday'),const SizedBox(height:12),
      if(widget.loading)const LinearProgressIndicator(),
      if(widget.error.isNotEmpty)Text(widget.error,style:const TextStyle(color:Colors.red)),
      Wrap(spacing:6,runSpacing:5,children:[
        if(forms.length>1)ChoiceChip(label:const Text('All forms'),selected:form.isEmpty,onSelected:(_)=>setState(()=>form='')),
        for(final c in forms)ChoiceChip(label:Text(c['name'].toString()),selected:form==c['id'].toString()||(form.isEmpty&&forms.length==1),onSelected:(_)=>setState(()=>form=c['id'].toString()))
      ]),
      const SizedBox(height:8),
      InputDecorator(decoration:const InputDecoration(labelText:'Teacher',border:OutlineInputBorder()),child:DropdownButtonHideUnderline(child:DropdownButton<String>(value:teacher,isDense:true,isExpanded:true,onChanged:(v)=>setState(()=>teacher=v??''),items:[
        const DropdownMenuItem(value:'',child:Text('All teachers')),
        for(final s in teachers)DropdownMenuItem(value:s['id'].toString(),child:Text(s['name'].toString()))
      ]))),
      const SizedBox(height:8),
      TextField(onChanged:(v)=>setState(()=>query=v),decoration:const InputDecoration(labelText:'Search lessons',hintText:'Subject, teacher or room',prefixIcon:Icon(Icons.search),border:OutlineInputBorder())),
      const SizedBox(height:8),Wrap(spacing:8,children:[
        ChoiceChip(label:const Text('Week'),selected:week,onSelected:(_)=>setState(()=>week=true)),
        ChoiceChip(label:const Text('Day'),selected:!week,onSelected:(_)=>setState(()=>week=false))
      ]),
      const SizedBox(height:10),Text('$formLabel${week?'':' · $day'}',style:const TextStyle(fontSize:18,fontWeight:FontWeight.bold)),
      Text('$count ${count==1?'lesson':'lessons'}${week?' per week':''}'),const SizedBox(height:8),
      if(!week)Wrap(spacing:5,children:[for(final d in teachingDays)ChoiceChip(label:Text(d.substring(0,3)),selected:day==d,onSelected:(_)=>setState(()=>day=d))]),
      if(week&&size.maxWidth<820)const Padding(padding:EdgeInsets.symmetric(vertical:6),child:Text('Swipe sideways for all weekdays, or switch to Day.')),
      if(!widget.loading&&week&&slots.isEmpty)const Padding(padding:EdgeInsets.all(20),child:Text('No teaching periods scheduled yet.')),
      if(!widget.loading&&week&&slots.isNotEmpty)...[
        if(shown.isEmpty)const Padding(padding:EdgeInsets.all(8),child:Text('No lessons match this selection.')),
        weekTable(shown,size.maxWidth-32)
      ],
      if(!widget.loading&&!week)daySchedule(shown)
    ])));
  }
}
