/* Browser-independent regression checks for production service UI and encrypted drafts. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),{webcrypto}=require('node:crypto');
const src=fs.readFileSync(require('node:path').join(__dirname,'../app/static/production.js'),'utf8');
const el={};const ctx={document:{getElementById:id=>el[id]||=(Object.create(null))},$:id=>el[id]||=(Object.create(null)),navigator:{},window:{isSecureContext:true},crypto:webcrypto,TextEncoder,TextDecoder,btoa,atob,Uint8Array,console};
vm.createContext(ctx);vm.runInContext(src,ctx);
(async()=>{
 const result=await vm.runInContext(`(async()=>{
 const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12));
 const key=await draftKey('fictional-test-passphrase',salt);
 const text='{"owner":"test","records":[1]}';
 const encrypted=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(text));
 const decoded=await crypto.subtle.decrypt({name:'AES-GCM',iv:from64(bytes64(iv))},await draftKey('fictional-test-passphrase',from64(bytes64(salt))),from64(bytes64(encrypted)));
 let wrongRejected=false;try{await crypto.subtle.decrypt({name:'AES-GCM',iv},await draftKey('wrong-passphrase',salt),encrypted)}catch{wrongRejected=true}
 return {roundtrip:new TextDecoder().decode(decoded)===text,wrongRejected};
 })()`,ctx);
 assert.equal(result.roundtrip,true);assert.equal(result.wrongRejected,true);
 const sw=fs.readFileSync(require('node:path').join(__dirname,'../app/static/sw.js'),'utf8');
 assert.match(sw,/pathname\.startsWith\('\/api\/'\)/);
 console.log('PASS: encrypted attendance draft round-trip, incorrect passphrase rejection and API cache exclusion');
})().catch(e=>{console.error(e);process.exit(1)});
