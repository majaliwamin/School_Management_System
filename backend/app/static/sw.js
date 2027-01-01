const CACHE='school-public-v092';
const PUBLIC=['/offline.html','/styles.css?v=0.9.2','/assets/school-logo.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(PUBLIC))));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('school-public-')&&k!==CACHE).map(k=>caches.delete(k))))));
self.addEventListener('fetch',e=>{
 const r=e.request,u=new URL(r.url);
 if(r.method!=='GET'||u.origin!==self.location.origin||u.pathname.startsWith('/api/'))return;
 if(r.mode==='navigate')e.respondWith(fetch(r).catch(()=>caches.match('/offline.html')));
 else if(PUBLIC.includes(u.pathname+u.search))e.respondWith(fetch(r).catch(()=>caches.match(r)));
});
