# 01 — SRS SIBANTUAN (Tiket & Helpdesk)

## Masalah
Permintaan bantuan TI di perusahaan menengah tercecer di chat/telepon/email: tidak ada antrean, tidak jelas siapa menangani, tidak ada tenggat (SLA), dan manajemen tidak bisa mengukur kualitas layanan. SIBANTUAN memusatkan tiket, penugasan agen, SLA per prioritas, komentar (publik + catatan internal), eskalasi, penilaian kepuasan (CSAT), dan knowledge base.

## Aktor & peran
| Peran | Hak |
|---|---|
| admin | Semua, termasuk audit log |
| supervisor | Kelola kategori, tugaskan/eskalasi tiket, tulis artikel KB |
| agen | Ambil tiket untuk diri sendiri, proses/selesaikan tiketnya, komentar + catatan internal, tulis artikel |
| pemohon | Buat tiket untuk diri sendiri, lihat/komentari tiket sendiri, tutup/batalkan/buka lagi, beri nilai kepuasan |

## Kebutuhan fungsional
1. Login sesi HttpOnly, password PBKDF2-HMAC-SHA256 200 ribu iterasi.
2. Tiket: kode unik, pemohon, kategori, kanal (WEB/EMAIL/TELEPON/CHAT/WALKIN), prioritas, deskripsi.
3. SLA otomatis dari prioritas: KRITIS 4 jam, TINGGI 8 jam, SEDANG 24 jam, RENDAH 72 jam (jam dinding, bukan jam kerja — lihat audit).
4. Alur status tidak bisa lompat: BARU→DITUGASKAN→DIPROSES⇄MENUNGGU→SELESAI→DITUTUP; SELESAI boleh dibuka lagi ke DIPROSES (reopen terhitung); BARU/DITUGASKAN boleh DIBATALKAN; DITUTUP/DIBATALKAN final.
5. Penyelesaian wajib catatan resolusi; penugasan hanya ke staf helpdesk.
6. Komentar publik + catatan internal (tidak terlihat pemohon); komentar publik pertama staf = respons pertama.
7. Eskalasi menaikkan prioritas satu tingkat; tenggat SLA asal tidak digeser.
8. CSAT 1–5 sekali per tiket, hanya pemohon pemilik, hanya setelah SELESAI/DITUTUP.
9. Knowledge base: artikel per kategori, hanya staf yang menulis, bisa dicari.
10. Dashboard KPI, ekspor CSV tiket (pemohon hanya tiketnya), audit log khusus admin, list berpaginasi.

## Non-fungsional
Satu perintah jalan, SQLite, tanpa dependensi eksternal; semua query terparameterisasi; validasi aturan bisnis di server.
