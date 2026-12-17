import sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app

NOW = datetime(2026, 12, 17, 10, 0, 0)

class SIBANTUANTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = app.init_db(Path(self.tmp.name) / "test.db")
        self.u, self.actor = {}, {}
        for uname, role in [("admin", "admin"), ("sup", "supervisor"), ("agen", "agen"),
                            ("agen2", "agen"), ("pemohon", "pemohon"), ("lain", "pemohon")]:
            cur = self.conn.execute(
                "INSERT INTO users(username,password_hash,full_name,role) VALUES(?,?,?,?)",
                (uname, "x$y", uname.title(), role))
            self.u[uname] = cur.lastrowid
            self.actor[uname] = {"id": cur.lastrowid, "role": role}
        self.conn.commit()
        self.cat = app.create_category(self.conn, {"code": "JAR", "name": "Jaringan"},
                                       self.u["admin"])

    def tearDown(self):
        self.conn.close(); self.tmp.cleanup()

    def ticket(self, priority="SEDANG", requester="pemohon", now=NOW, **kw):
        data = {"requester_id": self.u[requester], "category_id": self.cat,
                "title": kw.pop("title", "WiFi putus"), "priority": priority, **kw}
        return app.create_ticket(self.conn, data, actor=self.actor[requester], now=now)

    def row(self, tid):
        return self.conn.execute(
            "SELECT code,status,priority,sla_hours,sla_due_at,assignee_id,first_response_at,"
            "resolved_at,reopen_count,satisfaction FROM tickets WHERE id=?", (tid,)).fetchone()

    def test_sla_due_per_priority(self):
        for prio, hours in [("KRITIS", 4), ("TINGGI", 8), ("SEDANG", 24), ("RENDAH", 72)]:
            t = self.ticket(priority=prio)
            r = self.row(t)
            self.assertEqual(r["sla_hours"], hours)
            self.assertEqual(r["sla_due_at"],
                             (NOW + timedelta(hours=hours)).strftime(app.FMT))

    def test_title_required_and_bad_priority_channel_category(self):
        with self.assertRaises(ValueError): self.ticket(title="  ")
        with self.assertRaises(ValueError): self.ticket(priority="PARAH")
        with self.assertRaises(ValueError): self.ticket(channel="FAX")
        with self.assertRaises(ValueError):
            app.create_ticket(self.conn, {"requester_id": self.u["pemohon"],
                "category_id": 999, "title": "X"}, actor=self.actor["pemohon"], now=NOW)

    def test_pemohon_cannot_create_for_others(self):
        with self.assertRaises(ValueError):
            app.create_ticket(self.conn, {"requester_id": self.u["lain"],
                "category_id": self.cat, "title": "Titip"}, actor=self.actor["pemohon"], now=NOW)

    def test_duplicate_code_and_category_rejected(self):
        self.ticket(code="TKT-1")
        with self.assertRaises(ValueError): self.ticket(code="TKT-1")
        with self.assertRaises(ValueError):
            app.create_category(self.conn, {"code": "jar", "name": "Duplikat"})

    def test_assign_sets_ditugaskan_and_staff_only(self):
        t = self.ticket()
        with self.assertRaises(ValueError):
            app.assign_ticket(self.conn, t, self.u["pemohon"], actor=self.actor["sup"])
        out = app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        self.assertEqual(out["status"], "DITUGASKAN")
        self.assertEqual(self.row(t)["assignee_id"], self.u["agen"])

    def test_agen_only_takes_own_and_handles_own(self):
        t = self.ticket()
        with self.assertRaises(ValueError):
            app.assign_ticket(self.conn, t, self.u["agen2"], actor=self.actor["agen"])
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["agen"])
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["agen2"], now=NOW)
        app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["agen"], now=NOW)

    def test_flow_cannot_skip(self):
        t = self.ticket()
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "SELESAI", actor=self.actor["admin"],
                                  note="beres", now=NOW)
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["admin"], now=NOW)

    def test_resolve_requires_note_and_sets_resolved_at(self):
        t = self.ticket()
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["agen"], now=NOW)
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "SELESAI", actor=self.actor["agen"], now=NOW)
        later = NOW + timedelta(hours=3)
        app.set_ticket_status(self.conn, t, "SELESAI", actor=self.actor["agen"],
                              note="Ganti kabel LAN", now=later)
        self.assertEqual(self.row(t)["resolved_at"], later.strftime(app.FMT))

    def test_reopen_clears_resolved_and_counts(self):
        t = self.ticket()
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["agen"], now=NOW)
        app.set_ticket_status(self.conn, t, "SELESAI", actor=self.actor["agen"],
                              note="beres", now=NOW)
        app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["pemohon"], now=NOW)
        r = self.row(t)
        self.assertEqual((r["status"], r["reopen_count"], r["resolved_at"]),
                         ("DIPROSES", 1, None))

    def test_closed_and_cancelled_are_final(self):
        t = self.ticket()
        app.set_ticket_status(self.conn, t, "DIBATALKAN", actor=self.actor["pemohon"], now=NOW)
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["admin"], now=NOW)
        with self.assertRaises(ValueError):
            app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        with self.assertRaises(ValueError):
            app.add_comment(self.conn, t, "halo", self.actor["pemohon"], now=NOW)

    def test_first_response_only_public_staff_comment(self):
        t = self.ticket()
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        app.add_comment(self.conn, t, "catatan dalam", self.actor["agen"],
                        internal=True, now=NOW + timedelta(hours=1))
        self.assertIsNone(self.row(t)["first_response_at"])
        app.add_comment(self.conn, t, "sedang kami cek", self.actor["agen"],
                        now=NOW + timedelta(hours=2))
        first = self.row(t)["first_response_at"]
        self.assertEqual(first, (NOW + timedelta(hours=2)).strftime(app.FMT))
        app.add_comment(self.conn, t, "update lagi", self.actor["agen"],
                        now=NOW + timedelta(hours=3))
        self.assertEqual(self.row(t)["first_response_at"], first)

    def test_comment_guards(self):
        t = self.ticket()
        with self.assertRaises(ValueError):
            app.add_comment(self.conn, t, "  ", self.actor["pemohon"], now=NOW)
        with self.assertRaises(ValueError):  # internal bukan untuk pemohon
            app.add_comment(self.conn, t, "rahasia", self.actor["pemohon"],
                            internal=True, now=NOW)
        with self.assertRaises(ValueError):  # pemohon lain tidak bisa ikut campur
            app.add_comment(self.conn, t, "ikut", self.actor["lain"], now=NOW)

    def test_escalate_raises_priority_keeps_sla(self):
        t = self.ticket(priority="SEDANG")
        due_before = self.row(t)["sla_due_at"]
        self.assertEqual(app.escalate_ticket(self.conn, t, actor=self.actor["sup"])["priority"],
                         "TINGGI")
        self.assertEqual(self.row(t)["sla_due_at"], due_before)
        app.escalate_ticket(self.conn, t, actor=self.actor["sup"])
        with self.assertRaises(ValueError):
            app.escalate_ticket(self.conn, t, actor=self.actor["sup"])  # sudah KRITIS

    def test_rate_rules(self):
        t = self.ticket()
        with self.assertRaises(ValueError):
            app.rate_ticket(self.conn, t, 5, self.actor["pemohon"])  # belum selesai
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["agen"], now=NOW)
        app.set_ticket_status(self.conn, t, "SELESAI", actor=self.actor["agen"],
                              note="beres", now=NOW)
        with self.assertRaises(ValueError):
            app.rate_ticket(self.conn, t, 5, self.actor["lain"])
        with self.assertRaises(ValueError):
            app.rate_ticket(self.conn, t, 6, self.actor["pemohon"])
        app.rate_ticket(self.conn, t, 4, self.actor["pemohon"])
        with self.assertRaises(ValueError):
            app.rate_ticket(self.conn, t, 5, self.actor["pemohon"])  # sudah dinilai

    def test_pemohon_cannot_process_or_resolve(self):
        t = self.ticket()
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        with self.assertRaises(ValueError):
            app.set_ticket_status(self.conn, t, "DIPROSES", actor=self.actor["pemohon"], now=NOW)

    def test_article_staff_only(self):
        with self.assertRaises(ValueError):
            app.create_article(self.conn, {"category_id": self.cat, "title": "X", "body": "Y"},
                               self.actor["pemohon"])
        aid = app.create_article(self.conn, {"category_id": self.cat,
            "title": "Reset password", "body": "Langkah..."}, self.actor["agen"])
        self.assertGreater(aid, 0)
        with self.assertRaises(ValueError):
            app.create_article(self.conn, {"category_id": self.cat, "title": "", "body": "Y"},
                               self.actor["agen"])

    def test_dashboard_kpi(self):
        # 1 kritis lewat SLA terbuka, 1 selesai tepat waktu dinilai, 1 baru belum ditugaskan
        old = self.ticket(priority="KRITIS", now=NOW - timedelta(hours=30))
        app.assign_ticket(self.conn, old, self.u["agen"], actor=self.actor["sup"])
        done = self.ticket(priority="SEDANG", now=NOW - timedelta(hours=34))
        app.assign_ticket(self.conn, done, self.u["agen"], actor=self.actor["sup"])
        app.add_comment(self.conn, done, "cek", self.actor["agen"],
                        now=NOW - timedelta(hours=33))
        app.set_ticket_status(self.conn, done, "DIPROSES", actor=self.actor["agen"],
                              now=NOW - timedelta(hours=33))
        app.set_ticket_status(self.conn, done, "SELESAI", actor=self.actor["agen"],
                              note="beres", now=NOW - timedelta(hours=30))
        app.rate_ticket(self.conn, done, 5, self.actor["pemohon"])
        self.ticket(now=NOW)
        d = app.dashboard(self.conn, now=NOW)
        self.assertEqual(d["tiket_terbuka"], 2)
        self.assertEqual(d["belum_ditugaskan"], 1)
        self.assertEqual(d["kritis_terbuka"], 1)
        self.assertEqual(d["sla_terlampaui_terbuka"], 1)
        self.assertEqual(d["kepatuhan_sla_persen"], 100.0)
        self.assertEqual(d["rata_rata_resolusi_jam"], 4.0)
        self.assertEqual(d["rata_rata_respons_pertama_jam"], 1.0)
        self.assertEqual(d["csat_rata_rata"], 5.0)
        self.assertEqual(d["tiket_baru_hari_ini"], 1)

    def test_dashboard_empty_is_safe(self):
        d = app.dashboard(self.conn, now=NOW)
        self.assertEqual(d["tiket_terbuka"], 0)
        self.assertIsNone(d["kepatuhan_sla_persen"])
        self.assertIsNone(d["csat_rata_rata"])

    def test_audit_log_written(self):
        t = self.ticket()
        app.assign_ticket(self.conn, t, self.u["agen"], actor=self.actor["sup"])
        n = self.conn.execute("SELECT COUNT(*) n FROM audit_log WHERE entity='tickets'"
                              ).fetchone()["n"]
        self.assertGreaterEqual(n, 2)

    def test_password_hash_roundtrip(self):
        stored = app.hash_password("rahasia123")
        self.assertTrue(app.verify_password("rahasia123", stored))
        self.assertFalse(app.verify_password("salah", stored))

if __name__ == "__main__":
    unittest.main()
