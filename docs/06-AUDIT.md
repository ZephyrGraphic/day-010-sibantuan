# 06 — Audit SIBANTUAN

## Hasil uji (17 Desember 2026)
- 20 unittest aturan bisnis LULUS (±8 dtk): SLA per prioritas, validasi judul/prioritas/kanal/kategori, pemohon tidak bisa membuat tiket untuk orang lain, kode duplikat ditolak, penugasan hanya staf, agen hanya mengambil & menangani tiketnya, alur status tidak bisa lompat, resolusi wajib catatan, reopen mengosongkan resolved_at + menghitung, DITUTUP/DIBATALKAN final, respons pertama hanya komentar publik staf, guard komentar (kosong/internal/pemohon lain), eskalasi menaikkan prioritas tanpa menggeser SLA, aturan CSAT, pemohon tidak bisa memproses, artikel hanya staf, KPI dashboard, dashboard kosong aman, audit log, hash password.
- Uji asap HTTP terhadap server nyata (port 8010, DB seed): health 200, tanpa login 401, login salah 401, login admin ok, dashboard/tickets/categories/articles/users/audit 200, CSV tiket 13 baris (header + 12 tiket), pemohon buat kategori 403, pemohon lihat users 403, pemohon hanya melihat 4 tiket miliknya, lompat BARU→SELESAI 400, agen menugaskan ke agen lain 400.
- Screenshot Playwright Chromium 1440x900 (login, dashboard, antrean tiket) diperiksa visual: KPI dan 12 tiket seed tampil, lencana LEWAT SLA muncul pada tiket yang memang lewat tenggat.

## Keamanan
- Password PBKDF2-HMAC-SHA256 200 ribu iterasi + salt acak; sesi token acak cookie HttpOnly SameSite=Lax.
- RBAC ditegakkan di server per endpoint dan per aturan bisnis (bukan hanya menyembunyikan tombol).
- Semua SQL terparameterisasi, kolom eksplisit, list LIMIT/OFFSET; output HTML di-escape di frontend.
- Catatan internal disaring di query untuk pemohon; ekspor CSV pemohon dibatasi tiketnya.

## Sisa risiko (jujur)
- Akun demo berpassword lemah dan tercantum di README — wajib diganti/dinonaktifkan sebelum produksi.
- HTTP lokal tanpa TLS; jangan expose ke jaringan tanpa reverse proxy TLS.
- Belum ada proteksi CSRF token dan rate-limit login (SameSite=Lax mengurangi, bukan menghilangkan).
- Sesi in-memory: restart server = semua logout; tidak cocok multi-instance.
- SLA memakai jam dinding 24/7, bukan jam kerja; status MENUNGGU tidak menghentikan jam SLA.
- Kanal EMAIL/TELEPON/CHAT hanya label — belum ada gateway masuk otomatis; notifikasi email/WA belum ada.
- view_count artikel KB hanya dari seed; belum ada endpoint baca-artikel yang menaikkannya.
- Lampiran berkas pada tiket belum didukung.

## Vonis
LULUS DENGAN CATATAN — berfungsi penuh untuk cakupan hari ke-10; catatan di atas wajib dibereskan sebelum dipakai produksi sungguhan.
