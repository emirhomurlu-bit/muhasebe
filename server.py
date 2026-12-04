#!/usr/bin/env python3
"""Muhasebe Paneli sunucusu: yalnizca Python 3 gerektirir (ek paket yok). Calistir: python3 server.py"""
import os, json, time, re, math, sqlite3, hashlib, hmac, secrets, calendar, threading, mimetypes, io, zipfile, shutil, unicodedata
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PANEL_DATA", os.path.join(BASE, "data"))
PORT = int(os.environ.get("PORT", "8080"))
TRUST_PROXY = os.environ.get("TRUST_PROXY", "1") == "1"  # Railway proxy arkasinda 1; dogrudan internete aciksa 0
os.makedirs(DATA, exist_ok=True)
mimetypes.add_type("application/manifest+json", ".webmanifest")
L = threading.RLock()
fails = {}; AF = {}
AI_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
TL = threading.local(); TD = {}
SCH = """PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS rec(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rule(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gen(rid TEXT, ym TEXT, PRIMARY KEY(rid, ym));
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS party(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS acct(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mov(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inv(id TEXT PRIMARY KEY, js TEXT NOT NULL);"""
def tdb(o):
    """Her isletme (owner) icin ayri veritabani: 1 numarali isletme eski panel.db'yi kullanir (veri tasinmaz)."""
    with L:
        if o not in TD:
            c = sqlite3.connect(os.path.join(DATA, "panel.db" if o == 1 else "t%d.db" % o), check_same_thread=False, isolation_level=None)
            c.executescript(SCH); TD[o] = c
        return TD[o]
class _P:
    def __getattr__(s, n): return getattr(TL.c, n)
db = _P()  # her istek kendi isletmesinin veritabanina yonlenir
AUTH_SCH = """CREATE TABLE IF NOT EXISTS usr(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, pw TEXT, role TEXT, owner INTEGER);
CREATE TABLE IF NOT EXISTS ses(tok TEXT PRIMARY KEY, uid INTEGER, exp INTEGER);
CREATE TABLE IF NOT EXISTS pkg(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sub(owner INTEGER PRIMARY KEY, js TEXT NOT NULL);"""
auth = sqlite3.connect(os.path.join(DATA, "auth.db"), check_same_thread=False, isolation_level=None)
auth.executescript(AUTH_SCH)

def close_databases():
    global auth, TD

    for conn in list(TD.values()):
        conn.close()

    TD.clear()
    auth.close()
    TL.c = None


def reopen_databases():
    global auth, TD

    TD.clear()

    auth = sqlite3.connect(
        os.path.join(DATA, "auth.db"),
        check_same_thread=False,
        isolation_level=None
    )

    auth.executescript(AUTH_SCH)

    TL.c = None
def kv(k):
    r = db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else None
def setkv(k, v): db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, v))
def rev(): return int(kv("rev") or 0)
def bump():
    n = rev() + 1; setkv("rev", str(n)); return n
def norm(s):
    """Cari eslestirme: buyuk/kucuk harf, Turkce karakter ve aksan farki yok sayilir (Akın = AKIN = akin)."""
    s = unicodedata.normalize("NFKD", str(s).replace("İ", "I").replace("ı", "i"))
    return "".join(c for c in s if not unicodedata.combining(c)).casefold().strip()
def hp(p, salt): return hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 200000).hex()

def mkpw(p):
    s = secrets.token_bytes(16); return s.hex() + ":" + hp(p, s)

def init_pw():
    """Ilk kurulumda yonetici (id=1, PANEL_USER varsayilan 'admin') olusur; PANEL_PASSWORD tanimliysa her acilista onun sifresine sifirlanir."""
    env = os.environ.get("PANEL_PASSWORD")
    if auth.execute("SELECT 1 FROM usr").fetchone() is None:
        pw = env or secrets.token_urlsafe(8)
        if not env: print("Ilk giris: admin /", pw, flush=True)
        auth.execute("INSERT INTO usr(id,name,pw,role,owner) VALUES(1,?,?,'admin',1)", (os.environ.get("PANEL_USER", "admin").lower(), mkpw(pw)))
    elif env: auth.execute("UPDATE usr SET pw=? WHERE id=1", (mkpw(env),))

DR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
def clean(r):
    a = float(r["a"]); k = float(r.get("k", 0)); s = lambda v, n=200: str(v or "")[:n]
    if not (a > 0 and math.isfinite(a)) or r["t"] not in ("g", "e") or not DR.match(str(r["d"])): raise ValueError
    time.strptime(r["d"], "%Y-%m-%d")
    o = {"id": s(r["id"], 40), "t": r["t"], "d": r["d"], "p": s(r.get("p")), "n": s(r.get("n")), "c": s(r.get("c"), 60),
         "a": round(a, 2), "k": k if 0 <= k <= 100 else 0, "no": s(r.get("no"), 60), "s": "b" if r.get("s") == "b" else "o"}
    if r.get("rid"): o["rid"] = s(r["rid"], 40)
    if not o["id"]: raise ValueError
    return o

