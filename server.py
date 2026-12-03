#!/usr/bin/env python3
"""Muhasebe Paneli sunucusu: yalnizca Python 3 gerektirir (ek paket yok). Calistir: python3 server.py"""
import os, json, time, re, math, sqlite3, hashlib, hmac, secrets, calendar, threading, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from http.cookies import SimpleCookie

def money(value):
    """Finansal tutarı iki ondalık basamağa güvenli yuvarlar."""
    try:
        amount = Decimal(str(value))

        if not amount.is_finite() or amount <= 0:
            raise ValueError("Geçersiz tutar")

        return float(
            amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )
        )

    except (InvalidOperation, TypeError):
        raise ValueError("Geçersiz finansal değer")

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PANEL_DATA", os.path.join(BASE, "data"))
PORT = int(os.environ.get("PORT", "8080"))
# Yalnızca gerçekten güvenilir bir proxy kullanılıyorsa 1 yap.
TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1" # Railway proxy arkasinda 1; dogrudan internete aciksa 0
os.makedirs(DATA, exist_ok=True)
mimetypes.add_type("application/manifest+json", ".webmanifest")
db = sqlite3.connect(os.path.join(DATA, "panel.db"), check_same_thread=False, isolation_level=None)
L = threading.RLock()
fails = {}
db.executescript("""PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS rec(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rule(id TEXT PRIMARY KEY, js TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gen(rid TEXT, ym TEXT, PRIMARY KEY(rid, ym));
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS sess(tok TEXT PRIMARY KEY, exp INTEGER);""")

def kv(k):
    r = db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else None
def setkv(k, v): db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, v))
def rev(): return int(kv("rev") or 0)
def bump():
    n = rev() + 1; setkv("rev", str(n)); return n
def hp(p, salt): return hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 200000).hex()

def init_pw():
    pw = os.environ.get("PANEL_PASSWORD")
    if not pw and not kv("pw"):
        pw = secrets.token_urlsafe(8); print("Ilk giris sifresi:", pw, flush=True)
    if pw:
        salt = secrets.token_bytes(16); setkv("pw", salt.hex() + ":" + hp(pw, salt))

