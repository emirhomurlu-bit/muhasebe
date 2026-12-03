/* Hesapara: cari hesaplar ve kullanıcı yönetimi (index.html'deki api, fm, esc, TK, load kullanılır) */
(()=>{const $=s=>document.querySelector(s),w=$(".w"),ro={admin:"Yönetici",owner:"İşletme sahibi",staff:"Personel"};let ME=null,CR=[],US=[],open=null;
const box=document.createElement("div");
box.innerHTML=`<section class="cd" id="cr"><h2>Cari hesaplar<span class="mu" id="cs"></span></h2>
<form id="pf"><div class="fg"><label>Ad / unvan<input name="n" required maxlength="120"></label><label>Tür<select name="ty"><option value="m">Müşteri</option><option value="t">Tedarikçi</option></select></label><label>Telefon<input name="tel" inputmode="tel"></label><label>Vergi no<input name="vkn"></label><label>Not<input name="nt"></label></div>
<div class="tl" style="margin:12px 0 0"><button class="pr">Cari ekle</button></div></form>
<p class="mu" style="margin:10px 0 4px">Kayıtlarda “Müşteri / tedarikçi” alanına cari adını aynen yazdığında bakiye otomatik hesaplanır. Alacak: bekleyen gelir, borç: bekleyen gider.</p>
<div class="ov"><table><thead><tr><th>Cari</th><th class="r">Alacak</th><th class="r">Borç</th><th class="r">Net</th><th class="r">Gün</th><th></th></tr></thead><tbody id="cb"></tbody></table></div></section>
<section class="cd" id="us" hidden><h2>Kullanıcılar<span class="mu" id="um"></span></h2><div class="tl" style="margin:8px 0 12px"><button type="button" class="ic" id="backupBtn" hidden>Yedeği indir</button><span class="mu" id="backupMsg"></span></div>
<div id="backupHistory" class="mu" style="margin:8px 0 12px"></div>
<form id="uf"><div class="fg"><label>Kullanıcı adı<input name="name" required minlength="3" autocomplete="off"></label><label>Şifre (en az 8)<input type="password" name="password" required minlength="8" autocomplete="new-password"></label><label>Yetki<select name="role"><option value="staff">Personel</option></select></label></div>
<div class="tl" style="margin:12px 0 0"><button class="pr">Kullanıcı ekle</button><span class="ng" id="ue"></span></div></form><div id="ul" style="margin-top:10px"></div></section>`;
while(box.firstChild)w.append(box.firstChild);
const nt=n=>(n>0?"+":n<0?"−":"")+fm(Math.abs(n));
function draw(){$("#cs").textContent=" · "+CR.length+" cari";
$("#cb").innerHTML=CR.length?CR.map(c=>`<tr><td><b>${esc(c.n)}</b><br><small class="mu">${c.ty=="t"?"Tedarikçi":"Müşteri"}${c.tel?" · "+esc(c.tel):""}</small></td><td class="r gi">${fm(c.alacak)}</td><td class="r ge">${fm(c.borc)}</td><td class="r ${c.net>=0?"gi":"ng"}">${nt(c.net)}</td><td class="r">${c.gun||"–"}</td><td class="r"><button class="ic" data-x="${c.id}">Ekstre</button><button class="ic" data-d="${c.id}">✕</button></td></tr>`+(open==c.id?`<tr><td colspan="6">${c.st.length?c.st.map(l=>`<div class="ln"><span>${l.d.slice(8)}.${l.d.slice(5,7)} · ${esc(l.n||"–")}${l.no?" #"+esc(l.no):""} <small class="mu">${l.s=="b"?"bekliyor":"kapandı"}</small></span><b>${nt(l.v)} <small class="mu">bakiye ${nt(l.bal)}</small></b></div>`).join(""):'<span class="mu">Bu cariye bağlı kayıt yok.</span>'}</td></tr>`:"")).join(""):'<tr><td colspan="6" class="mu">Henüz cari yok. Yukarıdan ekleyebilirsin.</td></tr>';
const adm=ME&&ME.role=="admin";$("#us").hidden=!ME||ME.role=="staff";$("#backupBtn").hidden=!adm;$("#um").textContent=ME?" · "+ro[ME.role]+": "+ME.name:"";
$("#uf").role.innerHTML='<option value="staff">Personel</option>'+(adm?'<option value="owner">İşletme sahibi (ayrı veri alanı)</option>':"");
$("#ul").innerHTML=US.map(u=>`<div class="ln"><span>${esc(u.name)} · ${ro[u.role]}${adm?" · işletme #"+u.owner:""}</span>${u.id==ME.id||u.id==1?"":`<button class="ic" data-u="${u.id}">Sil</button>`}</div>`).join("")}
async function loadBackupHistory(){
  const el=$("#backupHistory");
  try{
    const r=await fetch("/api/backups",{headers:{Authorization:"Bearer "+TK}});
    if(!r.ok)throw r.status;
    const data=await r.json();
    const files=data.backups||[];
    el.innerHTML="<b>Yedekleme geçmişi</b>"+(
      files.length
        ? files.map(f=>`<div style="padding:6px 0">${esc(f.date)} · ${(f.size/1024/1024).toFixed(2)} MB</div>`).join("")
        : "<div>Henüz kayıtlı yedek yok.</div>"
    );
  }catch(e){
    el.textContent="Yedek geçmişi yüklenemedi.";
  }
}
  async function refresh(){
  ME=await api("GET","/api/me");
  CR=await api("GET","/api/cari");
  US=ME.role=="staff"?[]:await api("GET","/api/users");
  draw();
  if(ME.role=="admin")loadBackupHistory();
}
$("#backupBtn").onclick=async()=>{
  const b=$("#backupBtn"),m=$("#backupMsg");
  b.disabled=true;
  m.textContent="Yedek hazırlanıyor…";
  try{
    const r=await fetch("/api/backup",{headers:{Authorization:"Bearer "+TK}});
    if(!r.ok)throw r.status;
    const blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;
    a.download="muhasebe-yedek.zip";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    m.textContent="Yedek indirildi.";
  }catch(e){
    m.textContent="Yedek indirilemedi. Tekrar dene.";
  }finally{
    b.disabled=false;
  }
};
$("#pf").onsubmit=async e=>{e.preventDefault();const f=e.target,b=Object.fromEntries(new FormData(f));try{await api("POST","/api/parties",b);f.reset();await refresh()}catch(x){}};
$("#cb").onclick=async e=>{const b=e.target.closest("button");if(!b)return;if(b.dataset.x){open=open==b.dataset.x?null:b.dataset.x;draw()}else if(confirm("Bu cari silinsin mi? Bağlı kayıtlar silinmez.")){await api("DELETE","/api/parties/"+b.dataset.d);await refresh()}};
$("#uf").onsubmit=async e=>{e.preventDefault();const f=e.target;try{await api("POST","/api/users",Object.fromEntries(new FormData(f)));f.reset();$("#ue").textContent="";await refresh()}catch(x){$("#ue").textContent=x==409?"Bu kullanıcı adı alınmış.":"Kullanıcı eklenemedi."}};
$("#ul").onclick=async e=>{const b=e.target.closest("[data-u]");if(b&&confirm("Kullanıcı silinsin mi?")){await api("DELETE","/api/users/"+b.dataset.u);await refresh()}};
const _l=load;load=async function(){await _l();refresh().catch(()=>{})};if(TK)refresh().catch(()=>{});
})();
