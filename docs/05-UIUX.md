# 05 — UI/UX

Mengikuti skill enterprise-ui: layar kerja yang tenang dan padat, data adalah isi utama, tanpa dekorasi.

- Satu halaman: header identitas + pengguna, baris KPI, antrean tiket, knowledge base.
- Tugas utama di atas lipatan: KPI (terbuka, belum ditugaskan, kritis, lewat SLA) lalu tabel antrean terurut prioritas→tenggat SLA.
- Lencana status/prioritas; tiket lewat SLA diberi lencana merah "LEWAT SLA" (teks, bukan warna saja).
- Aksi kontekstual per status (Ambil/Proses/Menunggu/Selesaikan/Tutup/Buka lagi/Eskalasi) — tombol yang tidak relevan tidak ditampilkan; server tetap memvalidasi RBAC + alur.
- Keadaan kosong eksplisit ("Tidak ada tiket pada filter ini."), error server ditampilkan apa adanya di area role=alert, fokus keyboard terlihat (:focus-visible), label aria pada select.
- Palet tunggal teal gelap + netral; tabel menyusut font di layar kecil.
