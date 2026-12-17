"""Seed demo SIBANTUAN — waktu relatif terhadap sekarang agar KPI SLA selalu hidup."""
from datetime import datetime, timedelta
from app import (hash_password, create_category, create_ticket, assign_ticket,
                 set_ticket_status, add_comment, create_article, rate_ticket)

def h(offset_hours):
    return datetime.now().replace(microsecond=0) + timedelta(hours=offset_hours)

def seed(conn):
    if conn.execute("SELECT id FROM users LIMIT 1").fetchone():
        return
    users, actors = {}, {}
    for username, pw, name, role, dept in [
            ("admin", "admin123", "Admin Helpdesk", "admin", "TI"),
            ("supervisor", "supervisor123", "Raka Pradana (Supervisor)", "supervisor", "TI"),
            ("agen", "agen123", "Sinta Dewi (Agen)", "agen", "TI"),
            ("bima", "bima123", "Bima Aditya (Agen)", "agen", "TI"),
            ("pemohon", "pemohon123", "Dewi Lestari", "pemohon", "Keuangan"),
            ("andi", "andi123", "Andi Saputra", "pemohon", "Operasional"),
            ("rina", "rina123", "Rina Amelia", "pemohon", "SDM")]:
        cur = conn.execute(
            "INSERT INTO users(username,password_hash,full_name,role,department) VALUES(?,?,?,?,?)",
            (username, hash_password(pw), name, role, dept))
        users[username] = cur.lastrowid
        actors[username] = {"id": cur.lastrowid, "role": role}
    conn.commit()
    cats = {}
    for code, name, desc in [
            ("JARINGAN", "Jaringan & Internet", "WiFi, LAN, VPN, internet lambat/putus"),
            ("PERANGKAT", "Perangkat & Printer", "Laptop, PC, printer, proyektor"),
            ("AKUN", "Akun & Akses", "Password, hak akses aplikasi, email"),
            ("APLIKASI", "Aplikasi Bisnis", "ERP, absensi, aplikasi internal lain"),
            ("LAINNYA", "Lainnya", "Permintaan di luar kategori di atas")]:
        cats[code] = create_category(conn, {"code": code, "name": name, "description": desc},
                                     users["admin"])

    def ticket(code, requester, cat, title, priority, channel, created_h, desc=""):
        return create_ticket(conn, {"code": code, "requester_id": users[requester],
            "category_id": cats[cat], "title": title, "priority": priority,
            "channel": channel, "description": desc},
            actor=actors[requester], now=h(created_h))

    # 1: kritis, lewat SLA, sedang diproses
    t1 = ticket("TKT-1001", "andi", "JARINGAN", "Internet gudang putus total, operasional berhenti",
                "KRITIS", "TELEPON", -9, "Semua PC gudang tidak bisa akses ERP sejak pagi.")
    assign_ticket(conn, t1, users["agen"], actor=actors["supervisor"])
    add_comment(conn, t1, "Tim jaringan sedang memeriksa switch lantai 1, mohon ditunggu.",
                actors["agen"], now=h(-8))
    set_ticket_status(conn, t1, "DIPROSES", actor=actors["agen"], now=h(-8))
    add_comment(conn, t1, "Switch port 12-24 mati, menunggu switch cadangan dari vendor.",
                actors["agen"], internal=True, now=h(-6))

    # 2: tinggi, ditugaskan, belum diproses
    t2 = ticket("TKT-1002", "pemohon", "APLIKASI", "Laporan keuangan tidak bisa diekspor ke Excel",
                "TINGGI", "WEB", -3, "Tombol ekspor berputar terus lalu error 500.")
    assign_ticket(conn, t2, users["bima"], actor=actors["supervisor"])
    add_comment(conn, t2, "Sedang kami reproduksi di server uji.", actors["bima"], now=h(-2))

    # 3: baru, belum ditugaskan
    ticket("TKT-1003", "rina", "AKUN", "Minta reset password email karyawan baru",
           "SEDANG", "EMAIL", -1)
    # 4: baru kritis hari ini
    ticket("TKT-1004", "andi", "PERANGKAT", "Printer label gudang macet, antrean pengiriman menumpuk",
           "KRITIS", "CHAT", -2)
    # 5: menunggu pemohon
    t5 = ticket("TKT-1005", "pemohon", "PERANGKAT", "Laptop sering mati sendiri saat rapat",
                "SEDANG", "WEB", -30)
    assign_ticket(conn, t5, users["agen"], actor=actors["supervisor"])
    set_ticket_status(conn, t5, "DIPROSES", actor=actors["agen"], now=h(-28))
    add_comment(conn, t5, "Mohon info: mati saat colok charger atau juga saat baterai?",
                actors["agen"], now=h(-27))
    set_ticket_status(conn, t5, "MENUNGGU", actor=actors["agen"], now=h(-27))

    # 6: selesai tepat waktu + dinilai 5
    t6 = ticket("TKT-1006", "rina", "AKUN", "Tidak bisa login aplikasi absensi",
                "TINGGI", "CHAT", -50)
    assign_ticket(conn, t6, users["agen"], actor=actors["supervisor"])
    add_comment(conn, t6, "Akun terkunci karena salah password 5x, sudah kami buka.",
                actors["agen"], now=h(-49))
    set_ticket_status(conn, t6, "DIPROSES", actor=actors["agen"], now=h(-49))
    set_ticket_status(conn, t6, "SELESAI", actor=actors["agen"],
                      note="Unlock akun dan reset password, pemohon konfirmasi bisa login.",
                      now=h(-46))
    rate_ticket(conn, t6, 5, actors["rina"])

    # 7: ditutup, selesai lewat SLA (kepatuhan tidak 100%), dinilai 3
    t7 = ticket("TKT-1007", "andi", "JARINGAN", "WiFi ruang rapat sinyal lemah",
                "SEDANG", "WEB", -120)
    assign_ticket(conn, t7, users["bima"], actor=actors["supervisor"])
    set_ticket_status(conn, t7, "DIPROSES", actor=actors["bima"], now=h(-110))
    set_ticket_status(conn, t7, "SELESAI", actor=actors["bima"],
                      note="Tambah access point baru di ruang rapat lantai 2.", now=h(-80))
    set_ticket_status(conn, t7, "DITUTUP", actor=actors["andi"], now=h(-78))
    rate_ticket(conn, t7, 3, actors["andi"])

    # 8: selesai, pernah dibuka lagi sekali
    t8 = ticket("TKT-1008", "pemohon", "APLIKASI", "Data absensi kemarin tidak muncul di rekap",
                "SEDANG", "EMAIL", -96)
    assign_ticket(conn, t8, users["agen"], actor=actors["supervisor"])
    set_ticket_status(conn, t8, "DIPROSES", actor=actors["agen"], now=h(-90))
    set_ticket_status(conn, t8, "SELESAI", actor=actors["agen"],
                      note="Sinkronisasi ulang data mesin fingerprint.", now=h(-88))
    set_ticket_status(conn, t8, "DIPROSES", actor=actors["pemohon"], now=h(-70))
    add_comment(conn, t8, "Masih ada 3 karyawan yang datanya kosong, mohon dicek lagi.",
                actors["pemohon"], now=h(-70))
    set_ticket_status(conn, t8, "SELESAI", actor=actors["agen"],
                      note="Perbaikan mapping ID karyawan, rekap lengkap.", now=h(-60))
    rate_ticket(conn, t8, 4, actors["pemohon"])

    # 9: rendah, baru
    ticket("TKT-1009", "rina", "LAINNYA", "Permintaan mouse cadangan untuk ruang training",
           "RENDAH", "WALKIN", -5)
    # 10: diproses bima
    t10 = ticket("TKT-1010", "andi", "PERANGKAT", "Proyektor ruang training gambar bergaris",
                 "SEDANG", "WEB", -10)
    assign_ticket(conn, t10, users["bima"], actor=actors["supervisor"])
    set_ticket_status(conn, t10, "DIPROSES", actor=actors["bima"], now=h(-9))
    # 11: dibatalkan pemohon
    t11 = ticket("TKT-1011", "pemohon", "AKUN", "Minta akses folder proyek lama",
                 "RENDAH", "WEB", -26)
    set_ticket_status(conn, t11, "DIBATALKAN", actor=actors["pemohon"], now=h(-25))
    # 12: selesai cepat hari ini
    t12 = ticket("TKT-1012", "rina", "JARINGAN", "VPN tidak bisa terhubung dari rumah",
                 "TINGGI", "TELEPON", -6)
    assign_ticket(conn, t12, users["agen"], actor=actors["supervisor"])
    add_comment(conn, t12, "Sertifikat VPN kedaluwarsa, kami terbitkan ulang.",
                actors["agen"], now=h(-5))
    set_ticket_status(conn, t12, "DIPROSES", actor=actors["agen"], now=h(-5))
    set_ticket_status(conn, t12, "SELESAI", actor=actors["agen"],
                      note="Sertifikat VPN baru terkirim, koneksi teruji.", now=h(-4))

    for cat, title, body, views in [
            ("AKUN", "Cara reset password email sendiri",
             "Buka portal akun, pilih Lupa Password, ikuti tautan verifikasi ke nomor HP terdaftar.", 142),
            ("JARINGAN", "VPN tidak terhubung: cek sertifikat",
             "Periksa tanggal sertifikat VPN; bila kedaluwarsa, buat tiket kategori Jaringan prioritas Tinggi.", 87),
            ("PERANGKAT", "Printer macet: langkah pertama",
             "Matikan printer, tarik kertas perlahan searah jalur keluar, nyalakan lagi, cetak halaman uji.", 64),
            ("APLIKASI", "Ekspor laporan gagal: kurangi rentang tanggal",
             "Ekspor maksimal 3 bulan per berkas; rentang lebih besar menyebabkan timeout.", 39)]:
        aid = create_article(conn, {"category_id": cats[cat], "title": title, "body": body},
                             actors["supervisor"])
        conn.execute("UPDATE kb_articles SET view_count=? WHERE id=?", (views, aid))
    conn.commit()