def ensure():
    """Tekrarlayan kurallardan eksik aylik kayitlari uretir. Gun, ayin gercek gun sayisina gore (28/29/30/31) kisaltilir."""
    with L:
        today = time.strftime("%Y-%m-%d"); ch = False
        for rid, js in db.execute("SELECT id, js FROM rule").fetchall():
            r = json.loads(js); y, m = int(r["from"][:4]), int(r["from"][5:7])
            while "%04d-%02d" % (y, m) <= today[:7]:
                ym = "%04d-%02d" % (y, m)
                d = "%s-%02d" % (ym, min(int(r["day"]), calendar.monthrange(y, m)[1]))
                if d <= today and not db.execute("SELECT 1 FROM gen WHERE rid=? AND ym=?", (rid, ym)).fetchone():
                    rec = {"id": "r%s-%s" % (rid, ym), "t": r["t"], "d": d, "p": r.get("p", ""), "n": r.get("n", ""), "c": r["c"],
                           "a": r["a"], "k": r["k"], "no": "", "s": "b", "rid": rid}
                    db.execute("INSERT OR IGNORE INTO rec VALUES(?,?)", (rec["id"], json.dumps(rec, ensure_ascii=False)))
                    db.execute("INSERT INTO gen VALUES(?,?)", (rid, ym)); ch = True
                m += 1
                if m > 12: y, m = y + 1, 1
        if ch: bump()

def ensure_all():
    with L:
        for (o,) in auth.execute("SELECT DISTINCT owner FROM usr").fetchall():
            TL.c = tdb(o); ensure()

def add_months(d, n):
    """YYYY-MM-DD tarihine n ay ekler; gun, hedef ayin gercek gun sayisina kisaltilir."""
    y, m, g = int(d[:4]), int(d[5:7]), int(d[8:10]); m += n; y += (m - 1) // 12; m = (m - 1) % 12 + 1
    return "%04d-%02d-%02d" % (y, m, min(g, calendar.monthrange(y, m)[1]))

def sub_blocked(owner):
    """Isletmenin aboneligi askidaysa veya iptalse True (yonetici hesaplari hic engellenmez)."""
    with L: r = auth.execute("SELECT js FROM sub WHERE owner=?", (owner,)).fetchone()
    return bool(r) and json.loads(r[0]).get("s") in ("s", "i")

def seed_packages():
    with L:
        if auth.execute("SELECT 1 FROM pkg").fetchone() is None:
            for i, o in (("p1", {"n": "Başlangıç", "m": 499, "y": 4990, "u": 1, "l": 200, "ai": 0}),
                         ("p2", {"n": "Profesyonel", "m": 999, "y": 9990, "u": 3, "l": 1000, "ai": 1}),
                         ("p3", {"n": "Kurumsal", "m": 1999, "y": 19990, "u": 10, "l": 0, "ai": 1})):
                auth.execute("INSERT INTO pkg VALUES(?,?)", (i, json.dumps(o, ensure_ascii=False)))

def fin_summary():
    """Asistana giden ozet: firma adi ve kayit ayrintisi olmadan yalnizca toplamlar."""
    R = [json.loads(r[0]) for r in db.execute("SELECT js FROM rec")]
    now = time.strftime("%Y-%m"); ms = [add_months(now + "-01", -i)[:7] for i in range(5, -1, -1)]
    ay = {m: [0.0, 0.0] for m in ms}; kat = {}; al = bo = kg = ki = 0.0
    for r in R:
        m = r["d"][:7]; v = r["a"] * (1 + r["k"] / 100); kd = r["a"] * r["k"] / 100
        if m in ay: ay[m][0 if r["t"] == "g" else 1] += r["a"]
        if m == now:
            if r["t"] == "e": kat[r["c"]] = kat.get(r["c"], 0) + r["a"]
            if r["t"] == "g": kg += kd
            else: ki += kd
        if r["s"] == "b":
            if r["t"] == "g": al += v
            else: bo += v
    r2 = lambda v: round(v, 2)
    return json.dumps({"para_birimi": "TRY", "bu_ay": now,
        "aylik_ozet_kdv_haric": {m: {"gelir": r2(v[0]), "gider": r2(v[1]), "kar": r2(v[0] - v[1])} for m, v in ay.items()},
        "bu_ay_gider_kategorileri": {k: r2(v) for k, v in kat.items()},
        "bekleyen_alacak_kdv_dahil": r2(al), "bekleyen_borc_kdv_dahil": r2(bo),
        "bu_ay_hesaplanan_kdv": r2(kg), "bu_ay_indirilecek_kdv": r2(ki)}, ensure_ascii=False)

