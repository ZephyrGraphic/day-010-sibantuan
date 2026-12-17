# 04 — Analisis Data & KPI Dashboard

| KPI | Definisi |
|---|---|
| Tiket terbuka | status BARU/DITUGASKAN/DIPROSES/MENUNGGU |
| Baru hari ini | date(created_at) = hari ini |
| Belum ditugaskan | status BARU dan assignee kosong |
| Kritis terbuka | prioritas KRITIS dan masih terbuka |
| SLA terlampaui (terbuka) | sla_due_at < sekarang dan masih terbuka |
| Selesai 7 hari | resolved_at dalam 7 hari terakhir |
| Rata-rata resolusi | AVG(resolved_at − created_at) jam, tiket yang pernah selesai |
| Rata-rata respons pertama | AVG(first_response_at − created_at) jam |
| Kepatuhan SLA | % tiket selesai dengan resolved_at ≤ sla_due_at |
| CSAT | AVG(satisfaction) dan jumlah penilai |
| Dibuka lagi | SUM(reopen_count) — sinyal penyelesaian belum tuntas |
| Per kategori / beban agen / SLA terdekat | agregasi terbuka per kategori dan agen; 10 tiket terbuka dengan tenggat terdekat |

## Insight dari data seed
Seed memuat 12 tiket: satu KRITIS lewat SLA yang masih diproses (internet gudang), dua BARU belum ditugaskan (satu KRITIS printer label), satu MENUNGGU balasan pemohon, dan riwayat selesai campuran tepat waktu/lewat SLA sehingga kepatuhan SLA tidak 100% — dashboard langsung menunjukkan di mana antrean macet (belum ditugaskan + lewat SLA) dan siapa agen paling terbebani.
