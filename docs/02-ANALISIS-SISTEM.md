# 02 — Analisis Sistem

## Proses saat ini vs usulan
Saat ini: permintaan masuk lewat chat pribadi agen; yang berteriak paling keras dilayani dulu; tidak ada catatan penyelesaian. Usulan: satu antrean tiket berkode dengan prioritas + SLA, penugasan eksplisit, status yang hanya bisa maju sesuai alur, dan setiap perubahan tercatat di audit log.

## Use case inti
- Pemohon membuat tiket → status BARU, tenggat SLA terhitung.
- Supervisor menugaskan / agen mengambil tiket → DITUGASKAN.
- Agen memproses, bisa MENUNGGU balasan pemohon, menyelesaikan dengan catatan resolusi.
- Pemohon menutup, membuka lagi bila belum beres, atau memberi nilai kepuasan.
- Supervisor mengeskalasi prioritas tiket yang mendesak.
- Staf menulis artikel KB agar masalah berulang bisa diselesaikan mandiri.

## Surface-area scan
- Sumber data: input web saja (kanal lain dicatat manual oleh staf). Tidak ada integrasi email/chat gateway.
- Komponen bersama: autentikasi + RBAC yang sama dengan aplikasi hari sebelumnya; audit log pola sama.
- Kesegaran data: KPI dihitung saat dibaca dari tabel tiket (bukan cache), jadi selalu mutakhir.
- Privasi: pemohon hanya melihat tiketnya; catatan internal disembunyikan dari pemohon di level query; daftar pengguna hanya untuk staf.
- Edge state: dashboard kosong aman (KPI null ditampilkan "-"); tiket tanpa agen tampil "-"; komentar pada tiket final ditolak; penilaian ganda ditolak; eskalasi tiket KRITIS ditolak.