AI_SYS = ("Sen Hesapara panelinin finansal asistanısın. YALNIZCA işletmenin finansal konularında (gelir, gider, kâr, nakit akışı, KDV, tahsilat, borç/alacak, bütçe, maliyet düşürme, genel muhasebe kavramları) yanıt ver. "
    "Uygulamanın nasıl kullanıldığını, yazılımı, kişisel ya da finans dışı konuları sorarlarsa kibarca reddet ve yalnızca finansal konularda yardımcı olabileceğini söyle. "
    "Aşağıdaki özet verilere dayan, olmayan rakam uydurma. Bağlayıcı vergi veya hukuk kararı verme, gerektiğinde mali müşavire yönlendir. Kısa, net ve sade Türkçe yaz.\n\nİşletmenin özet verileri:\n")

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def out(self, code, obj=None, raw=None, ct="application/json; charset=utf-8", extra_headers=None):
        b = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ct), ("Content-Length", str(len(b))), ("X-Content-Type-Options", "nosniff"),
                     ("Cache-Control", "no-store" if raw is None else "no-cache"),
                     ("X-Frame-Options", "DENY"), ("Referrer-Policy", "same-origin")): self.send_header(k, v)
        for k, v in (extra_headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 8_000_000: raise ValueError
        return json.loads(self.rfile.read(n) or b"{}")
    def token(self): return (self.headers.get("Authorization") or "")[7:]
    def cip(self):
        """Railway gibi proxy arkasinda gercek istemci IP'si: X-Forwarded-For'un son kaydi (guvenilir proxy ekler)."""
        if TRUST_PROXY:
            xff = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
            if xff: return xff
        return self.client_address[0]
    def authed(self):
        with L:
            r = auth.execute(
                "SELECT u.id,u.name,u.role,u.owner FROM ses s "
                "JOIN usr u ON u.id=s.uid WHERE s.tok=? AND s.exp>?",
                (self.token(), time.time())
            ).fetchone()

        if not r:
            return False

        if r[2] != "admin" and sub_blocked(r[3]):
            self.blocked = True
            return False

        self.u = {
            "id": r[0],
            "name": r[1],
            "role": r[2],
            "owner": r[3]
        }
        TL.c = tdb(r[3])
        return True

    def handle_any(self, m):
        p = urlparse(self.path).path
        try:
            if p.startswith("/api/"):
                with L: r = self.api(m, p)
                if getattr(self, "job", None): return self.run_job()   # yapay zeka cagrisi kilit disinda
                if getattr(self, "slow", 0): time.sleep(self.slow); self.slow = 0   # kilit disinda bekler, diger kullanicilari durdurmaz
                return r
            if m == "GET":
                return self.static(p)
            self.out(405, {"error": "method"})
        except (ValueError, KeyError, TypeError):
            self.out(400, {"error": "bad request"})
        except Exception:
            self.out(500, {"error": "server"})
    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_DELETE(self): self.handle_any("DELETE")
    def api(self, m, p):
        if p == "/api/login" and m == "POST":
            ip = self.cip(); now = time.time()
            with L: F = [t for t in fails.get(ip, []) if now - t < 600]
            if len(F) >= 8: return self.out(429, {"error": "limit"})
            b = self.body(); pw = str(b.get("password", "")); nm = str(b.get("user") or "admin").strip().lower()[:40]
            with L: u = auth.execute("SELECT id,pw,role,owner FROM usr WHERE name=?", (nm,)).fetchone()
            ok = False
            if u: salt, h = u[1].split(":"); ok = hmac.compare_digest(hp(pw, bytes.fromhex(salt)), h)
            else: hp(pw, bytes(16))  # kullanici var/yok sure farkini gizler
            if ok:
                if u[2] != "admin" and sub_blocked(u[3]): return self.out(403, {"error": "askida"})
                tok = secrets.token_urlsafe(32)
                with L:
                    auth.execute("INSERT INTO ses VALUES(?,?,?)", (tok, u[0], int(now) + 24 * 3600))
                    auth.execute("DELETE FROM ses WHERE exp<?", (now,))
                with L: fails.pop(ip, None)
                return self.out(200, {"token": tok})
            with L:
                fails[ip] = F + [now]
                for k in [k for k, v in fails.items() if not v or now - v[-1] >= 600]: fails.pop(k, None)
            self.slow = 1; return self.out(401, {"error": "pw"})
        if not self.authed(): return self.out(401, {"error": "askida" if getattr(self, "blocked", 0) else "auth"})
        if p == "/api/backups" and m == "GET":
            if self.u["role"] != "admin":
                return self.out(403, {"error": "yetki"})
            folder = os.path.join(DATA, "backups")
            os.makedirs(folder, exist_ok=True)
            files = []
            for name in sorted(os.listdir(folder), reverse=True):
                if re.fullmatch(r"backup-\d{4}-\d{2}-\d{2}\.zip", name):
                    path = os.path.join(folder, name)
                    if os.path.isfile(path):
                        files.append({
                            "name": name,
                            "size": os.path.getsize(path),
                            "date": time.strftime(
                                "%d.%m.%Y %H:%M",
                                time.localtime(os.path.getmtime(path))
                            )
                        })
            return self.out(200, {"backups": files})

        if p == "/api/backup" and m == "GET":
            if self.u["role"] != "admin":
                return self.out(403, {"error": "yetki"})
            data = backup_archive()
            filename = "muhasebe-yedek-%s.zip" % time.strftime("%Y-%m-%d")
            return self.out(200, raw=data, ct="application/zip",
                            extra_headers={"Content-Disposition": 'attachment; filename="%s"' % filename})

        if p == "/api/restore" and m == "POST":
            if self.u["role"] != "admin":
                return self.out(403, {"error": "yetki"})

            try:
                body = self.body()
                name = body.get("name", "")

                if body.get("confirm") is not True:
                    return self.out(400, {"error": "Onay gerekli"})

                if not isinstance(name, str) or not re.fullmatch(
                    r"backup-\d{4}-\d{2}-\d{2}\.zip", name
                ):
                    return self.out(400, {"error": "Gecersiz yedek adi"})

                folder = os.path.join(DATA, "backups")
                path = os.path.join(folder, name)

                if not os.path.isfile(path):
                    return self.out(404, {"error": "Yedek bulunamadi"})

                with open(path, "rb") as f:
                    data = f.read()

                validate_backup(data)
                safety_name = backup_before_restore()
                apply_restore(data)

                return self.out(200, {
                    "ok": True,
                    "safety_backup": safety_name,
                    "message": "Geri yukleme tamamlandi. Yeniden giris yapin."
                })

            except Exception as e:
                print("Geri yukleme hatasi:", e, flush=True)
                return self.out(400, {
                    "error": "Geri yukleme tamamlanamadi"
                })        
        if p == "/api/logout" and m == "POST":
            with L: auth.execute("DELETE FROM ses WHERE tok=?", (self.token(),))
            return self.out(200, {})
        if m == "DELETE" and self.u["role"] == "staff": return self.out(403, {"error": "yetki"})
        if p == "/api/rev" and m == "GET":
            with L:
                return self.out(200, {"rev": rev()})

        if p == "/api/state" and m == "GET":
            ensure()
            with L:
                records = [
                    json.loads(r[0])
                    for r in db.execute("SELECT js FROM rec")
                ]
                rules = [
                    dict(json.loads(r[1]), id=r[0])
                    for r in db.execute("SELECT id, js FROM rule")
                ]
                return self.out(200, {
                    "rev": rev(),
                    "records": records,
                    "rules": rules
                })

        if p == "/api/sync" and m == "POST":
            b = self.body()
            base_rev = b.get("base_rev")

            if type(base_rev) is not int or base_rev < 0:
                return self.out(400, {"error": "invalid_revision"})

            up = [clean(r) for r in b.get("upsert", [])]
            de = [str(i)[:40] for i in b.get("delete", [])]

            if self.u["role"] == "staff" and de:
                return self.out(403, {"error": "yetki"})

            with L:
                if base_rev != rev():
                    return self.out(409, {
                        "error": "revision_conflict",
                        "rev": rev()
                    })

                db.execute("BEGIN")
                try:
                    for r in up:
                        db.execute(
                            "INSERT OR REPLACE INTO rec VALUES(?,?)",
                            (r["id"], json.dumps(r, ensure_ascii=False))
                        )
                    for i in de:
                        db.execute("DELETE FROM rec WHERE id=?", (i,))

                    new_rev = bump()
                    db.execute("COMMIT")
                except Exception:
                    db.execute("ROLLBACK")
                    raise

                return self.out(200, {"rev": new_rev})

        if p == "/api/rules" and m == "POST":
            b = self.body()
            a = float(b["a"])
            day = int(b["day"])
            k = float(b.get("k", 0))
            fr = str(b["from"])

            if not (
                a > 0
                and 1 <= day <= 31
                and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", fr)
                and b["t"] in ("g", "e")
            ):
                raise ValueError

            rule = {
                "t": b["t"],
                "n": str(b.get("n", ""))[:200],
                "p": "",
                "c": str(b["c"])[:60],
                "a": round(a, 2),
                "k": k if 0 <= k <= 100 else 0,
                "day": day,
                "from": fr
            }

            with L:
                db.execute(
                    "INSERT INTO rule VALUES(?,?)",
                    (secrets.token_hex(4), json.dumps(rule, ensure_ascii=False))
                )
            ensure()
            with L:
                return self.out(200, {"rev": bump()})

        if p.startswith("/api/rules/") and m == "DELETE":
            with L:
                db.execute("DELETE FROM rule WHERE id=?", (p[11:],))
                return self.out(200, {"rev": bump()})
        m2 = re.match(r"^/api/(accounts|movements|invoices)(?:/([\w-]{1,40}))?$", p)
        if m2:  # 3. asama: kasa/banka hesaplari ve hareketleri; 4. asama: faturalar
            col, rid = m2.groups(); T = {"accounts": "acct", "movements": "mov", "invoices": "inv"}[col]
            if m == "GET" and not rid:
                with L: rows = [dict(json.loads(r[1]), id=r[0]) for r in db.execute("SELECT id,js FROM %s" % T)]
                if col == "accounts":
                    with L: mv = [json.loads(r[0]) for r in db.execute("SELECT js FROM mov")]
                    for a in rows: a["bakiye"] = round(a["open"] + sum(x["v"] if x["t"] == "g" else -x["v"] for x in mv if x["a"] == a["id"]), 2)
                return self.out(200, rows)
            if m == "POST" and not rid:
                b = self.body(); s = lambda v, n=120: str(v or "")[:n]; num = lambda v: round(float(v), 2)
                if col == "accounts":
                    o = {"n": s(b["n"]).strip(), "ty": "b" if b.get("ty") == "b" else "k", "open": num(b.get("open", 0))}
                    if not o["n"] or not math.isfinite(o["open"]): raise ValueError
                elif col == "movements":
                    o = {"a": s(b["a"], 40), "d": s(b["d"], 10), "t": "g" if b["t"] == "g" else "e", "v": num(b["v"]), "n": s(b.get("n"), 200)}
                    if not (o["v"] > 0 and math.isfinite(o["v"]) and DR.match(o["d"])): raise ValueError
                    time.strptime(o["d"], "%Y-%m-%d")
                    with L:
                        if not db.execute("SELECT 1 FROM acct WHERE id=?", (o["a"],)).fetchone(): raise ValueError
                else:
                    it = []
                    for x in list(b["items"])[:50]:
                        q, pr, k = float(x["q"]), float(x["p"]), float(x.get("k", 20))
                        if not (q > 0 and pr >= 0 and 0 <= k <= 100 and math.isfinite(q * pr)): raise ValueError
                        it.append({"n": s(x["n"], 200), "q": q, "p": round(pr, 2), "k": k})
                    if not it or not DR.match(str(b["d"])): raise ValueError
                    ara = round(sum(x["q"] * x["p"] for x in it), 2); kdv = round(sum(x["q"] * x["p"] * x["k"] / 100 for x in it), 2)
                    o = {"no": s(b.get("no"), 30), "d": b["d"], "due": s(b.get("due"), 10), "p": s(b["p"]).strip(), "fr": s(b.get("fr")),
                         "items": it, "nt": s(b.get("nt"), 400), "ara": ara, "kdv": kdv, "top": round(ara + kdv, 2)}
                    if not o["p"] or (o["due"] and not DR.match(o["due"])): raise ValueError
                    if not o["no"]:
                        with L:
                            k = "invno" + b["d"][:4]; n = int(kv(k) or 0) + 1; setkv(k, str(n)); o["no"] = "HP-%s-%04d" % (b["d"][:4], n)
                i = s(b.get("id"), 40) or secrets.token_hex(4)
                with L:
                    db.execute("INSERT OR REPLACE INTO %s VALUES(?,?)" % T, (i, json.dumps(o, ensure_ascii=False)))
                    return self.out(200, {"id": i, "rev": bump()})
            if m == "DELETE" and rid:
                with L:
                    db.execute("DELETE FROM %s WHERE id=?" % T, (rid,))
                    if col == "accounts":
                        for i, js in db.execute("SELECT id,js FROM mov").fetchall():
                            if json.loads(js)["a"] == rid: db.execute("DELETE FROM mov WHERE id=?", (i,))
                    return self.out(200, {"rev": bump()})
        if p == "/api/me": return self.out(200, self.u)
        if p == "/api/assistant" and m == "POST": return self.assistant()
        if p.startswith("/api/packages") or p.startswith("/api/subs"):
            if self.u["role"] != "admin": return self.out(403, {"error": "yetki"})
            return self.billing(m, p)
        if p.startswith("/api/users"):
            adm = self.u["role"] == "admin"
            if self.u["role"] == "staff": return self.out(403, {"error": "yetki"})
            if p == "/api/users" and m == "GET":
                with L: q = auth.execute("SELECT id,name,role,owner FROM usr" + ("" if adm else " WHERE owner=?"), () if adm else (self.u["owner"],)).fetchall()
                return self.out(200, [dict(zip(("id", "name", "role", "owner"), r)) for r in q])
            if p == "/api/users" and m == "POST":
                b = self.body(); nm = str(b["name"]).strip().lower()[:40]; pw = str(b["password"]); role = b.get("role", "staff")
                if len(nm) < 3 or len(pw) < 8 or role not in ("staff", "owner") or (role == "owner" and not adm): raise ValueError
                try:
                    with L:
                        c = auth.execute("INSERT INTO usr(name,pw,role,owner) VALUES(?,?,?,?)", (nm, mkpw(pw), role, self.u["owner"]))
                        if role == "owner": auth.execute("UPDATE usr SET owner=id WHERE id=?", (c.lastrowid,))
                except sqlite3.IntegrityError: return self.out(409, {"error": "var"})
                return self.out(200, {})
            if m == "DELETE":
                i = int(p[11:])
                with L:
                    r = auth.execute("SELECT owner FROM usr WHERE id=?", (i,)).fetchone()
                    if not r or i in (1, self.u["id"]) or (not adm and r[0] != self.u["owner"]): return self.out(403, {"error": "yetki"})
                    auth.execute("DELETE FROM sub WHERE owner=?", (i,)); auth.execute("DELETE FROM usr WHERE id=? OR owner=?", (i, i)); auth.execute("DELETE FROM ses WHERE uid NOT IN (SELECT id FROM usr)")
                return self.out(200, {})
        if p == "/api/parties" and m == "POST":
            b = self.body(); s = lambda v, n=120: str(v or "")[:n]
            o = {"n": s(b["n"]).strip(), "ty": "t" if b.get("ty") == "t" else "m", "tel": s(b.get("tel"), 30), "vkn": s(b.get("vkn"), 20), "nt": s(b.get("nt"), 300)}
            if not o["n"]: raise ValueError
            i = s(b.get("id"), 40) or secrets.token_hex(4)
            with L:
                db.execute("INSERT OR REPLACE INTO party VALUES(?,?)", (i, json.dumps(o, ensure_ascii=False)))
                return self.out(200, {"id": i, "rev": bump()})
        if p.startswith("/api/parties/") and m == "DELETE":
            with L:
                db.execute("DELETE FROM party WHERE id=?", (p[13:],))
                return self.out(200, {"rev": bump()})
        if p == "/api/cari" and m == "GET":
            with L:
                P = [(r[0], json.loads(r[1])) for r in db.execute("SELECT id,js FROM party")]
                R = [json.loads(r[0]) for r in db.execute("SELECT js FROM rec")]
            tot = lambda r: r["a"] * (1 + r["k"] / 100); out = []
            for i, x in P:
                rs = sorted([r for r in R if norm(r["p"]) == norm(x["n"])], key=lambda r: r["d"])
                bal = 0; st = []
                for r in rs:
                    v = tot(r) * (1 if r["t"] == "g" else -1)
                    if r["s"] == "b": bal += v
                    st.append({"d": r["d"], "n": r["n"], "no": r["no"], "s": r["s"], "v": round(v, 2), "bal": round(bal, 2)})
                al = sum(tot(r) for r in rs if r["t"] == "g" and r["s"] == "b"); bo = sum(tot(r) for r in rs if r["t"] == "e" and r["s"] == "b")
                od = min([r["d"] for r in rs if r["s"] == "b"] or [""])
                gun = int((time.time() - time.mktime(time.strptime(od, "%Y-%m-%d"))) // 86400) if od else 0
                out.append(dict(x, id=i, alacak=round(al, 2), borc=round(bo, 2), net=round(al - bo, 2), gun=gun, st=st))
            return self.out(200, out)
        self.out(404, {"error": "yok"})
    def assistant(self):
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key: return self.out(503, {"error": "kurulu degil"})
        now = time.time(); k = self.u["id"]
        F = [t for t in AF.get(k, []) if now - t < 60]
        if len(F) >= 6: return self.out(429, {"error": "limit"})
        AF[k] = F + [now]
        ms = [{"role": x["role"], "content": str(x["content"])[:1000]} for x in list(self.body().get("messages", []))[-10:]
              if x.get("role") in ("user", "assistant") and str(x.get("content", "")).strip()]
        while ms and ms[0]["role"] != "user": ms.pop(0)
        if not ms or ms[-1]["role"] != "user": raise ValueError
        self.job = {"key": key, "payload": {"model": AI_MODEL, "max_tokens": 700, "system": AI_SYS + fin_summary(), "messages": ms}}

    def run_job(self):
        import urllib.request
        j, self.job = self.job, None
        try:
            rq = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(j["payload"]).encode(),
                headers={"x-api-key": j["key"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
            with urllib.request.urlopen(rq, timeout=40) as r: o = json.loads(r.read())
            return self.out(200, {"reply": "".join(c.get("text", "") for c in o.get("content", []) if c.get("type") == "text").strip()})
        except Exception as e:
            print("Asistan hatasi:", type(e).__name__, flush=True)
            return self.out(502, {"error": "servis"})

    def billing(self, m, p):
        s = lambda v, n=120: str(v or "").strip()[:n]
        def num(v):
            v = float(v)
            if not (0 <= v < 1e9 and math.isfinite(v)): raise ValueError
            return round(v, 2)
        if p == "/api/packages" and m == "GET":
            with L: return self.out(200, [dict(json.loads(r[1]), id=r[0]) for r in auth.execute("SELECT id,js FROM pkg ORDER BY rowid")])
        if p == "/api/packages" and m == "POST":
            b = self.body()
            o = {"n": s(b["n"], 60), "m": num(b["m"]), "y": num(b["y"]), "u": int(b["u"]), "l": int(b["l"]), "ai": 1 if int(b.get("ai", 0)) else 0}
            if not o["n"] or o["u"] < 1 or o["l"] < 0: raise ValueError
            i = s(b.get("id"), 20) or secrets.token_hex(3)
            if not re.fullmatch(r"[\w-]{1,20}", i): raise ValueError
            with L: auth.execute("INSERT OR REPLACE INTO pkg VALUES(?,?)", (i, json.dumps(o, ensure_ascii=False)))
            return self.out(200, {"id": i})
        mp = re.match(r"^/api/packages/([\w-]{1,20})$", p)
        if mp and m == "DELETE":
            with L:
                if any(json.loads(r[0]).get("p") == mp.group(1) for r in auth.execute("SELECT js FROM sub")): return self.out(409, {"error": "kullanimda"})
                if auth.execute("SELECT COUNT(*) FROM pkg").fetchone()[0] < 2: return self.out(409, {"error": "son"})
                auth.execute("DELETE FROM pkg WHERE id=?", (mp.group(1),))
            return self.out(200, {})
        if p == "/api/subs" and m == "GET":
            with L:
                q = auth.execute("SELECT u.id,u.name,s.js FROM usr u LEFT JOIN sub s ON s.owner=u.id WHERE u.role='owner' AND u.owner=u.id AND u.id<>1 ORDER BY u.id").fetchall()
                f = auth.execute("SELECT id FROM pkg ORDER BY rowid").fetchone()
            today = time.strftime("%Y-%m-%d")
            return self.out(200, [dict(json.loads(r[2]), owner=r[0], user=r[1]) if r[2] else
                                  {"owner": r[0], "user": r[1], "n": r[1], "t": "", "p": f[0] if f else "", "b": "m", "d": today, "nx": today, "s": "a", "nodef": 1} for r in q])
        if p == "/api/subs" and m == "POST":
            b = self.body()
            o = {"n": s(b["n"]), "t": s(b.get("t"), 80), "p": s(b["p"], 20), "b": "y" if b.get("b") == "y" else "m",
                 "d": s(b["d"], 10), "nx": s(b["nx"], 10), "s": b.get("s") if b.get("s") in ("a", "t", "s", "i") else "a"}
            if not o["n"] or not DR.match(o["d"]) or not DR.match(o["nx"]): raise ValueError
            time.strptime(o["d"], "%Y-%m-%d"); time.strptime(o["nx"], "%Y-%m-%d")
            with L:
                if not auth.execute("SELECT 1 FROM pkg WHERE id=?", (o["p"],)).fetchone(): raise ValueError
                ow = b.get("owner")
                if ow is None:
                    nm = s(b["user"], 40).lower(); pw = str(b["password"])
                    if not re.fullmatch(r"[a-z0-9._-]{3,40}", nm) or len(pw) < 8: raise ValueError
                    try: c = auth.execute("INSERT INTO usr(name,pw,role,owner) VALUES(?,?,?,0)", (nm, mkpw(pw), "owner"))
                    except sqlite3.IntegrityError: return self.out(409, {"error": "var"})
                    ow = c.lastrowid; auth.execute("UPDATE usr SET owner=id WHERE id=?", (ow,))
                else:
                    ow = int(ow)
                    if not auth.execute("SELECT 1 FROM usr WHERE id=? AND role='owner' AND owner=id AND id<>1", (ow,)).fetchone(): return self.out(404, {"error": "yok"})
                    if b.get("password"):
                        pw = str(b["password"])
                        if len(pw) < 8: raise ValueError
                        auth.execute("UPDATE usr SET pw=? WHERE id=?", (mkpw(pw), ow))
                auth.execute("INSERT OR REPLACE INTO sub VALUES(?,?)", (ow, json.dumps(o, ensure_ascii=False)))
            return self.out(200, {"owner": ow})
        mm = re.match(r"^/api/subs/(\d+)/(pay|toggle)$", p)
        if mm and m == "POST":
            ow = int(mm.group(1))
            with L:
                r = auth.execute("SELECT js FROM sub WHERE owner=?", (ow,)).fetchone()
                if not r: return self.out(404, {"error": "yok"})
                o = json.loads(r[0]); n = 12 if o["b"] == "y" else 1; today = time.strftime("%Y-%m-%d")
                if mm.group(2) == "pay":
                    o["nx"] = add_months(o["nx"], n)
                    if o["nx"] < today: o["nx"] = add_months(today, n)
                    o["s"] = "a"
                else: o["s"] = "a" if o["s"] in ("s", "i") else "s"
                auth.execute("UPDATE sub SET js=? WHERE owner=?", (json.dumps(o, ensure_ascii=False), ow))
            return self.out(200, o)
        return self.out(404, {"error": "yok"})

    def static(self, p):
        root= os.path.realpath(os.path.join(BASE, "static"))
        f = os.path.realpath(os.path.join(root, "index.html" if p == "/" else p.lstrip("/")))
        if not f.startswith(root + os.sep) or not os.path.isfile(f): return self.out(404, {"error": "yok"})
        ct = mimetypes.guess_type(f)[0] or "application/octet-stream"
        if ct.startswith("text/") or ct.endswith("json"): ct += "; charset=utf-8"
        self.out(200, raw=open(f, "rb").read(), ct=ct)

def backup_archive():
    """Tüm işletme veritabanları ve kullanıcı/oturum veritabanı için tutarlı SQLite yedeği üretir."""
    ensure_all()
    mem = io.BytesIO()
    with L, zipfile.ZipFile(mem, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        # Kullanıcılar ve oturumlar
        auth_target = sqlite3.connect(":memory:")
        try:
            auth.backup(auth_target)
            sql_dump = "\n".join(auth_target.iterdump())
            archive.writestr("auth.sql", sql_dump)
        finally:
            auth_target.close()

        # Her işletmenin ayrı veritabanı
        owners = [r[0] for r in auth.execute("SELECT DISTINCT owner FROM usr").fetchall()]
        for owner in owners:
            conn = tdb(owner)
            target = sqlite3.connect(":memory:")
            try:
                conn.backup(target)
                sql_dump = "\n".join(target.iterdump())
                name = "panel.sql" if owner == 1 else "isletme-%s.sql" % owner
                archive.writestr(name, sql_dump)
            finally:
                target.close()
    return mem.getvalue()

def validate_backup(data):
    with zipfile.ZipFile(io.BytesIO(data), "r") as z:
        file_list = z.namelist()
        names = set(file_list)

        if len(file_list) != len(names):
            raise ValueError("Yedekte tekrar eden dosya var")

        if z.testzip() is not None:
            raise ValueError("Yedek dosyası bozuk")

        if "auth.sql" not in names:
            raise ValueError("Kullanıcı yedeği eksik")

        if "panel.sql" not in names:
            raise ValueError("Ana işletme yedeği eksik")

        auth_db = sqlite3.connect(":memory:")

        try:
            auth_db.executescript(z.read("auth.sql").decode("utf-8"))
            auth_check = auth_db.execute(
                "PRAGMA integrity_check"
            ).fetchone()

            if not auth_check or auth_check[0] != "ok":
                raise ValueError("Kullanıcı veritabanı bütünlük hatası")
            
            tables = {
                r[0] for r in auth_db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }

            if not {"usr", "ses"}.issubset(tables):
                raise ValueError("Kullanıcı veritabanı eksik")

            owners = auth_db.execute(
                "SELECT DISTINCT owner FROM usr"
            ).fetchall()

            expected = {"auth.sql"}

            for (owner,) in owners:
                if owner is None or int(owner) < 1:
                    raise ValueError("İşletme numarası geçersiz")

                expected.add(
                    "panel.sql" if int(owner) == 1
                    else "isletme-%s.sql" % int(owner)
                )

            if names != expected:
                raise ValueError("İşletme yedekleri eksik veya fazla")

            for name in expected - {"auth.sql"}:
                con = sqlite3.connect(":memory:")

                try:
                    con.executescript(z.read(name).decode("utf-8"))

                    result = con.execute(
                        "PRAGMA integrity_check"
                    ).fetchone()

                    if not result or result[0] != "ok":
                        raise ValueError("Veritabanı bütünlük hatası")

                    db_tables = {
                        r[0] for r in con.execute(
                            "SELECT name FROM sqlite_master WHERE type='table'"
                        )
                    }

                    required = {"rec", "rule", "gen", "kv", "party"}

                    if not required.issubset(db_tables):
                        raise ValueError("İşletme veritabanı eksik")

                finally:
                    con.close()

        finally:
            auth_db.close()

    return True
def backup_before_restore():
    folder = os.path.join(DATA, "backups")
    os.makedirs(folder, exist_ok=True)

    name = "backup-before-restore-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3) + ".zip"
    path = os.path.join(folder, name)

    data = backup_archive()
    tmp = path + ".tmp"

    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

    os.replace(tmp, path)
    return name
def prepare_restore(data):
    validate_backup(data)    
    folder = os.path.join(
        DATA, "restore-" + secrets.token_hex(8)
    )
    os.makedirs(folder, exist_ok=False)
    prepared = {}

    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as z:
            for name in z.namelist():
                if name == "auth.sql":
                    db_name = "auth.db"
                elif name == "panel.sql":
                    db_name = "panel.db"
                else:
                    owner = re.fullmatch(r"isletme-(\d+)\.sql", name)
                    if not owner:
                        raise ValueError("Gecersiz yedek dosyasi")
                    db_name = "t%s.db" % owner.group(1)

                source = sqlite3.connect(":memory:")
                try:
                    source.executescript(
                        z.read(name).decode("utf-8")
                    )

                    check = source.execute(
                        "PRAGMA integrity_check"
                    ).fetchone()

                    if not check or check[0] != "ok":
                        raise ValueError("Veritabani bozuk")

                    path = os.path.join(folder, db_name)
                    target = sqlite3.connect(path)

                    try:
                        source.backup(target)
                    finally:
                        target.close()

                    prepared[db_name] = path
                finally:
                    source.close()

        return folder, prepared

    except Exception:
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        os.rmdir(folder)
        raise
def is_database_file(name):
    return bool(re.fullmatch(
        r"(auth|panel)\.db(?:-(?:wal|shm|journal))?"
        r"|t\d+\.db(?:-(?:wal|shm|journal))?",
        name
    ))

def recover_interrupted_restore():
    marker = os.path.join(DATA, "restore-state.json")
    if not os.path.isfile(marker):
        return

    with open(marker, "r") as f:
        state = json.load(f)

    rollback_name = state.get("rollback", "")
    stage_name = state.get("stage", "")
    phase = state.get("phase")

    if not re.fullmatch(r"restore-old-[a-f0-9]+", rollback_name):
        raise RuntimeError("Gecersiz kurtarma kaydi")
    if not re.fullmatch(r"restore-[a-f0-9]+", stage_name):
        raise RuntimeError("Gecersiz gecici klasor")
    if phase not in ("moving", "installing"):
        raise RuntimeError("Gecersiz kurtarma asamasi")

    rollback = os.path.join(DATA, rollback_name)
    stage = os.path.join(DATA, stage_name)

    if not os.path.isdir(rollback):
        raise RuntimeError("Kurtarma klasoru bulunamadi")

    old_files = state.get("old_files")

    if phase == "installing" and old_files is None:
        old_files = sorted(os.listdir(rollback))
        state["old_files"] = old_files

        tmp = marker + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, marker)

    if phase == "installing":
        if not isinstance(old_files, list):
            raise RuntimeError("Eski dosya listesi gecersiz")
        if not {"auth.db", "panel.db"}.issubset(old_files):
            raise RuntimeError("Eski veritabanlari eksik")
        if any(not is_database_file(n) for n in old_files):
            raise RuntimeError("Gecersiz eski dosya")

    rollback_files = os.listdir(rollback)
    if any(not is_database_file(n) for n in rollback_files):
        raise RuntimeError("Gecersiz kurtarma dosyasi")

    for conn in list(TD.values()):
        try:
            conn.close()
        except sqlite3.Error:
            pass
    TD.clear()

    try:
        auth.close()
    except sqlite3.Error:
        pass
    TL.c = None

    if phase == "moving":
        for name in rollback_files:
            os.replace(
                os.path.join(rollback, name),
                os.path.join(DATA, name)
            )

    else:
        old_set = set(old_files)

        for name in os.listdir(DATA):
            if is_database_file(name) and name not in old_set:
                os.remove(os.path.join(DATA, name))

        for name in old_files:
            source = os.path.join(rollback, name)
            target = os.path.join(DATA, name)

            if os.path.isfile(source):
                os.replace(source, target)
            elif not os.path.isfile(target):
                raise RuntimeError("Kurtarilacak veritabani eksik: " + name)

    if not os.path.isfile(os.path.join(DATA, "auth.db")):
        raise RuntimeError("auth.db kurtarilamadi")
    if not os.path.isfile(os.path.join(DATA, "panel.db")):
        raise RuntimeError("panel.db kurtarilamadi")

    reopen_databases()

    os.remove(marker)
    shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(rollback, ignore_errors=True)


def apply_restore(data):
    stage, prepared = prepare_restore(data)

    rollback_name = "restore-old-" + secrets.token_hex(8)
    rollback = os.path.join(DATA, rollback_name)
    stage_name = os.path.basename(stage)
    marker = os.path.join(DATA, "restore-state.json")
    tmp = marker + ".tmp"

    os.makedirs(rollback, exist_ok=False)

    def save_state(phase):
        with open(tmp, "w") as f:
            json.dump({
                "rollback": rollback_name,
                "stage": stage_name,
                "phase": phase
            }, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, marker)

    try:
        save_state("moving")
        close_databases()

        for name in os.listdir(DATA):
            if is_database_file(name):
                os.replace(
                    os.path.join(DATA, name),
                    os.path.join(rollback, name)
                )

        save_state("installing")

        for name, source in prepared.items():
            os.replace(source, os.path.join(DATA, name))

        reopen_databases()
        os.remove(marker)

        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(rollback, ignore_errors=True)

    except Exception:
        if os.path.isfile(marker):
            recover_interrupted_restore()
        else:
            shutil.rmtree(stage, ignore_errors=True)
            shutil.rmtree(rollback, ignore_errors=True)
        raise
def backup_db():
    """Günlük yedek arşivini Volume içindeki backups klasörüne kaydeder; son 14 yedeği tutar."""
    folder = os.path.join(DATA, "backups")
    os.makedirs(folder, exist_ok=True)
    name = "backup-" + time.strftime("%Y-%m-%d") + ".zip"
    path = os.path.join(folder, name)
    data = backup_archive()
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    backups = sorted(
        f for f in os.listdir(folder)
        if f.startswith("backup-") and f.endswith(".zip")
    )
    for old in backups[:-14]:
        try: os.remove(os.path.join(folder, old))
        except OSError: pass


def hourly():
    while True:
        time.sleep(3600)
        try: ensure_all()
        except Exception as e: print("Tekrarlayan kayit hatasi:", e, flush=True)
        try:
            backup_db()
        except Exception as e:
            print("Yedekleme hatasi:", e, flush=True)

if __name__ == "__main__":
    if os.environ.get("PANEL_DATA") and not os.path.ismount(DATA):
        print("UYARI: %s bir Volume degil; her deploy'da veriler silinebilir. Railway'de bu yola Volume baglayin." % DATA, flush=True)

    recover_interrupted_restore()
    init_pw()
    seed_packages()
    auth.execute("UPDATE ses SET exp=MIN(exp, ?)", (int(time.time()) + 24 * 3600,))
    ensure_all()

    try: backup_db()
    except Exception as e: print("Ilk yedekleme hatasi:", e, flush=True)
    threading.Thread(target=hourly, daemon=True).start()
    print("Panel calisiyor: http://localhost:%d" % PORT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
