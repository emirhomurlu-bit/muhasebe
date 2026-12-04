/* Hesapara 3. ve 4. aşama: kasa/banka hesapları ve faturalar (index.html'deki api, fm, esc, TK, load kullanılır) */
(()=>{const $=s=>document.querySelector(s),w=$(".w"),td=()=>new Date(Date.now()-new Date().getTimezoneOffset()*6e4).toISOString().slice(0,10);let AC=[],MV=[],IV=[],PT=[],ao=null;
const box=document.createElement("div");
box.innerHTML=`<section class="cd" id="ka"><h2>Kasa ve banka<span class="mu" id="kt"></span></h2>
<form id="af2"><div class="fg"><label>Hesap adı<input name="n" required maxlength="120"></label><label>Tür<select name="ty"><option value="k">Kasa</option><option value="b">Banka</option></select></label><label>Açılış bakiyesi<input name="open" type="number" step="0.01" value="0"></label></div><div class="tl" style="margin:12px 0 0"><button class="pr">Hesap ekle</button></div></form><div id="al" style="margin-top:10px"></div></section>
<section class="cd" id="fa"><h2>Faturalar</h2>
<form id="vf"><div class="fg"><label>Firma unvanın<input name="fr" maxlength="120"></label><label>Müşteri<input name="p" list="pl" required maxlength="120"><datalist id="pl"></datalist></label><label>Fatura tarihi<input name="d" type="date" required></label><label>Vade<input name="due" type="date"></label></div><div id="vi"></div>
<div class="tl" style="margin:8px 0"><button type="button" class="ic" id="va">+ Satır ekle</button></div><label>Not<input name="nt" maxlength="400"></label>
<div class="tl" style="margin:12px 0 0"><button class="pr">Fatura oluştur</button><span class="ng" id="vt"></span></div></form>
<div class="ov"><table><thead><tr><th>No</th><th>Müşteri</th><th class="r">Toplam</th><th></th></tr></thead><tbody id="vb"></tbody></table></div></section>`;
while(box.firstChild)w.append(box.firstChild);
const row=()=>{const d=document.createElement("div");d.className="fg";d.innerHTML=`<label>Açıklama<input data-k="n" required maxlength="200"></label><label>Adet<input data-k="q" type="number" step="any" min="0.001" value="1" required></label><label>Birim fiyat<input data-k="p" type="number" step="0.01" min="0" required></label><label>KDV %<select data-k="k"><option>0</option><option>1</option><option>10</option><option selected>20</option></select></label>`;$("#vi").append(d)};
const sg=v=>(v>0?"+":v<0?"−":"")+fm(Math.abs(v));
function draw(){const sum=AC.reduce((t,a)=>t+a.bakiye,0);$("#kt").textContent=" · toplam "+fm(sum);
$("#al").innerHTML=AC.length?AC.map(a=>{const ms=MV.filter(m=>m.a==a.id).sort((x,y)=>y.d.localeCompare(x.d));
return `<div class="ln"><span><b>${esc(a.n)}</b> <small class="mu">${a.ty=="b"?"Banka":"Kasa"}</small></span><b class="${a.bakiye<0?"ng":""}">${fm(a.bakiye)} <button class="ic" data-o="${a.id}">Hareketler</button><button class="ic" data-x="${a.id}">✕</button></b></div>`+(ao==a.id?`<form class="mf" data-a="${a.id}"><div class="fg"><label>Tarih<input name="d" type="date" required value="${td()}"></label><label>Yön<select name="t"><option value="g">Giriş</option><option value="e">Çıkış</option></select></label><label>Tutar<input name="v" type="number" step="0.01" min="0.01" required></label><label>Not<input name="n" maxlength="200"></label><label>Virman (karşı hesap)<select name="x"><option value="">Yok</option>${AC.filter(c=>c.id!=a.id).map(c=>`<option value="${c.id}">${esc(c.n)}</option>`).join("")}</select></label></div><div class="tl" style="margin:10px 0"><button class="pr">Hareket ekle</button></div>${ms.map(m=>`<div class="ln"><span>${m.d.slice(8)}.${m.d.slice(5,7)} · ${esc(m.n||"–")}</span><b>${sg(m.t=="g"?m.v:-m.v)} <button type="button" class="ic" data-m="${m.id}">✕</button></b></div>`).join("")}</form>`:"")}).join(""):'<p class="mu">Henüz hesap yok. Kasa veya banka hesabı ekleyebilirsin.</p>';
$("#pl").innerHTML=PT.map(p=>`<option value="${esc(p.n)}">`).join("");
$("#vb").innerHTML=IV.length?IV.sort((a,b)=>b.d.localeCompare(a.d)).map(v=>`<tr><td><b>${esc(v.no)}</b><br><small class="mu">${v.d.slice(8)}.${v.d.slice(5,7)}.${v.d.slice(0,4)}</small></td><td>${esc(v.p)}</td><td class="r">${fm(v.top)}</td><td class="r"><a class="ic" href="fatura.html?id=${v.id}" target="_blank" rel="noopener">PDF</a><button class="ic" data-v="${v.id}">✕</button></td></tr>`).join(""):'<tr><td colspan="4" class="mu">Henüz fatura yok.</td></tr>'}
async function refresh(){[AC,MV,IV,PT]=await Promise.all(["accounts","movements","invoices","cari"].map(x=>api("GET","/api/"+x)));draw()}
const fd=f=>Object.fromEntries(new FormData(f));
$("#af2").onsubmit=async e=>{e.preventDefault();try{await api("POST","/api/accounts",fd(e.target));e.target.reset();await refresh()}catch(x){}};
$("#al").onclick=async e=>{const b=e.target.closest("button");if(!b)return;const d=b.dataset;
if(d.o){ao=ao==d.o?null:d.o;draw()}else if(d.x){if(confirm("Hesap ve hareketleri silinsin mi?")){await api("DELETE","/api/accounts/"+d.x);ao=null;await refresh()}}else if(d.m){await api("DELETE","/api/movements/"+d.m);await refresh()}};
$("#al").onsubmit=async e=>{e.preventDefault();const f=e.target,b=fd(f),a=f.dataset.a;try{await api("POST","/api/movements",{a,d:b.d,t:b.t,v:b.v,n:b.n});
if(b.x)await api("POST","/api/movements",{a:b.x,d:b.d,t:b.t=="g"?"e":"g",v:b.v,n:"Virman"+(b.n?" · "+b.n:"")});await refresh()}catch(x){}};
$("#va").onclick=row;row();$("#vf").d.value=td();
$("#vf").onsubmit=async e=>{e.preventDefault();const f=e.target,b=fd(f);b.items=[...$("#vi").children].map(r=>Object.fromEntries([...r.querySelectorAll("[data-k]")].map(i=>[i.dataset.k,i.value])));
try{const r=await api("POST","/api/invoices",b);localStorage.setItem("hp_firma",b.fr);f.reset();$("#vi").innerHTML="";row();f.d.value=td();f.fr.value=b.fr;$("#vt").textContent="";await refresh();open("fatura.html?id="+r.id,"_blank")}catch(x){$("#vt").textContent="Fatura oluşturulamadı, alanları kontrol et."}};
$("#vb").onclick=async e=>{const b=e.target.closest("[data-v]");if(b&&confirm("Fatura silinsin mi?")){await api("DELETE","/api/invoices/"+b.dataset.v);await refresh()}};
try{$("#vf").fr.value=localStorage.getItem("hp_firma")||""}catch(e){}
const _l=load;load=async function(){await _l();refresh().catch(()=>{})};if(TK)refresh().catch(()=>{});
})();
