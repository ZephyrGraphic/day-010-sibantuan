#!/usr/bin/env python3
"""SIBANTUAN — Tiket & Helpdesk. Python 3.12 stdlib + SQLite."""
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SIBANTUAN_DB", BASE / "sibantuan.db"))
SESSIONS = {}
STAFF = {"admin", "supervisor", "agen"}
LEAD = {"admin", "supervisor"}
PRIORITIES = ("RENDAH", "SEDANG", "TINGGI", "KRITIS")
SLA_HOURS = {"KRITIS": 4, "TINGGI": 8, "SEDANG": 24, "RENDAH": 72}
CHANNELS = ("WEB", "EMAIL", "TELEPON", "CHAT", "WALKIN")
OPEN_STATUSES = ("BARU", "DITUGASKAN", "DIPROSES", "MENUNGGU")
# Alur tiket: SELESAI boleh dibuka lagi ke DIPROSES; DITUTUP/DIBATALKAN final.
FLOW = {"BARU": ("DITUGASKAN", "DIBATALKAN"),
        "DITUGASKAN": ("DIPROSES", "MENUNGGU", "DIBATALKAN"),
        "DIPROSES": ("MENUNGGU", "SELESAI"),
        "MENUNGGU": ("DIPROSES", "SELESAI"),
        "SELESAI": ("DITUTUP", "DIPROSES"),
        "DITUTUP": (), "DIBATALKAN": ()}
FMT = "%Y-%m-%d %H:%M:%S"

