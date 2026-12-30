import 'dart:convert';
import 'package:http/http.dart' as http;

class SchoolApi {
  // Android emulator: --dart-define=SMS_API_URL=http://10.0.2.2:8000/api
  // Physical phone: use the server's HTTPS URL.
  final String base = const String.fromEnvironment('SMS_API_URL', defaultValue: 'http://127.0.0.1:8000/api');
  bool demoMode=false;
  String? token;
  Map<String,dynamic>? user;
  void Function()? onUnauthorized;
  Future<dynamic> request(String path, {String method='GET', Map<String,dynamic>? body}) async {
    final req=http.Request(method, Uri.parse('$base$path'));
    req.headers.addAll({'Content-Type':'application/json', if(token!=null) 'Authorization':'Bearer $token'});
    if(body!=null) req.body=jsonEncode(body);
    final streamed=await req.send().timeout(const Duration(seconds:20));
    final res=await http.Response.fromStream(streamed);
    final data=jsonDecode(res.body);
    if(res.statusCode>=400) {
      if(res.statusCode==401 && token!=null) {token=null;user=null;onUnauthorized?.call();}
      throw Exception(data is Map && data['detail'] is String ? data['detail'] : 'Request failed (${res.statusCode})');
    }
    return data;
  }
  Future<void> login(String username,String password,{String? portal}) async {
    final data=await request('/auth/login',method:'POST',body:{'username':username,'password':password,if(portal!=null) 'portal':portal});
    token=data['token'] as String;
    user=Map<String,dynamic>.from(data['user'] as Map);
  }
  Future<List<Map<String,dynamic>>> list(String path) async => List<Map<String,dynamic>>.from(await request(path) as List);
  Future<void> logout() async { try {await request('/auth/logout',method:'POST');} finally {token=null;user=null;} }
}