DR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
def clean(r):
    a = money(r["a"]); k = float(r.get("k", 0)); s = lambda v, n=200: str(v or "")[:n]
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

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def out(self, code, obj=None, raw=None, ct="application/json; charset=utf-8", cookie=None):
        b = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (
            ("Content-Type", ct),
            ("Content-Length", str(len(b))),
            ("X-Content-Type-Options", "nosniff"),
            ("Cache-Control", "no-store" if raw is None else "no-cache")
        ):
            self.send_header(k, v)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 8_000_000:
            raise ValueError
        return json.loads(self.rfile.read(n) or b"{}")

    def token(self):
        cookie = SimpleCookie()
        cookie.load(self.headers.get("Cookie", ""))
        item = cookie.get("muh_tk")
        return item.value if item else ""

    def cip(self):
        if TRUST_PROXY:
            xff = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
            if xff:
                return xff
        return self.client_address[0]

    def authed(self):
        with L:
            return bool(db.execute(
                "SELECT 1 FROM sess WHERE tok=? AND exp>?",
                (self.token(), time.time())
            ).fetchone())

    def handle_any(self, m):
        p = urlparse(self.path).path
        try:
            if p.startswith("/api/"):
                return self.api(m, p)
            if m == "GET":
                return self.static(p)
            self.out(405, {"error": "method"})
        except (ValueError, KeyError, TypeError):
            self.out(400, {"error": "bad request"})
        except Exception:
            self.out(500, {"error": "server"})

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def do_DELETE(self):
        self.handle_any("DELETE")

    def api(self, m, p):
        if p == "/api/login" and m == "POST":
            ip = self.cip()
            now = time.time()

            with L:
                F = [t for t in fails.get(ip, []) if now - t < 600]

            if len(F) >= 8:
                return self.out(429, {"error": "limit"})

            pw = str(self.body().get("password", ""))

            with L:
                salt, h = kv("pw").split(":")

            if hmac.compare_digest(hp(pw, bytes.fromhex(salt)), h):
                tok = secrets.token_urlsafe(32)

                with L:
                    db.execute(
                        "INSERT INTO sess VALUES(?,?)",
                        (tok, int(now) + 30 * 86400)
                    )
                    db.execute("DELETE FROM sess WHERE exp<?", (now,))
                    fails.pop(ip, None)

                return self.out(
                    200,
                    {"ok": True},
                    cookie="muh_tk=%s; Max-Age=2592000; Path=/; HttpOnly; Secure; SameSite=Lax" % tok
                )

            with L:
                fails[ip] = F + [now]
                for k in [
                    k for k, v in fails.items()
                    if not v or now - v[-1] >= 600
                ]:
                    fails.pop(k, None)

            time.sleep(1)
            return self.out(401, {"error": "pw"})

        if not self.authed():
            return self.out(401, {"error": "auth"})

        if p == "/api/logout" and m == "POST":
            with L:
                db.execute(
                    "DELETE FROM sess WHERE tok=?",
                    (self.token(),)
                )

            return self.out(
                200,
                {},
                cookie="muh_tk=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax"
            )

        if p == "/api/rev" and m == "GET":
            with L:
                return self.out(200, {"rev": rev()})

        if p == "/api/state" and m == "GET":
            ensure()
            with L:
                R = [
                    json.loads(r[0])
                    for r in db.execute("SELECT js FROM rec")
                ]
                U = [
                    dict(json.loads(r[1]), id=r[0])
                    for r in db.execute("SELECT id, js FROM rule")
                ]
                return self.out(
                    200,
                    {"rev": rev(), "records": R, "rules": U}
                )

        if p == "/api/sync" and m == "POST":
            b = self.body()
            up = [clean(r) for r in b.get("upsert", [])]
            de = [str(i)[:40] for i in b.get("delete", [])]
            base_rev = b.get("base_rev")

            with L:
                current_rev = rev()

                if base_rev is not None and int(base_rev) != current_rev:
                    return self.out(409, {
                        "error": "conflict",
                        "rev": current_rev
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

                    db.execute("COMMIT")
                except Exception:
                    db.execute("ROLLBACK")
                    raise

                return self.out(200, {"rev": bump()})

        if p == "/api/rules" and m == "POST":
            b = self.body()
            a = float(b["a"])
            day = int(b["day"])
            k = float(b.get("k", 0))
            fr = str(b["from"])

            if not (
                a > 0
                and math.isfinite(a)
                and 1 <= day <= 31
                and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", fr)
                and b["t"] in ("g", "e")
            ):
                raise ValueError

            r = {
                "t": b["t"],
                "n": str(b.get("n", ""))[:200],
                "p": "",
                "c": str(b["c"])[:60],
                "a": round(a, 2),
                "k": k if math.isfinite(k) and 0 <= k <= 100 else 0,
                "day": day,
                "from": fr
            }

            with L:
                db.execute(
                    "INSERT INTO rule VALUES(?,?)",
                    (secrets.token_hex(4), json.dumps(r, ensure_ascii=False))
                )

            ensure()

            with L:
                return self.out(200, {"rev": bump()})

        if p.startswith("/api/rules/") and m == "DELETE":
            with L:
                db.execute("DELETE FROM rule WHERE id=?", (p[11:],))
                return self.out(200, {"rev": bump()})

        return self.out(404, {"error": "yok"})

    def static(self, p):
        root = os.path.realpath(os.path.join(BASE, "static"))
        f = os.path.realpath(
            os.path.join(root, "index.html" if p == "/" else p.lstrip("/"))
        )

        if not f.startswith(root + os.sep) or not os.path.isfile(f):
            return self.out(404, {"error": "yok"})

        ct = mimetypes.guess_type(f)[0] or "application/octet-stream"

        if ct.startswith("text/") or ct.endswith("json"):
            ct += "; charset=utf-8"

        self.out(200, raw=open(f, "rb").read(), ct=ct)

    folder = os.path.join(DATA, "backups")
    os.makedirs(folder, exist_ok=True)

    name = "backup-" + time.strftime("%Y-%m-%d") + ".sqlite3"
    path = os.path.join(folder, name)

    with L:
        target = sqlite3.connect(path)
        try:
            db.backup(target)
        finally:
            target.close()

    backups = sorted(
        f for f in os.listdir(folder)
        if f.startswith("backup-") and f.endswith(".sqlite3")
    )

    for old in backups[:-14]:
        os.remove(os.path.join(folder, old))


    def hourly():
        while True:
            time.sleep(3600)
            try:
                ensure()
                backup_db()
            except Exception as e:
                print("Yedekleme hatasi:", e, flush=True)

if __name__ == "__main__":
    if os.environ.get("PANEL_DATA") and not os.path.ismount(DATA):
        print("UYARI: %s bir Volume degil; her deploy'da veriler silinebilir. Railway'de bu yola Volume baglayin." % DATA, flush=True)
    init_pw(); ensure()
    threading.Thread(target=hourly, daemon=True).start()
    print("Panel calisiyor: http://localhost:%d" % PORT, flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
