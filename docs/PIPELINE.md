# Pipeline data Temu KKN

Keputusan aktif, 30 Desember 2026. Rincian pengambilan dan arsip terdapat pada PIPELINE.md di repo Radar.

| Tahap | Sumber utama | Hasil dan gate |
| --- | --- | --- |
| Pengumuman | Revisi publik Radar | Jenis, tahun dan jadwal awal. Text AI DeepSeek RouterPlus High; fallback Luna. Jika provider gagal, data awal tidak tertahan. |
| Dokumen | URL publik, poster dan PDF terikat revisi/hash | Native PDF, RapidOCR Latin, Luna untuk review gambar. Tidak memaksakan vision pada DeepSeek. |
| Bukti | Markdown halaman terikat hash | Cuplikan lokal valid, tanpa AI per potongan dokumen pada timer. |
| Profil | Semua teks satu tim yang sudah terikat sumber | Satu proses semantic_profiles, DeepSeek High utama, Luna fallback untuk kegagalan. Kutipan, lingkup prodi, struktur divisi dan nama diperiksa. |
| Proyeksi | Profil + fakta dan jadwal dari sumber | Identitas canonical, alias, status, filter dan jadwal. Validasi tanggal; extension yang sah mengalahkan jadwal lama. |
| Publikasi | Snapshot privat sebelum web | Build statis dengan gate counts, integrity, privacy, links, lalu symlink atomik. |

Profil ditautkan pada hash isi pesan, halaman hasil transkripsi, model/metode halaman, dan versi kontrak/prompt. Perubahan fakta memicu profil baru. Profil lama boleh muncul sementara jika kutipan masih tepat, tetapi tidak dihitung lengkap. Tidak ada model call saat build web. Pemrosesan rutin hanya memanggil model untuk tim yang belum memiliki cache sesuai sumber terbaru; retry per tim berganti provider dengan cooldown. Tidak perlu dua lintasan identity lalu full; identitas dihasilkan oleh profil yang sama, dan penggabungan kanonik dijalankan kembali bila identitas bertambah.

## Pengukuran

healthz membagi kualitas menjadi fullProfiles, provisionalProfiles, identityOnly dan localFallback (jumlah harus sama dengan entries). Status tanggal belum diketahui tidak berarti profil belum lengkap. Jumlah pengumuman bukan jumlah tim. Audit lokal halaman terpisah dari persentase tim yang sudah dianalisis model. Ketidaktersediaan dokumen sumber harus dilaporkan, tidak ditutup dengan data tebakan.

## Kriteria penerimaan inkremental

1. Setiap perubahan terhadap jadwal, identitas, klasifikasi, prodi, OCR, cache dan alias mendapat tes regresi sintetis sebelum rilis.
2. Year/period lintas tahun, perpanjangan, onboarding bukan pendaftaran, alias cohort, scope prodi, judul palsu, sumber yang diubah, dan ketidaktersediaan provider ditangani tanpa mengarang.
3. Tes unit, pemeriksaan semua halaman publik/privasi, snapshot SQLite, browser Chromium dan Firefox serta viewport mobile dan desktop.
4. Rilis aman; jika gate gagal, rilis lama tetap aktif. Pengunduh dan pemrosesan tetap berjalan otomatis. Pemrosesan profil tertunda tidak boleh menghentikan jadwal rilis dan tidak boleh dianggap selesai.
5. Tidak ada raw poster/PDF/transkrip, database privat, log, konfigurasi kredensial, atau data siswa pada repository publik.

Pengukuran 30 Desember: fixture identik, Luna 16,2 detik dan DeepSeek 34,1 detik; keduanya menghasilkan identitas, dua jadwal, satu divisi, dua aturan prodi/klaster dan satu syarat valid. Routing memprioritaskan Luna untuk konteks >=10.000 karakter (uji satu fixture, bukan jaminan latensi), DeepSeek untuk teks pendek. Retry berganti provider dari percobaan aktual.
