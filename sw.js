const C="hesapara-v3",A=["./","./hesapara.css","./hesapara.js","./hesapara-fin.js","./hesapara-rapor.js","./hesapara-admin.js","./fatura.html","./index.html","./manifest.webmanifest","./rehber.html","./icon-192.png","./icon-512.png"];
self.addEventListener("install",e=>e.waitUntil(caches.open(C).then(c=>c.addAll(A))));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!=C).map(x=>caches.delete(x))))));
self.addEventListener("fetch",e=>{if(e.request.method!="GET"||new URL(e.request.url).pathname.startsWith("/api"))return;
e.respondWith(fetch(e.request).then(r=>{if(r.ok&&new URL(e.request.url).origin==location.origin){const c=r.clone();caches.open(C).then(x=>x.put(e.request,c))}return r})
.catch(()=>caches.match(e.request).then(r=>r||caches.match("./index.html"))))});
