# 03 — Arsitektur Database

Mengikuti skill database-architecture: pola query dulu, baru skema.

## Pola query nyata
1. Antrean tiket terurut prioritas lalu tenggat SLA, filter status (dan pemohon untuk peran pemohon) → index (status, sla_due_at), (priority, status), (requester_id, created_at).
2. Beban agen: tiket terbuka per assignee → index (assignee_id, status).
3. KPI dashboard: hitung per status/prioritas, SLA terlampaui terbuka, rata-rata resolusi/respons pertama, CSAT → kolom waktu di tickets + index (created_at), (category_id, status).
4. Komentar per tiket urut waktu → index (ticket_id, created_at).
5. Artikel KB terbit per kategori, urut view_count → index (category_id, is_published).

## Skema (3NF)
- users(id, username unik, password_hash, full_name, role, department, is_active)
- categories(id, code unik, name, description, is_active)
- tickets(id, code unik, requester_id FK, category_id FK, assignee_id FK, title, description, channel, priority, status, sla_hours, created_at, sla_due_at, first_response_at, resolved_at, closed_at, resolution_note, reopen_count, satisfaction)
- ticket_comments(id, ticket_id FK, user_id FK, body, is_internal, created_at)
- kb_articles(id, category_id FK, author_id FK, title, body, is_published, view_count, ...)
- audit_log(id, user_id FK, action, entity, entity_id, detail, created_at)

Nilai turunan (lewat SLA, kepatuhan, rata-rata) tidak disimpan — dihitung saat dibaca agar tidak basi. CHECK constraint menjaga enum status/prioritas/kanal, sla_hours>0, satisfaction 1–5. Semua query aplikasi: kolom eksplisit (tanpa SELECT *), terparameterisasi, list dengan LIMIT/OFFSET (maks 200; ekspor CSV maks 5000 baris).