def hash_password(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${dk.hex()}"

def verify_password(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except Exception:
        return False

def connect(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db(db_path=None):
    conn = connect(db_path)
    conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    conn.commit(); return conn

def audit(conn, user_id, action, entity, entity_id=None, detail=""):
    conn.execute("INSERT INTO audit_log(user_id,action,entity,entity_id,detail) VALUES(?,?,?,?,?)",
                 (user_id, action, entity, entity_id, detail))

def _now(value=None):
    if value is None: return datetime.now().replace(microsecond=0)
    if isinstance(value, datetime): return value.replace(microsecond=0)
    return datetime.strptime(str(value), FMT)

def _user(conn, user_id):
    r = conn.execute("SELECT id,username,full_name,role,department FROM users"
                     " WHERE id=? AND is_active=1", (int(user_id),)).fetchone()
    if not r: raise ValueError("Pengguna tidak ditemukan")
    return r

def _ticket(conn, ticket_id):
    r = conn.execute("SELECT id,code,requester_id,category_id,assignee_id,title,priority,"
                     "status,sla_hours,created_at,sla_due_at,first_response_at,resolved_at,"
                     "reopen_count,satisfaction FROM tickets WHERE id=?",
                     (int(ticket_id),)).fetchone()
    if not r: raise ValueError("Tiket tidak ditemukan")
    return r

def create_category(conn, data, user_id=None):
    code = str(data.get("code", "")).strip().upper()
    name = str(data.get("name", "")).strip()
    if not code or not name: raise ValueError("Kode dan nama kategori wajib diisi")
    if conn.execute("SELECT id FROM categories WHERE code=?", (code,)).fetchone():
        raise ValueError("Kode kategori sudah dipakai")
    cur = conn.execute("INSERT INTO categories(code,name,description) VALUES(?,?,?)",
                       (code, name, str(data.get("description", ""))))
    audit(conn, user_id, "CREATE", "categories", cur.lastrowid, code); conn.commit()
    return cur.lastrowid

def create_ticket(conn, data, actor=None, now=None):
    """actor: dict user pembuat. Pemohon hanya bisa membuat tiket untuk dirinya."""
    title = str(data.get("title", "")).strip()
    if not title: raise ValueError("Judul tiket wajib diisi")
    requester_id = int(data.get("requester_id") or (actor["id"] if actor else 0))
    if actor and actor["role"] == "pemohon" and requester_id != actor["id"]:
        raise ValueError("Pemohon hanya bisa membuat tiket untuk dirinya sendiri")
    _user(conn, requester_id)
    cat = conn.execute("SELECT id,code FROM categories WHERE id=? AND is_active=1",
                       (int(data["category_id"]),)).fetchone()
    if not cat: raise ValueError("Kategori tidak ditemukan / tidak aktif")
    priority = str(data.get("priority") or "SEDANG").upper()
    if priority not in PRIORITIES: raise ValueError("Prioritas tidak valid")
    channel = str(data.get("channel") or "WEB").upper()
    if channel not in CHANNELS: raise ValueError("Kanal tidak valid")
    created = _now(now)
    sla = SLA_HOURS[priority]
    due = created + timedelta(hours=sla)
    code = str(data.get("code", "")).strip().upper() or \
        "TKT-" + created.strftime("%y%m%d") + "-" + secrets.token_hex(2).upper()
    if conn.execute("SELECT id FROM tickets WHERE code=?", (code,)).fetchone():
        raise ValueError("Kode tiket sudah dipakai")
    cur = conn.execute(
        "INSERT INTO tickets(code,requester_id,category_id,title,description,channel,"
        "priority,sla_hours,created_at,sla_due_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (code, requester_id, cat["id"], title, str(data.get("description", "")), channel,
         priority, sla, created.strftime(FMT), due.strftime(FMT)))
    audit(conn, actor["id"] if actor else requester_id, "CREATE", "tickets",
          cur.lastrowid, f"{code} {title}")
    conn.commit(); return cur.lastrowid

def assign_ticket(conn, ticket_id, assignee_id, actor=None, now=None):
    t = _ticket(conn, ticket_id)
    if t["status"] in ("SELESAI", "DITUTUP", "DIBATALKAN"):
        raise ValueError(f"Tiket {t['status']} tidak bisa ditugaskan")
    a = _user(conn, assignee_id)
    if a["role"] not in STAFF:
        raise ValueError("Penanggung jawab harus staf helpdesk (admin/supervisor/agen)")
    if actor and actor["role"] == "agen" and a["id"] != actor["id"]:
        raise ValueError("Agen hanya bisa mengambil tiket untuk dirinya sendiri")
    new_status = "DITUGASKAN" if t["status"] == "BARU" else t["status"]
    conn.execute("UPDATE tickets SET assignee_id=?,status=? WHERE id=?",
                 (a["id"], new_status, t["id"]))
    audit(conn, actor["id"] if actor else None, "ASSIGN", "tickets", t["id"], a["full_name"])
    conn.commit(); return {"status": new_status, "assignee_id": a["id"]}

def _check_actor_ticket(t, actor):
    if not actor: return
    if actor["role"] == "pemohon" and t["requester_id"] != actor["id"]:
        raise ValueError("Pemohon hanya bisa mengakses tiketnya sendiri")
    if actor["role"] == "agen" and t["assignee_id"] not in (None, actor["id"]):
        raise ValueError("Agen hanya bisa menangani tiket yang ditugaskan kepadanya")

def set_ticket_status(conn, ticket_id, status, actor=None, note="", now=None):
    t = _ticket(conn, ticket_id)
    status = str(status).upper()
    if status not in FLOW: raise ValueError("Status tiket tidak valid")
    if status not in FLOW[t["status"]]:
        raise ValueError(f"Tiket {t['status']} tidak bisa langsung ke {status}")
    _check_actor_ticket(t, actor)
    if actor and actor["role"] == "pemohon" and not (
            status in ("DITUTUP", "DIBATALKAN")
            or (status == "DIPROSES" and t["status"] == "SELESAI")):
        raise ValueError("Pemohon hanya bisa menutup, membatalkan, atau membuka lagi tiketnya")
    if status in ("DIPROSES", "SELESAI") and not t["assignee_id"] and t["status"] != "SELESAI":
        raise ValueError("Tiket harus ditugaskan ke agen dulu")
    ts = _now(now).strftime(FMT)
    if status == "SELESAI":
        note = str(note or "").strip()
        if not note: raise ValueError("Catatan penyelesaian (resolution note) wajib diisi")
        conn.execute("UPDATE tickets SET status='SELESAI',resolved_at=?,resolution_note=?"
                     " WHERE id=?", (ts, note, t["id"]))
    elif status == "DITUTUP":
        conn.execute("UPDATE tickets SET status='DITUTUP',closed_at=? WHERE id=?", (ts, t["id"]))
    elif status == "DIPROSES" and t["status"] == "SELESAI":  # reopen
        conn.execute("UPDATE tickets SET status='DIPROSES',resolved_at=NULL,"
                     "reopen_count=reopen_count+1 WHERE id=?", (t["id"],))
    else:
        conn.execute("UPDATE tickets SET status=? WHERE id=?", (status, t["id"]))
    audit(conn, actor["id"] if actor else None, "STATUS_" + status, "tickets", t["id"], t["code"])
    conn.commit(); return {"status": status}

def add_comment(conn, ticket_id, body, actor, internal=False, now=None):
    t = _ticket(conn, ticket_id)
    body = str(body or "").strip()
    if not body: raise ValueError("Komentar tidak boleh kosong")
    if t["status"] in ("DITUTUP", "DIBATALKAN"):
        raise ValueError(f"Tiket {t['status']} tidak menerima komentar")
    _check_actor_ticket(t, actor)
    if internal and actor["role"] not in STAFF:
        raise ValueError("Catatan internal hanya untuk staf helpdesk")
    ts = _now(now).strftime(FMT)
    cur = conn.execute("INSERT INTO ticket_comments(ticket_id,user_id,body,is_internal,created_at)"
                       " VALUES(?,?,?,?,?)",
                       (t["id"], actor["id"], body, 1 if internal else 0, ts))
    # Respons pertama = komentar publik pertama dari staf
    if actor["role"] in STAFF and not internal and not t["first_response_at"]:
        conn.execute("UPDATE tickets SET first_response_at=? WHERE id=?", (ts, t["id"]))
    audit(conn, actor["id"], "COMMENT_INTERNAL" if internal else "COMMENT",
          "tickets", t["id"], body[:80])
    conn.commit(); return cur.lastrowid

def escalate_ticket(conn, ticket_id, actor=None):
    t = _ticket(conn, ticket_id)
    if t["status"] not in OPEN_STATUSES:
        raise ValueError("Hanya tiket terbuka yang bisa dieskalasi")
    _check_actor_ticket(t, actor)
    i = PRIORITIES.index(t["priority"])
    if i == len(PRIORITIES) - 1: raise ValueError("Prioritas sudah KRITIS, tidak bisa naik lagi")
    new = PRIORITIES[i + 1]
    # SLA asal dipertahankan (jujur: eskalasi tidak menggeser tenggat yang dijanjikan)
    conn.execute("UPDATE tickets SET priority=? WHERE id=?", (new, t["id"]))
    audit(conn, actor["id"] if actor else None, "ESCALATE", "tickets", t["id"],
          f"{t['priority']}->{new}")
    conn.commit(); return {"priority": new}

def rate_ticket(conn, ticket_id, score, actor):
    t = _ticket(conn, ticket_id)
    if actor["role"] != "pemohon" or t["requester_id"] != actor["id"]:
        raise ValueError("Hanya pemohon pemilik tiket yang bisa memberi nilai kepuasan")
    if t["status"] not in ("SELESAI", "DITUTUP"):
        raise ValueError("Nilai kepuasan hanya untuk tiket yang sudah selesai/ditutup")
    if t["satisfaction"] is not None:
        raise ValueError("Tiket ini sudah dinilai")
    score = int(score)
    if not 1 <= score <= 5: raise ValueError("Nilai kepuasan harus 1-5")
    conn.execute("UPDATE tickets SET satisfaction=? WHERE id=?", (score, t["id"]))
    audit(conn, actor["id"], "RATE", "tickets", t["id"], str(score)); conn.commit()
    return {"satisfaction": score}

def create_article(conn, data, actor):
    if actor["role"] not in STAFF:
        raise ValueError("Hanya staf helpdesk yang menulis artikel knowledge base")
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    if not title or not body: raise ValueError("Judul dan isi artikel wajib diisi")
    cat = conn.execute("SELECT id FROM categories WHERE id=? AND is_active=1",
                       (int(data["category_id"]),)).fetchone()
    if not cat: raise ValueError("Kategori tidak ditemukan / tidak aktif")
    cur = conn.execute("INSERT INTO kb_articles(category_id,author_id,title,body,is_published)"
                       " VALUES(?,?,?,?,?)",
                       (cat["id"], actor["id"], title, body,
                        0 if data.get("is_published") is False else 1))
    audit(conn, actor["id"], "CREATE", "kb_articles", cur.lastrowid, title); conn.commit()
    return cur.lastrowid

def dashboard(conn, now=None):
    ts = _now(now); tss = ts.strftime(FMT)
    week_ago = (ts - timedelta(days=7)).strftime(FMT)
    today = ts.strftime("%Y-%m-%d")
    one = lambda sql, p=(): conn.execute(sql, p).fetchone()["n"]
    resolved = one("SELECT COUNT(*) n FROM tickets WHERE resolved_at IS NOT NULL")
    on_time = one("SELECT COUNT(*) n FROM tickets WHERE resolved_at IS NOT NULL"
                  " AND resolved_at<=sla_due_at")
    avg_res = one("SELECT AVG((julianday(resolved_at)-julianday(created_at))*24) n"
                  " FROM tickets WHERE resolved_at IS NOT NULL")
    avg_resp = one("SELECT AVG((julianday(first_response_at)-julianday(created_at))*24) n"
                   " FROM tickets WHERE first_response_at IS NOT NULL")
    return {
        "waktu": tss,
        "tiket_terbuka": one("SELECT COUNT(*) n FROM tickets WHERE status IN"
                             " ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')"),
        "tiket_baru_hari_ini": one("SELECT COUNT(*) n FROM tickets WHERE date(created_at)=?",
                                   (today,)),
        "belum_ditugaskan": one("SELECT COUNT(*) n FROM tickets WHERE status='BARU'"
                                " AND assignee_id IS NULL"),
        "kritis_terbuka": one("SELECT COUNT(*) n FROM tickets WHERE priority='KRITIS'"
                              " AND status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')"),
        "sla_terlampaui_terbuka": one(
            "SELECT COUNT(*) n FROM tickets WHERE sla_due_at<?"
            " AND status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')", (tss,)),
        "selesai_7_hari": one("SELECT COUNT(*) n FROM tickets WHERE resolved_at>=?", (week_ago,)),
        "rata_rata_resolusi_jam": round(avg_res, 1) if avg_res is not None else None,
        "rata_rata_respons_pertama_jam": round(avg_resp, 1) if avg_resp is not None else None,
        "kepatuhan_sla_persen": round(100 * on_time / resolved, 1) if resolved else None,
        "csat_rata_rata": (lambda v: round(v, 2) if v is not None else None)(
            one("SELECT AVG(satisfaction) n FROM tickets WHERE satisfaction IS NOT NULL")),
        "csat_jumlah": one("SELECT COUNT(*) n FROM tickets WHERE satisfaction IS NOT NULL"),
        "dibuka_lagi": one("SELECT COALESCE(SUM(reopen_count),0) n FROM tickets"),
        "artikel_kb": one("SELECT COUNT(*) n FROM kb_articles WHERE is_published=1"),
        "status_tiket": [dict(r) for r in conn.execute(
            "SELECT status,COUNT(*) n FROM tickets GROUP BY status ORDER BY status LIMIT 10")],
        "per_kategori": [dict(r) for r in conn.execute(
            "SELECT c.name,COUNT(t.id) total,"
            " COALESCE(SUM(t.status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')),0) terbuka"
            " FROM categories c LEFT JOIN tickets t ON t.category_id=c.id"
            " GROUP BY c.id ORDER BY total DESC LIMIT 10")],
        "beban_agen": [dict(r) for r in conn.execute(
            "SELECT u.full_name,COUNT(t.id) tiket_terbuka FROM users u"
            " JOIN tickets t ON t.assignee_id=u.id"
            " AND t.status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')"
            " GROUP BY u.id ORDER BY tiket_terbuka DESC LIMIT 10")],
        "sla_mendesak": [dict(r) for r in conn.execute(
            "SELECT t.code,t.title,t.priority,t.status,t.sla_due_at,"
            " u.full_name AS assignee_name FROM tickets t"
            " LEFT JOIN users u ON u.id=t.assignee_id"
            " WHERE t.status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')"
            " ORDER BY t.sla_due_at LIMIT 10")],
    }

HTML = r"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SIBANTUAN — Tiket &amp; Helpdesk</title>
<style>
:root{--bg:#f4f6f8;--card:#fff;--ink:#17202a;--mut:#5d6d7e;--acc:#0f766e;--line:#dbe2ea;--bad:#b42318;--ok:#067647}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{background:#134e4a;color:#fff;padding:14px 20px;display:flex;justify-content:space-between;align-items:center}
main{max-width:1180px;margin:20px auto;padding:0 16px 40px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.kpi b{font-size:26px;display:block}.kpi span{color:var(--mut);font-size:13px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}th{color:var(--mut)}
input,select,textarea{padding:9px;border:1px solid var(--line);border-radius:7px;margin:4px 4px 4px 0;font:inherit}
button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:8px 13px;cursor:pointer;font:inherit}
button.ghost{background:#e6f2f0;color:var(--ink)}.err{color:var(--bad)}.mut{color:var(--mut)}.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.badge{display:inline-block;padding:2px 8px;border-radius:99px;background:#e6f2f0;font-size:12px}
.badge.kritis{background:#fde8e5;color:var(--bad)}.badge.breach{background:#fde8e5;color:var(--bad);font-weight:700}
:focus-visible{outline:3px solid #5eead4;outline-offset:2px}@media(max-width:640px){table{font-size:12px}}
</style></head><body>
<header><strong>SIBANTUAN — Helpdesk TI PT Nusantara Sejahtera, Sukabumi</strong><span id="who"></span></header>
<main>
<section class="card" id="loginBox"><h2>Masuk</h2>
<p class="mut">Demo: admin/admin123 · supervisor/supervisor123 · agen/agen123 · pemohon/pemohon123</p>
<div class="row"><input id="u" placeholder="Username" autocomplete="username"><input id="p" type="password" placeholder="Password" autocomplete="current-password">
<button onclick="login()">Masuk</button></div><p class="err" id="loginErr" role="alert"></p></section>
<div id="app" hidden>
<section class="grid" id="kpis" aria-live="polite"></section>
<section class="card" id="ticketsCard"><h2>Antrean Tiket</h2>
<div class="row"><label>Filter status <select id="fStatus" onchange="loadTickets()">
<option value="">Semua</option><option>BARU</option><option>DITUGASKAN</option><option>DIPROSES</option>
<option>MENUNGGU</option><option>SELESAI</option><option>DITUTUP</option><option>DIBATALKAN</option></select></label>
<button class="ghost" onclick="loadAll()">Muat ulang</button>
<a href="/api/export/tickets.csv"><button class="ghost" type="button">Ekspor CSV tiket</button></a></div>
<table><thead><tr><th>Kode</th><th>Tiket / Pemohon</th><th>Kategori</th><th>Agen</th><th>Prioritas</th><th>Tenggat SLA</th><th>Status</th><th>Aksi</th></tr></thead>
<tbody id="tickets"></tbody></table><p class="mut" id="ticketsEmpty"></p>
<h3>Tiket baru</h3>
<div class="row"><input id="tkTitle" placeholder="Judul masalah" style="min-width:280px">
<select id="tkCategory" aria-label="Kategori"></select>
<select id="tkPriority"><option>RENDAH</option><option selected>SEDANG</option><option>TINGGI</option><option>KRITIS</option></select>
<select id="tkChannel"><option>WEB</option><option>EMAIL</option><option>TELEPON</option><option>CHAT</option><option>WALKIN</option></select>
<input id="tkDesc" placeholder="Deskripsi singkat" style="min-width:240px">
<button onclick="submitTicket()">Buat tiket</button></div>
<p class="mut" id="urgent"></p></section>
<section class="card"><h2>Knowledge Base</h2>
<table><thead><tr><th>Artikel</th><th>Kategori</th><th>Penulis</th><th>Dilihat</th></tr></thead>
<tbody id="articles"></tbody></table><p class="mut" id="articlesEmpty"></p></section>
<p class="err" id="err" role="alert"></p>
</div></main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let me=null;
async function api(path,opt={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...opt});
 const d=await r.json().catch(()=>({})); if(!r.ok) throw new Error(d.error||('HTTP '+r.status)); return d;}
async function login(){try{me=await api('/api/login',{method:'POST',body:JSON.stringify({username:$('u').value,password:$('p').value})});
 $('who').textContent=me.full_name+' ('+me.role+')';$('loginBox').hidden=true;$('app').hidden=false;loadAll();}
 catch(e){$('loginErr').textContent=e.message}}
async function loadAll(){try{$('err').textContent='';const d=await api('/api/dashboard');
 const k=[['Tiket terbuka',d.tiket_terbuka],['Baru hari ini',d.tiket_baru_hari_ini],
 ['Belum ditugaskan',d.belum_ditugaskan],['Kritis terbuka',d.kritis_terbuka],
 ['SLA terlampaui (terbuka)',d.sla_terlampaui_terbuka],['Selesai 7 hari',d.selesai_7_hari],
 ['Rata-rata resolusi',d.rata_rata_resolusi_jam===null?'-':d.rata_rata_resolusi_jam+' jam'],
 ['Kepatuhan SLA',d.kepatuhan_sla_persen===null?'-':d.kepatuhan_sla_persen+'%'],
 ['CSAT',d.csat_rata_rata===null?'-':d.csat_rata_rata+' / 5 ('+d.csat_jumlah+')'],
 ['Artikel KB',d.artikel_kb]];
 $('kpis').innerHTML=k.map(x=>`<div class="card kpi"><b>${esc(x[1])}</b><span>${esc(x[0])}</span></div>`).join('');
 const [cats,arts]=await Promise.all([api('/api/categories?limit=100'),api('/api/articles?limit=100')]);
 $('tkCategory').innerHTML=cats.items.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('');
 $('articles').innerHTML=arts.items.map(a=>`<tr><td><b>${esc(a.title)}</b></td><td>${esc(a.category_name)}</td>
 <td>${esc(a.author_name)}</td><td>${a.view_count}</td></tr>`).join('');
 $('articlesEmpty').textContent=arts.items.length?'':'Belum ada artikel.';
 $('urgent').textContent=d.sla_mendesak.length?'SLA terdekat: '+d.sla_mendesak.slice(0,3)
  .map(t=>t.code+' ('+t.sla_due_at+')').join(' · '):'';
 await loadTickets();
 }catch(e){$('err').textContent=e.message}}
async function loadTickets(){const s=$('fStatus').value;
 const t=await api('/api/tickets?limit=100'+(s?'&status='+s:''));
 $('tickets').innerHTML=t.items.map(x=>`<tr><td>${esc(x.code)}</td>
 <td><b>${esc(x.title)}</b><br><span class="mut">${esc(x.requester_name)} · ${esc(x.channel)}</span></td>
 <td>${esc(x.category_name)}</td><td>${esc(x.assignee_name)||'-'}</td>
 <td><span class="badge ${x.priority==='KRITIS'?'kritis':''}">${esc(x.priority)}</span></td>
 <td>${esc(x.sla_due_at)}${x.sla_breach?' <span class="badge breach">LEWAT SLA</span>':''}</td>
 <td><span class="badge">${esc(x.status)}</span>${x.satisfaction?' ★'+x.satisfaction:''}</td>
 <td>${actions(x)}</td></tr>`).join('');
 $('ticketsEmpty').textContent=t.items.length?'':'Tidak ada tiket pada filter ini.';}
function actions(t){let a='';
 if(t.status==='BARU'&&me.role!=='pemohon')a+=`<button onclick="take(${t.id})">Ambil</button> `;
 if(t.status==='DITUGASKAN')a+=`<button onclick="move(${t.id},'DIPROSES')">Proses</button> `;
 if(t.status==='DIPROSES')a+=`<button onclick="move(${t.id},'MENUNGGU')">Menunggu</button> <button onclick="resolveT(${t.id})">Selesaikan</button> `;
 if(t.status==='MENUNGGU')a+=`<button onclick="move(${t.id},'DIPROSES')">Lanjut</button> <button onclick="resolveT(${t.id})">Selesaikan</button> `;
 if(t.status==='SELESAI')a+=`<button onclick="move(${t.id},'DITUTUP')">Tutup</button> <button class="ghost" onclick="move(${t.id},'DIPROSES')">Buka lagi</button> `;
 if(['BARU','DITUGASKAN','DIPROSES','MENUNGGU'].includes(t.status)&&t.priority!=='KRITIS')
  a+=`<button class="ghost" onclick="escalate(${t.id})">Eskalasi</button>`;
 return a||'-'}
async function act(fn){try{await fn();await loadAll()}catch(e){$('err').textContent=e.message}}
const submitTicket=()=>act(()=>api('/api/tickets',{method:'POST',body:JSON.stringify(
 {title:$('tkTitle').value,category_id:+$('tkCategory').value,priority:$('tkPriority').value,
  channel:$('tkChannel').value,description:$('tkDesc').value,requester_id:me.id})}));
const take=id=>act(()=>api(`/api/tickets/${id}/assign`,{method:'POST',body:JSON.stringify({assignee_id:me.id})}));
const move=(id,s)=>act(()=>api(`/api/tickets/${id}/status`,{method:'POST',body:JSON.stringify({status:s})}));
const resolveT=id=>act(()=>api(`/api/tickets/${id}/status`,{method:'POST',
 body:JSON.stringify({status:'SELESAI',note:'Diselesaikan dari antrean tiket'})}));
const escalate=id=>act(()=>api(`/api/tickets/${id}/escalate`,{method:'POST',body:'{}'}));
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def current_user(self):
        m = re.search(r"session=([A-Za-z0-9_-]+)", self.headers.get("Cookie", ""))
        return SESSIONS.get(m.group(1)) if m else None
    def require(self, roles=None):
        u = self.current_user()
        if not u: self.send_json({"error": "Belum login"}, 401); return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "Peran Anda tidak berhak melakukan aksi ini"}, 403); return None
        return u
    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path; qs = parse_qs(parsed.query)
        if path == "/":
            body = HTML.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path == "/health": return self.send_json({"status": "ok", "app": "SIBANTUAN"})
        u = self.require()
        if not u: return
        conn = connect()
        try:
            limit = min(max(int(qs.get("limit", ["50"])[0]), 1), 200)
            offset = max(int(qs.get("offset", ["0"])[0]), 0)
            if path == "/api/me": return self.send_json(u)
            if path == "/api/dashboard": return self.send_json(dashboard(conn))
            if path == "/api/users":
                if u["role"] not in STAFF:
                    return self.send_json({"error": "Khusus staf helpdesk"}, 403)
                rows = conn.execute("SELECT id,username,full_name,role,department FROM users"
                                    " WHERE is_active=1 ORDER BY full_name LIMIT ? OFFSET ?",
                                    (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/categories":
                rows = conn.execute("SELECT id,code,name,description FROM categories"
                                    " WHERE is_active=1 ORDER BY name LIMIT ? OFFSET ?",
                                    (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/tickets":
                status = qs.get("status", [""])[0]
                mine = u["id"] if u["role"] == "pemohon" else 0
                rows = conn.execute(
                    "SELECT t.id,t.code,t.title,t.description,t.channel,t.priority,t.status,"
                    "t.created_at,t.sla_due_at,t.first_response_at,t.resolved_at,"
                    "t.reopen_count,t.satisfaction,c.name AS category_name,"
                    "r.full_name AS requester_name,a.full_name AS assignee_name,"
                    "(t.sla_due_at<datetime('now','localtime')"
                    " AND t.status IN ('BARU','DITUGASKAN','DIPROSES','MENUNGGU')) AS sla_breach"
                    " FROM tickets t JOIN categories c ON c.id=t.category_id"
                    " JOIN users r ON r.id=t.requester_id"
                    " LEFT JOIN users a ON a.id=t.assignee_id"
                    " WHERE (?='' OR t.status=?) AND (?=0 OR t.requester_id=?)"
                    " ORDER BY CASE t.priority WHEN 'KRITIS' THEN 0 WHEN 'TINGGI' THEN 1"
                    " WHEN 'SEDANG' THEN 2 ELSE 3 END, t.sla_due_at LIMIT ? OFFSET ?",
                    (status, status, mine, mine, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            m = re.fullmatch(r"/api/tickets/(\d+)/comments", path)
            if m:
                t = _ticket(conn, int(m.group(1)))
                if u["role"] == "pemohon" and t["requester_id"] != u["id"]:
                    return self.send_json({"error": "Bukan tiket Anda"}, 403)
                rows = conn.execute(
                    "SELECT c.id,c.body,c.is_internal,c.created_at,usr.full_name"
                    " FROM ticket_comments c JOIN users usr ON usr.id=c.user_id"
                    " WHERE c.ticket_id=? AND (?=1 OR c.is_internal=0)"
                    " ORDER BY c.created_at,c.id LIMIT ? OFFSET ?",
                    (t["id"], 1 if u["role"] in STAFF else 0, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/articles":
                q = qs.get("q", [""])[0]
                rows = conn.execute(
                    "SELECT a.id,a.title,a.body,a.view_count,a.created_at,"
                    "c.name AS category_name,usr.full_name AS author_name"
                    " FROM kb_articles a JOIN categories c ON c.id=a.category_id"
                    " JOIN users usr ON usr.id=a.author_id"
                    " WHERE a.is_published=1 AND (?='' OR a.title LIKE '%'||?||'%'"
                    " OR a.body LIKE '%'||?||'%')"
                    " ORDER BY a.view_count DESC,a.id LIMIT ? OFFSET ?",
                    (q, q, q, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/audit":
                if u["role"] != "admin": return self.send_json({"error": "Khusus admin"}, 403)
                rows = conn.execute("SELECT a.id,a.action,a.entity,a.entity_id,a.detail,"
                    "a.created_at,usr.username FROM audit_log a"
                    " LEFT JOIN users usr ON usr.id=a.user_id"
                    " ORDER BY a.id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/export/tickets.csv":
                out = io.StringIO(); w = csv.writer(out)
                w.writerow(["kode", "judul", "pemohon", "kategori", "agen", "kanal", "prioritas",
                            "status", "dibuat", "tenggat_sla", "respons_pertama", "selesai",
                            "dibuka_lagi", "kepuasan"])
                mine = u["id"] if u["role"] == "pemohon" else 0
                rows = conn.execute(
                    "SELECT t.code,t.title,r.full_name,c.name,COALESCE(a.full_name,''),t.channel,"
                    "t.priority,t.status,t.created_at,t.sla_due_at,"
                    "COALESCE(t.first_response_at,''),COALESCE(t.resolved_at,''),"
                    "t.reopen_count,COALESCE(t.satisfaction,'')"
                    " FROM tickets t JOIN users r ON r.id=t.requester_id"
                    " JOIN categories c ON c.id=t.category_id"
                    " LEFT JOIN users a ON a.id=t.assignee_id"
                    " WHERE (?=0 OR t.requester_id=?) ORDER BY t.id LIMIT 5000",
                    (mine, mine)).fetchall()
                w.writerows([tuple(r) for r in rows])
                body = out.getvalue().encode()
                self.send_response(200); self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=tiket-sibantuan.csv")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        finally: conn.close()
    def do_POST(self):
        path = urlparse(self.path).path
        try: data = self.body_json()
        except Exception: return self.send_json({"error": "JSON tidak valid"}, 400)
        conn = connect()
        try:
            if path == "/api/login":
                row = conn.execute("SELECT id,username,password_hash,full_name,role FROM users"
                                   " WHERE username=? AND is_active=1",
                                   (str(data.get("username", "")),)).fetchone()
                if not row or not verify_password(str(data.get("password", "")), row["password_hash"]):
                    return self.send_json({"error": "Username atau password salah"}, 401)
                token = secrets.token_urlsafe(32)
                user = {"id": row["id"], "username": row["username"],
                        "full_name": row["full_name"], "role": row["role"]}
                SESSIONS[token] = user
                return self.send_json(user, headers={
                    "Set-Cookie": f"session={token}; HttpOnly; Path=/; SameSite=Lax"})
            u = self.require()
            if not u: return
            if path == "/api/logout":
                m = re.search(r"session=([A-Za-z0-9_-]+)", self.headers.get("Cookie", ""))
                if m: SESSIONS.pop(m.group(1), None)
                return self.send_json({"ok": True})
            if path == "/api/categories":
                if u["role"] not in LEAD:
                    return self.send_json({"error": "Hanya admin/supervisor yang mengelola kategori"}, 403)
                return self.send_json({"id": create_category(conn, data, u["id"])}, 201)
            if path == "/api/tickets":
                return self.send_json({"id": create_ticket(conn, data, actor=u)}, 201)
            if path == "/api/articles":
                if u["role"] not in STAFF:
                    return self.send_json({"error": "Hanya staf helpdesk yang menulis artikel"}, 403)
                return self.send_json({"id": create_article(conn, data, actor=u)}, 201)
            m = re.fullmatch(r"/api/tickets/(\d+)/(assign|status|comments|escalate|rate)", path)
            if m:
                tid, action = int(m.group(1)), m.group(2)
                if action == "assign":
                    if u["role"] not in STAFF:
                        return self.send_json({"error": "Hanya staf helpdesk yang menugaskan tiket"}, 403)
                    return self.send_json(assign_ticket(conn, tid, data["assignee_id"], actor=u))
                if action == "status":
                    return self.send_json(set_ticket_status(
                        conn, tid, data.get("status", ""), actor=u, note=data.get("note", "")))
                if action == "comments":
                    return self.send_json({"id": add_comment(
                        conn, tid, data.get("body", ""), actor=u,
                        internal=bool(data.get("is_internal")))}, 201)
                if action == "escalate":
                    if u["role"] not in STAFF:
                        return self.send_json({"error": "Hanya staf helpdesk yang mengeskalasi"}, 403)
                    return self.send_json(escalate_ticket(conn, tid, actor=u))
                return self.send_json(rate_ticket(conn, tid, data["score"], actor=u))
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        except (ValueError, KeyError, TypeError) as e:
            conn.rollback(); return self.send_json({"error": str(e)}, 400)
        except sqlite3.IntegrityError as e:
            conn.rollback(); return self.send_json({"error": f"Data melanggar aturan database: {e}"}, 400)
        finally: conn.close()

def main():
    from seed import seed
    conn = init_db(); seed(conn); conn.close()
    port = int(os.environ.get("PORT", "8010"))
    print(f"SIBANTUAN berjalan di http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

if __name__ == "__main__":
    main()
