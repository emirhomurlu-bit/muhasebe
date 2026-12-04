/* Hesapara: yönetici paneli, paketler ve abonelikler (index.html'deki api, fm, esc, k, T, TK, load kullanılır) */
(()=>{const $=s=>document.querySelector(s),w=$(".w"),hd=w.querySelector(".hd");
let PK=[],SB=[],xp=null,xc=null,dx=null,dy=null,on=false;
const tab=document.createElement("nav");tab.className="tb";tab.hidden=true;tab.setAttribute("aria-label","Bölümler");
tab.innerHTML='<button class="on" data-v="m">Muhasebe</button><button data-v="y">Yönetim</button>';hd.after(tab);
const box=document.createElement("div");box.id="adm";box.hidden=true;
box.innerHTML=`<section class="ak" id="ak"></section>
<section class="cd"><h2>Paketler<button class="pr" id="apn" type="button">+ Yeni paket</button></h2><p class="mu" id="am2" role="status" style="margin:0 0 8px"></p><div class="pg3" id="apl"></div>
<form id="apf" hidden><div class="fg" style="margin-top:14px">
<label>Paket adı<input name="n" required maxlength="60"></label>
<label>Aylık ücret (₺)<input type="number" name="m" min="0" step="1" inputmode="decimal" required></label>
<label>Yıllık ücret (₺)<input type="number" name="y" min="0" step="1" inputmode="decimal" required></label>
<label>Kullanıcı limiti<input type="number" name="u" min="1" value="1" required></label>
<label>Aylık kayıt limiti (0 = sınırsız)<input type="number" name="l" min="0" value="0" required></label>
<label>Finansal asistan<select name="ai"><option value="1">Var</option><option value="0">Yok</option></select></label></div>
<div class="tl" style="margin:12px 0 0"><button class="pr">Kaydet</button><button type="button" id="apc">Vazgeç</button></div></form></section>
<section class="cd"><h2>Müşteriler ve abonelikler<button class="pr" id="acn" type="button">+ Yeni müşteri</button></h2>
<form id="acf" hidden style="margin-bottom:14px"><div class="fg">
<label>İşletme adı<input name="n" required maxlength="120"></label>
<label>Yetkili / telefon<input name="t" maxlength="80"></label>
<label>Kullanıcı adı (giriş)<input name="user" autocapitalize="none" autocomplete="off" spellcheck="false" maxlength="40"></label>
<label>Parola<input type="password" name="password" autocomplete="new-password" minlength="8"></label>
<label>Paket<select name="p"></select></label>
<label>Ödeme dönemi<select name="b"><option value="m">Aylık</option><option value="y">Yıllık</option></select></label>
<label>Başlangıç<input type="date" name="d" required></label>
<label>Sonraki ödeme<input type="date" name="nx" required></label>
<label>Durum<select name="s"><option value="a">Aktif</option><option value="t">Deneme</option><option value="s">Askıda</option><option value="i">İptal</option></select></label></div>
<div class="tl" style="margin:12px 0 0"><button class="pr">Kaydet</button><button type="button" id="acc">Vazgeç</button><span class="ng" id="ae" role="alert"></span></div></form>
<div class="ov"><table style="min-width:640px"><thead><tr><th>İşletme</th><th>Paket</th><th>Sonraki ödeme</th><th>Durum</th><th></th></tr></thead><tbody id="atb"></tbody></table></div>
<p class="mu" style="margin:10px 0 0;font-size:12px">Askıya alınan veya iptal edilen işletme giriş yapamaz, açık oturumu da sonlanır. Verisi silinmez; yeniden aktif edince aynen döner.</p></section>`;
w.append(box);
const AP=$("#apf"),AC=$("#acf"),pk=id=>PK.find(p=>p.id==id),fd=d=>d.split("-").reverse().join(".");
const am=(d,n)=>{const[y,m,g]=d.split("-").map(Number),t=new Date(y,m-1+n,1);t.setDate(Math.min(g,new Date(t.getFullYear(),t.getMonth()+1,0).getDate()));return t.toLocaleDateString("sv")};
const ST={a:"Aktif",t:"Deneme",s:"Askıda",i:"İptal"},late=c=>(c.s=="a"||c.s=="t")&&c.nx<T;
function setView(v){const y=v=="y";tab.querySelectorAll("button").forEach(b=>b.classList.toggle("on",b.dataset.v==v));
[...w.children].forEach(e=>{if(e!==hd&&e!==tab&&e!==box)e.classList.toggle("vh",y)});const mn=hd.querySelector(".mn");if(mn)mn.classList.toggle("vh",y);box.hidden=!y}
tab.onclick=e=>{const b=e.target.closest("button");if(b)setView(b.dataset.v)};
function draw(){const live=SB.filter(c=>c.s=="a"),mrr=live.reduce((s,c)=>{const p=pk(c.p);return s+(p?(c.b=="y"?p.y/12:p.m):0)},0),od=SB.filter(late).length;
$("#ak").innerHTML=k("Aylık yinelenen gelir",fm(mrr),"Aktif abonelikler","gi")+k("Aktif abonelik",live.length,"Toplam müşteri: "+SB.length,"")+k("Deneme",SB.filter(c=>c.s=="t").length,"Deneme sürecinde","")+k("Geciken ödeme",od,od?"Takip gerekiyor":"Gecikme yok",od?"ng":"gi");
$("#apl").innerHTML=PK.map(p=>`<div class="cd pc"><b>${esc(p.n)}</b><div class="pf">${fm(p.m)}<small> /ay</small></div><small class="mu">Yıllık ${fm(p.y)}</small><ul><li>${p.u} kullanıcı</li><li>${p.l?p.l+" kayıt/ay":"Sınırsız kayıt"}</li><li>${p.ai?"Finansal asistan":"Asistan yok"}</li></ul><div><span class="mu">${SB.filter(c=>c.p==p.id&&c.s!="i").length} müşteri</span><br><button class="ic" data-pa="ed" data-i="${p.id}">✎ Düzenle</button><button class="ic" data-pa="del" data-i="${p.id}">${dx==p.id?"Emin misin?":"✕ Sil"}</button></div></div>`).join("");
$("#atb").innerHTML=SB.length?SB.slice().sort((a,b)=>a.nx.localeCompare(b.nx)).map(c=>{const p=pk(c.p),l=late(c),cl=l?"x":{a:"o",t:"b",s:"n",i:"x"}[c.s];
return `<tr><td><b>${esc(c.n)}</b><br><small class="mu">@${esc(c.user)}${c.t?" · "+esc(c.t):""}</small></td><td>${p?esc(p.n):"–"}<br><small class="mu">${c.b=="y"?"Yıllık":"Aylık"}${p?" · "+fm(c.b=="y"?p.y:p.m):""}</small></td><td class="${l?"ng":""}">${c.nodef?"–":fd(c.nx)}</td><td><span class="ch ${cl}">${c.nodef?"Tanımsız":l?"Gecikmiş":ST[c.s]}</span></td><td class="r">${c.nodef?"":`<button class="ic" data-ca="pay" data-i="${c.owner}">Ödeme alındı</button>`}<button class="ic" data-ca="ed" data-i="${c.owner}" aria-label="Düzenle">✎</button>${c.nodef?"":`<button class="ic" data-ca="tg" data-i="${c.owner}">${c.s=="s"||c.s=="i"?"Aktifleştir":"Askıya al"}</button>`}<button class="ic" data-ca="del" data-i="${c.owner}" aria-label="Sil">${dy==c.owner?"Sil?":"✕"}</button></td></tr>`}).join(""):'<tr><td colspan="5" class="mu">Henüz müşteri yok. “Yeni müşteri” ile ilk işletmeyi ekle.</td></tr>'}
async function ref(){const me=await api("GET","/api/me");on=me.role=="admin";tab.hidden=!on;if(!on){setView("m");return}
[PK,SB]=await Promise.all([api("GET","/api/packages"),api("GET","/api/subs")]);draw()}
$("#apn").onclick=()=>{xp=null;AP.reset();AP.hidden=false;AP.n.focus()};
$("#apc").onclick=()=>{AP.hidden=true;xp=null};
AP.onsubmit=async e=>{e.preventDefault();const b=Object.fromEntries(new FormData(AP));if(xp)b.id=xp;try{await api("POST","/api/packages",b);xp=null;AP.hidden=true;await ref()}catch(x){$("#am2").textContent="Paket kaydedilemedi."}};
$("#apl").onclick=async e=>{const b=e.target.closest("button"),mg=$("#am2");mg.textContent="";if(!b)return;const p=pk(b.dataset.i);if(!p)return;
if(b.dataset.pa=="ed"){xp=p.id;AP.hidden=false;AP.n.value=p.n;AP.m.value=p.m;AP.y.value=p.y;AP.u.value=p.u;AP.l.value=p.l;AP.ai.value=p.ai;AP.scrollIntoView({behavior:"smooth",block:"nearest"})}
else if(dx==p.id){dx=null;try{await api("DELETE","/api/packages/"+p.id);await ref()}catch(x){mg.textContent=x==409?"Bu pakette müşteri var ya da son paket. Önce müşterilerin paketini değiştir.":"Paket silinemedi."}}else dx=p.id;draw()};
function openC(c){xc=c?c.owner:null;AC.reset();AC.p.innerHTML=PK.map(p=>`<option value="${p.id}">${esc(p.n)}</option>`).join("");
AC.n.value=c?c.n:"";AC.t.value=c?c.t:"";AC.user.value=c?c.user:"";AC.user.readOnly=!!c;AC.user.required=!c;AC.password.required=!c;AC.password.placeholder=c?"Boş bırakırsan değişmez":"En az 8 karakter";
AC.p.value=c?c.p:PK[0].id;AC.b.value=c?c.b:"m";AC.d.value=c?c.d:T;AC.nx.value=c?c.nx:am(T,1);AC.s.value=c?c.s:"a";$("#ae").textContent="";AC.hidden=false;AC.scrollIntoView({behavior:"smooth",block:"nearest"})}
$("#acn").onclick=()=>{if(PK.length)openC()};
$("#acc").onclick=()=>{AC.hidden=true;xc=null};
AC.onchange=e=>{if(!xc&&(e.target.name=="d"||e.target.name=="b")&&AC.d.value)AC.nx.value=am(AC.d.value,AC.b.value=="y"?12:1)};
AC.onsubmit=async e=>{e.preventDefault();const b=Object.fromEntries(new FormData(AC));if(xc)b.owner=xc;if(!b.password)delete b.password;
try{await api("POST","/api/subs",b);xc=null;AC.hidden=true;await ref()}catch(x){$("#ae").textContent=x==409?"Bu kullanıcı adı alınmış.":"Bilgileri kontrol et: kullanıcı adı en az 3 karakter (küçük harf, rakam, . _ -), parola en az 8 karakter."}};
$("#atb").onclick=async e=>{const b=e.target.closest("button");if(!b)return;const id=+b.dataset.i,c=SB.find(x=>x.owner==id);if(!c)return;const a=b.dataset.ca;
try{if(a=="ed"){dy=null;openC(c);return}
if(a=="pay"){dy=null;await api("POST","/api/subs/"+id+"/pay")}
else if(a=="tg"){dy=null;await api("POST","/api/subs/"+id+"/toggle")}
else if(dy==id){dy=null;await api("DELETE","/api/users/"+id)}else{dy=id;draw();return}
await ref()}catch(x){}};
$("#lo").addEventListener("click",()=>{setView("m");tab.hidden=true;on=false});
const _l=load;load=async function(){await _l();ref().catch(()=>{})};if(TK)ref().catch(()=>{});
})();
