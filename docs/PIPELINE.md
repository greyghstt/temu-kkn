# Pipeline data Temu KKN

Keputusan aktif, 31 Desember 2026. Rincian pengambilan dan arsip terdapat pada PIPELINE.md di repo Radar.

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

Pengukuran 30 Desember: fixture identik, Luna 16,2 detik dan DeepSeek 34,1 detik; keduanya menghasilkan identitas, dua jadwal, satu divisi, dua aturan prodi/klaster dan satu syarat valid. Pengukuran lama ini hanya satu fixture, bukan aturan routing. DeepSeek High sekarang menjadi pilihan awal untuk semua teks; Luna menjadi alternatif jika hasil gagal atau provider terkena cooldown. Format fakta ringkas untuk konteks >=10.000 karakter dan Luna memakai batas informasi yang sama dengan format objek. Retry berganti provider dari percobaan aktual.


## Audit shift-left 31 Desember 2026

- Service analisis membaca `radar-semantic.sqlite`, snapshot privat atomik dari Radar, bukan database WAL aktif. SQLite backup, mode DELETE, quick_check, izin 0600. Salinan satu saja, diganti setelah siklus Radar. Worker tidak memperoleh izin tulis database asli; sumber guidebook/poster tetap berada pada root data yang sama. Bila snapshot gagal, versi sebelumnya dipertahankan.
- Arsip halaman disalin konsisten ke SQLite in-memory dalam waktu terbatas; fingerprint dan isi prompt berasal dari satu snapshot, tanpa menahan lock baca terhadap writer pada database journal DELETE.
- JSON transport menolak respons terpotong, key duplikat, NaN, objek jamak, dan event error setelah text; toleransi hanya fence dan trailing comma struktural, tanpa mengubah data di dalam string.
- Model text utama DeepSeek High untuk semua panjang. Format alternatif ringkas mempertahankan batas field yang sama. Provider yang benar-benar mengembalikan rate-limit atau kegagalan autentikasi diberi cooldown persisten 15 menit. Provider sehat mengambil pekerjaan yang belum dikirim; bila keduanya cooldown, percobaan tidak bertambah. Provider vision tetap Luna, bukan DeepSeek text-only.
- Bukti kutipan menggunakan batas token, termasuk angka. Prioritas tanpa kata pendukung diturunkan menjadi penyebutan, semua prodi dalam satu klaster tidak berarti seluruh prodi, dan pengecualian eksplisit dalam pengumuman terkini tidak boleh hilang akibat output model yang parsial.
- Identitas hasil gabungan ditandai sementara sampai profil kanonik tersedia. Cache JSON lama hanya dapat diimpor jika record belum ada, tanpa menimpa hasil/retry yang lebih baru. Respons satu batch tidak boleh memuat ID asing atau duplikat.
- Definisi fullProfiles: profil dengan cache yang sesuai sumber dan sudah diproses/tervalidasi. Bukan jaminan seluruh fakta di setiap dokumen berhasil diekstrak. Perubahan instruksi ringkas mengubah fingerprint; profil lama yang masih mempunyai bukti valid dipakai sementara, kemudian diproses ulang bertahap.
- Jika perlu rollback, pulihkan unit service dan kode terkait; jangan menimpa database Radar maupun cache sumber dengan salinan lama. Snapshot adalah input turunan, bukan backup pemulihan dataset.

- Rilis berkala menjalankan regresi unit web offline sebelum build, diikuti gate publikasi yang sudah ada. Tes browser khusus reflow/aksesibilitas memakai navigasi versi web aktif, tidak mengandalkan komponen preview yang sudah dihapus.
- Gangguan timeout, rate limit, atau autentikasi pada pemrosesan profil mencoba satu provider alternatif yang sehat dalam siklus sama. Hasil yang sudah tersimpan tidak dikirim ulang. Batas waktu keseluruhan worker 5.400 detik menyisakan ruang sebelum timeout service 6.000 detik. Respons invalid JSON tetap mengikuti antrean retry.
- Prompt mempertahankan urutan sumber terbaru dan hanya menghapus teks identik dalam grup tim yang sama. Semua sumber asli tetap digunakan untuk fingerprint dan verifikasi bukti.
- Nama berawalan "Nama tim adalah" boleh dibersihkan jika nama hasilnya didukung sumber; kata temporal seperti "Saat" tidak boleh menjadi identitas. Lokasi dengan komentar tambahan dinormalisasi tanpa mengarang wilayah. Singkatan Kep. Riau dan Kep. Bangka Belitung serta kabupaten/kota terkait tidak boleh tertukar dengan provinsi lain.

## Bukti audit

Audit hash lokal: 132 PDF (2.097 halaman) dan 178 poster (310 dokumen), seluruh hash cocok. Dokumen akses terbatas, URL gagal, poster tak terbaca dan versi yang perlu review tetap masuk daftar tindak lanjut, bukan dianggap berhasil. Browser Chromium dan Firefox, pemeriksaan aksesibilitas, reflow desktop/mobile, kontrol filter, detail dan Atlas dijalankan pada rilis audit. Worker snapshot juga diuji dengan sandbox systemd yang setara dengan unit produksi. Pemeriksaan ulang profil tetap berjalan di latar; hitungannya dinamis dan harus dibaca dari healthz rilis aktif.

- Gerbang pengecualian prodi/klaster/fakultas/divisi: kutipan harus menyatakan larangan pendaftaran terhadap target yang tepat. "Selain sektor ...", "selain itu", opsi berkas bagi divisi lain dan daftar positif dalam tanda kurung setelah target pengecualian bukan larangan. Parser lokal, validator profil LLM, proyeksi publik, dan gate SQLite memakai pemeriksaan yang sama. Data lama tanpa bukti tidak boleh menjadi pengecualian; perubahan ini memvalidasi ulang cache saat build tanpa menghapus cache atau memanggil model ulang untuk seluruh tim.
