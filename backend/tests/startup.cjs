/* Node VM regression tests for browser startup without requiring a browser binary. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../app/static/app.js'),'utf8');
const html=fs.readFileSync(path.join(__dirname,'../app/static/index.html'),'utf8');
function fixture({blockedStorage=false,initialToken=null}={}){
 const nodes=new Map(),pending=[];
 function node(id){
  if(nodes.has(id))return nodes.get(id);
  const classes=new Set(id==='shell'||id==='demoBanner'||id==='usernameRow'?['hidden']:[]);
  const el={id,textContent:'',value:'',disabled:id==='signInButton',elements:{portal:{value:'admin'},username:{value:''}},classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x),toggle:(x,on)=>on?classes.add(x):classes.delete(x)},replaceChildren(){},reset(){this.elements.portal.value='admin';this.elements.username.value=''},setAttribute(){},close(){},querySelector(){return node('signInButton')}};
  nodes.set(id,el);return el;
 }
 let stored=initialToken;
 const ctx={document:{getElementById:node,querySelectorAll:()=>[],title:''},FormData:class {constructor(form){this.form=form} *[Symbol.iterator](){yield ['portal',this.form.elements.portal.value];yield ['username',this.form.elements.username.value];yield ['password','tayob'];}},fetch:(url,opts)=>new Promise((resolve,reject)=>pending.push({url,opts,resolve,reject})),AbortController,setTimeout,clearTimeout,console,TypeError};
 Object.defineProperty(ctx,'sessionStorage',{get(){if(blockedStorage)throw new Error('Storage disabled');return {getItem:()=>stored,setItem:(_,value)=>stored=value,removeItem:()=>stored=null}}});
 vm.createContext(ctx);
 vm.runInContext(source,ctx);
 return {ctx,node,pending,get stored(){return stored}};
}
const flush=()=>new Promise(r=>setImmediate(r));
const ok=(health={status:'ok',demo:true,school:{name:'Abubaker Tayob Girls Islamic Education Center',location:'Salima, Malawi'}})=>({ok:true,status:200,json:async()=>health});
(async()=>{
 assert.match(html,/<section id="login" class="login-screen">/);
 assert.match(html,/<button[^>]+id="signInButton" disabled>/);
 assert.match(html,/<form id="loginForm"[^>]+method="post"/);
 assert.match(html,/connectionRetry/);
 assert.match(html,/<select id="portalChoices" name="portal"/);
 assert.doesNotMatch(html,/class="portal-option/);
 // Keep the form accessible without repeating the submit button as a heading.
 assert.doesNotMatch(html,/<h[1-6][^>]*>\s*Sign in\s*<\/h[1-6]>/i);
 assert.match(html,/<form id="loginForm"[^>]+aria-label="School portal login"/);
 // The sign-in button must be the last element of the form, in demo and production.
 assert.match(html,/<button[^>]+id="signInButton"[^>]*>(?:(?!<\/button>)[\s\S])*<\/button>\s*<\/form>/);
 assert.match(html,/<button[^>]+id="signInButton"[^>]*>Sign in/);
 assert.doesNotMatch(html,/id="demoInfo"|Demo password:/);
 assert.doesNotMatch(source,/demoInfo/);
 const a=fixture({blockedStorage:true});
 assert.equal(a.pending[0].url,'/api/health');
 assert.equal(a.node('login').classList.contains('hidden'),false);
 assert.equal(a.node('signInButton').disabled,true);
 a.pending.shift().resolve(ok());await flush();
 assert.equal(a.node('signInButton').disabled,false);
 assert.equal(a.node('connectionPanel').classList.contains('hidden'),true);
 assert.equal(a.node('demoBanner').classList.contains('hidden'),false);
 assert.equal(a.node('loginForm').elements.username.value,'admin');
 assert.equal(a.node('usernameRow').classList.contains('hidden'),true);
 a.node('portalChoices').onchange({target:{value:'teacher'}});
 assert.equal(a.node('loginForm').elements.username.value,'teacher');
 assert.equal(a.node('usernameRow').classList.contains('hidden'),true);
 a.node('portalChoices').onchange({target:{value:'individual'}});
 assert.equal(a.node('usernameRow').classList.contains('hidden'),false);
 assert.equal(a.node('loginForm').elements.username.value,'');
 a.node('portalChoices').onchange({target:{value:'admin'}});
 assert.equal(a.node('usernameRow').classList.contains('hidden'),true);
 const form=a.node('loginForm');form.elements.username.value='incorrect-stale-value';
 const submit=form.onsubmit({preventDefault(){},target:form});
 let req=a.pending.shift();assert.equal(req.url,'/api/auth/login');
 assert.deepEqual(JSON.parse(req.opts.body),{portal:'admin',username:'admin',password:'tayob'});
 req.resolve({status:401,ok:false,json:async()=>({detail:'Test response'})});await submit;
 a.node('portalChoices').onchange({target:{value:'individual'}});form.elements.username.value='named.user';
 const individualSubmit=form.onsubmit({preventDefault(){},target:form});
 req=a.pending.shift();assert.deepEqual(JSON.parse(req.opts.body),{username:'named.user',password:'tayob'});
 req.resolve({status:401,ok:false,json:async()=>({detail:'Test response'})});await individualSubmit;
 const prod=fixture();prod.pending.shift().resolve(ok({status:'ok',demo:false}));await flush();
 assert.equal(prod.node('usernameRow').classList.contains('hidden'),false);
 assert.equal(prod.node('loginForm').elements.username.required,true);
 assert.equal(prod.node('individualOption').disabled,true);
 const b=fixture();
 b.pending.shift().reject(new TypeError('Failed to fetch'));await flush();
 assert.equal(b.node('connectionPanel').classList.contains('connection-failed'),true);
 assert.equal(b.node('connectionRetry').classList.contains('hidden'),false);
 assert.equal(b.node('signInButton').disabled,true);
 b.node('connectionRetry').onclick({preventDefault(){}});
 assert.equal(b.pending[0].url,'/api/health');
 b.pending.shift().resolve(ok());await flush();
 assert.equal(b.node('signInButton').disabled,false);
 assert.equal(b.node('connectionPanel').classList.contains('hidden'),true);
 const c=fixture({initialToken:'stale'});
 c.pending.shift().resolve(ok());await flush();
 assert.equal(c.pending[0].url,'/api/auth/me');
 c.pending.shift().resolve({status:401,ok:false,json:async()=>({detail:'Expired'})});await flush();
 assert.equal(c.stored,null);
 assert.equal(c.node('login').classList.contains('hidden'),false);
 assert.equal(c.node('signInButton').disabled,false);
 console.log('PASS: visible startup; blocked session storage; failed health/retry; expired session recovery');
})().catch(e=>{console.error(e);process.exit(1)});
