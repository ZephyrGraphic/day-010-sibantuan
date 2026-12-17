# SIBANTUAN — Tiket & Helpdesk

Hari ke-10 Program 365 Aplikasi Enterprise. Aplikasi helpdesk TI: tiket berkode unik dengan kategori, kanal, prioritas, dan SLA otomatis (KRITIS 4 jam, TINGGI 8 jam, SEDANG 24 jam, RENDAH 72 jam); penugasan agen; alur status BARU→DITUGASKAN→DIPROSES⇄MENUNGGU→SELESAI→DITUTUP dengan reopen terhitung; komentar publik + catatan internal; respons pertama tercatat; eskalasi prioritas tanpa menggeser tenggat SLA; penilaian kepuasan CSAT 1–5; knowledge base; dashboard KPI (lewat SLA, kepatuhan SLA, rata-rata resolusi/respons, CSAT, beban agen); ekspor CSV; RBAC empat peran; audit log.

## Screenshot

**Halaman login**

![Halaman login](docs/screenshots/login.png)

**Dashboard KPI dan antrean tiket**

![Dashboard KPI dan antrean tiket](docs/screenshots/dashboard.png)

**Antrean tiket dengan prioritas, tenggat SLA, dan status**

![Antrean tiket dengan prioritas, tenggat SLA, dan status](docs/screenshots/tiket.png)

## Menjalankan
```bash
python3 app.py
# buka http://127.0.0.1:8010
```
Port dapat diganti lewat variabel `PORT`, lokasi database lewat `SIBANTUAN_DB`. Database SQLite dibuat dan di-seed otomatis pada jalan pertama (seed butuh beberapa detik untuk hashing akun demo). Alternatif Docker: `docker build -t sibantuan . && docker run -p 8010:8010 sibantuan`.

## Akun demo (ganti sebelum produksi)
| Username | Password | Peran |
|---|---|---|
| admin | admin123 | admin |
| supervisor | supervisor123 | supervisor |
| agen | agen123 | agen |
| pemohon | pemohon123 | pemohon |

## Fitur inti
- Tiket: kode unik, kategori aktif, kanal WEB/EMAIL/TELEPON/CHAT/WALKIN, prioritas menentukan tenggat SLA; pemohon hanya membuat & melihat tiketnya sendiri.
- Penugasan hanya ke staf helpdesk; agen hanya mengambil dan menangani tiketnya; alur status tidak bisa lompat; penyelesaian wajib catatan resolusi; SELESAI boleh dibuka lagi (reopen terhitung); DITUTUP/DIBATALKAN final.
- Komentar publik + catatan internal (tersembunyi dari pemohon); komentar publik pertama staf menjadi respons pertama.
- Eskalasi menaikkan prioritas satu tingkat tanpa menggeser tenggat SLA asal; CSAT 1–5 sekali per tiket oleh pemohon pemilik setelah selesai.
- Knowledge base per kategori (staf yang menulis, bisa dicari), dashboard KPI dihitung saat dibaca, ekspor CSV tiket, audit log khusus admin, list berpaginasi.

## Pengujian
```bash
python3 -m unittest discover -s tests -v
```
20 unittest aturan bisnis lulus; uji asap HTTP dan audit jujur ada di `docs/06-AUDIT.md`.

## Dokumen
`docs/01-SRS.md` · `docs/02-ANALISIS-SISTEM.md` · `docs/03-ARSITEKTUR-DATABASE.md` · `docs/04-ANALISIS-DATA.md` · `docs/05-UIUX.md` · `docs/06-AUDIT.md` · skema di `schema.sql`.
