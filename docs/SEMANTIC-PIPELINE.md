# Alur informasi tim, Rev 30 Desember 2026

## Masalah dan keputusan

Arsip teks dan kutipan tidak sama dengan profil tim. Versi sebelumnya memilih heading sebagai nama, menggabungkan kutipan Profil tanpa struktur, serta menggabungkan tugas dan syarat divisi. Cakupan ekstraksi teknis tidak membuktikan kualitas informasi. Perbaikan ini memisahkan sumber, analisis dan tampilan.

## Alur operasional

1. Radar menerima pengumuman dari kanal yang sudah diizinkan, menyimpan revisi dan analisis awal. Tidak mengubah akses akun atau sesi monitoring.
2. Unduhan publik: klasifikasi tautan formulir/panduan, resolusi shortlink dengan validasi setiap redirect, normalisasi folder Drive mobile, verifikasi format dan hash PDF, deduplikasi file. Tautan yang perlu akses, 404, atau bukan PDF tetap dicatat; tidak melewati izin.
3. Arsip dokumen: teks native PDF jika layak, RapidOCR Latin PP-OCRv5 untuk gambar, halaman visual bermasalah di-review dengan DeepSeek High via OpenCode. Teks lama tetap tersimpan dalam revision table; database dan Markdown di luar webroot. Vision bukan pengganti pengunduhan atau OCR seluruh corpus.
4. Analisis identitas: GPT 6 Luna via VansRouter (ChatGPT plan, tanpa eskalasi berbayar) membaca pengumuman dan halaman relevan untuk nama, lokasi, dan jadwal. Identitas bukan sapaan/judul prodi; bukti harus cocok dengan sumber. Analisis profil lengkap memakai GPT 6 Luna dengan format JSON ringkas, dan DeepSeek High untuk retry/keluaran yang gagal pada gabungan pengumuman, konteks halaman, poster dan panduan, bukan kategori kutipan tercampur. Keluaran JSON berisi profil, tema, syarat umum, berkas, biaya, program, jadwal, ketentuan akademik, serta divisi dengan tugas dan syarat masing-masing.
5. Penyimpanan: satu rekaman per tim+fingerprint sumber pada SQLite privat `data/semantic-profiles/profiles.sqlite`, tabel `identities`, `profiles`, `retries`. Referensi dan kutipan hanya untuk validasi internal; webroot tidak memuat file tersebut. Fingerprint mengikuti revisi pesan dan perubahan bukti dokumen; hasil usang tidak digunakan. Cache awal JSON dimigrasikan bila fingerprint cocok. Kegagalan dijadwalkan ulang dengan jeda; tidak mewajibkan semua sumber punya nilai.
6. Build statis: baca hasil model yang cocok, gunakan fallback lokal terbatas (heading umum dan divisi yang jelas, bukan tumpukan kutipan mentah) selama proses model belum selesai. Jadwal efektif mengikuti tanggal pendaftaran; perpanjangan eksplisit yang sama menggantikan tenggat lama. Tanggal tanpa jam ditampilkan sebagai tanggal, status berlaku sampai akhir hari WIB. Tidak memakai tanggal wawancara sebagai tenggat. Tidak membuat nama tim atau status palsu.
7. Publikasi atomik melalui build, snapshot SQLite privat dan gate HTML, privasi, kohort/alias, integritas. Kalender, pencarian, Atlas, detail dan simpan lokal memakai sumber data yang sama. Hasil model tidak memblokir build; versi lama tetap tersedia jika gate gagal.

## Otomatisasi dan pemulihan

- `grey-kkn-semantic.service` menjalankan tahap identitas dan profil secara berkala, pekerja inferensi terbatas, bukan subagent. Batas jumlah per siklus untuk menjaga VPS stabil, bukan batas biaya harian. Retry tetap tersimpan di SQLite.
- `grey-kkn-vision-review.service` hanya memproses halaman visual terpilih yang telah diverifikasi hash-nya; konten asli tetap privat. Model tidak mendapatkan akses shell atau tools. Timeout terbatas dan retry.
- `grey-kkn-web.timer` tetap membangun situs atomik; jangan mengubah WAHA, X, Telegram, atau layanan selain yang terkait.
- Audit cakupan harus memisahkan jumlah dokumen, halaman terbaca, identitas valid, profil lengkap hasil inferensi, fallback lokal, data tidak diketahui, dan kegagalan. Jangan menyebut persentase selesai hanya berdasarkan jumlah OCR atau status service.

## QA/QC

Unit tests: nama palsu, quote binding, tanggal relatif yang memiliki konteks, extension, potongan divisi, privasi SQLite, folder Drive mobile, vision quality gate. Jalankan gates rilis dan Chromium/Firefox dengan viewport laptop 1366×768 dan mobile 390/320 px. Uji contoh Krida Kranggan pada sumber asli (nama, lokasi, pendaftaran 26–30 Desember, Sekretaris, DDD, Sponfunds, Medis, syarat umum terpisah). Pastikan tanggal tanpa jam tidak memiliki label jam tidak diketahui. Audit seluruh data, bukan satu halaman.

## Batasan

Ekstraksi bukan jaminan kebenaran seluruh isi sumber, model dapat menghilangkan rincian. Data yang tidak tersedia tidak ditebak. Pengumuman yang baru atau berubah memerlukan peninjauan ulang. Tautan privat memerlukan izin pemilik. Perbandingan model dilakukan dengan input yang sama; respons panjang Luna pernah tidak valid JSON, sehingga schema compact digunakan untuk profil dan schema ringkas untuk identitas, dengan DeepSeek High sebagai retry. DeepSeek High berhasil membaca gambar uji dan halaman panduan nyata. Kecepatan provider dapat berubah.

### Regresi produksi 30 Desember

Satu poster dapat terbaca sebagai satu baris berisi beberapa label dan tanggal. Parser sekarang memisahkan pasangan label–tanggal hanya jika seluruh tanggal terhitung dan jenis tahap berbeda. Uji regresi menggunakan jadwal Krida (pendaftaran 26–30 Desember, lolos berkas 2 Januari, wawancara 3–5 Januari, lolos final 6 Januari). Vision juga dapat keliru membaca judul singkat: halaman DDD Krida terbaca "10 DD" setelah review. Fallback bagian divisi menggunakan teks asli yang tersimpan dalam revisi sebagai bukti alternatif, bukan menerka nama divisi dari tugas. Rekaman model tetap dipertahankan. Dua regresi ditambahkan ke unit test.

### Konsolidasi lintas pengumuman

Tahap identitas tetap memakai grup awal supaya bukti identitas dan perubahan pengumuman tidak hilang. Tahap profil lengkap menggunakan hasil penggabungan nama tim, periode, provinsi dan sumber yang kompatibel; semua pengumuman dalam grup yang terkonfirmasi diberikan bersama ke model, terbaru dahulu. Cache profil gabungan memakai kunci `canonical:<id>` dan fingerprint seluruh sumber, terpisah dari cache identitas/profil awal. Jika profil gabungan belum tersedia, web tetap memakai hasil awal yang valid; jika sudah tersedia, web menggunakan hasil gabungan. Ini mengurangi analisis berulang dan menjaga riwayat perpanjangan pendaftaran.
### Pergantian model otomatis — 30 Desember 2026

RouterPlus (DeepSeek High) menjadi pilihan awal untuk identitas dan profil. Jika respons gagal, tidak memenuhi schema, atau tidak memiliki bukti yang diperlukan, kelompok tersebut masuk antrean retry dengan cooldown. Percobaan berikutnya menggunakan GPT-6 Luna High melalui VansRouter; jika gagal lagi, antrean dapat kembali ke DeepSeek. Hasil valid tidak diproses ulang selama fingerprint sumber tetap sama. Tidak ada eskalasi otomatis ke provider berbayar lain. Identitas dan profil menggunakan mekanisme fallback yang sama, dengan penyimpanan retry per kelompok. Jika pembacaan SQLite sumber terganggu sementara, worker mencoba ulang secara terbatas (1, 3, 7, 15, 30 detik), tanpa mengubah izin, mengunci sumber secara eksklusif atau melewati WAL.
Jika salah satu pengumuman tidak mencantumkan periode, formulir pendaftaran yang identik dan lokasi spesifik yang sama juga menjadi bukti penggabungan, setelah nama, tahun dan provinsi cocok. Semua periode yang sudah diketahui dalam satu kelompok harus kompatibel. Dua periode berbeda tetap terpisah. Kasus Lentera Samparaja (pengumuman 15 dan 21 Desember) menjadi regresi.

### Rekrutmen dan bukti jadwal
Gunakan panduan [klasifikasi rekrutmen dan rekonsiliasi](RECRUITMENT-INTENT.md). Status dan deduplikasi bersumber dari rekonsiliasi deterministik atas bukti yang telah diekstrak; hasil LLM bukan pengganti verifikasi tanggal atau identitas.

### Ketentuan akademik dan divisi
Nomor urutan hasil ekstraksi atau daftar biasa bukan peringkat prioritas. Simpan prioritas sebagai kategori, dengan urutan eksplisit tidak diasumsikan. Pisahkan program studi, klaster, dan fakultas dari kebutuhan divisi; pertahankan fakta divisi yang eksplisit walaupun profil akademik AI tersedia. Penyebutan prodi saja bukan bukti syarat. Tampilan pesan asli menghapus tanda bintang WhatsApp tanpa mengubah arsip sumber.

### Deduplikasi identitas (31 Desember 2026)

- Nama lengkap yang sama wajib muncul di sumber masing-masing sebelum menghubungkan pengumuman yang kehilangan lokasi atau periode. Batasi pada tahun yang sama dan jarak publikasi 60 hari.
- Cocokkan data dengan identitas yang lebih lengkap terlebih dahulu. Jangan gabungkan jika tahun, periode, provinsi, atau kabupaten yang diketahui bertentangan. Jika lebih dari satu kandidat masuk akal, pertahankan entri terpisah.
- Nama wilayah yang pendek memerlukan bukti tambahan: tautan rekrutmen yang sama dan kontak yang sama, atau pengumuman nyaris identik dengan kontak dan lokasi sama. Nama wilayah saja tidak cukup.
- Pertahankan semua ID pengumuman, pilih pengumuman terbaru sebagai entri utama, isi lokasi/periode yang hilang dari bukti sebelumnya secara terbatas, dan jangan menimpa status penutupan dengan tenggat lama. Profil gabungan diproses kembali melalui antrean yang sama.
- Regresi: Amerta Lincara vs Marga Amerta, Samosir, nama berbeda, periode/provinsi/kabupaten berbeda, kandidat ambigu, sumber tanpa nama, dan status terbaru. Tes dijalankan sebelum build dan rilis.

Antarmuka 31 Desember: filter biaya, bagian biaya, dan baris biaya dalam perbandingan dihapus. Berkas pendaftaran tetap tersedia. Fakta biaya dalam data terstruktur tetap disimpan agar tidak kehilangan informasi sumber; penghapusan dari UI bukan pernyataan bahwa KKN gratis.

### Luna High (31 Desember 2026)

DeepSeek tetap diutamakan untuk analisis teks; GPT-6 Luna melalui VansRouter menggunakan reasoning High untuk fallback dan tugas vision. Mode tersebut diteruskan ke provider ChatGPT Plan dan diverifikasi melalui uji teks serta gambar. Catatan model baru menyertakan `#high`; profil lama tetap valid dan diproses kembali hanya jika sumber berubah atau perlu koreksi. Tidak ada fallback otomatis ke provider berbayar lain.

### Bahasa profil dan normalisasi (31 Desember 2026)

Nama divisi adalah label, bukan kalimat; tugas dan syarat dikelompokkan di bawah label tersebut. Program kerja berisi bidang atau kegiatan spesifik, tanpa awalan kalimat yang berulang. `src/profile_copy.py` menormalkan teks saat validasi, proyeksi dan tampilan, termasuk cache lama; ref dan kutipan asli tetap. Hanya nama divisi yang sama setelah normalisasi ringan dapat digabung, tanpa menyatukan divisi berbeda berdasarkan kategori pencarian. Instruksi format diberikan kepada kedua model untuk permintaan baru. Perubahan format tidak membatalkan fingerprint sumber maupun memicu analisis ulang massal. Tes unit menggunakan fixture sintetis untuk pembungkus nama, deduplikasi, ketentuan negatif dan bukti yang tetap utuh.

### Audit filter dan provinsi (31 Desember 2026)

- Pilihan prodi menggunakan kecocokan yang didukung: prodi, fakultas atau klaster yang secara eksplisit dibutuhkan/diutamakan, atau penerimaan semua prodi/klaster. Prodi yang belum disebut, hanya disebut tanpa ketentuan, tidak diketahui, dan dikecualikan tidak ikut hasil default. Pilih ketentuan itu secara eksplisit di filter lanjutan. Filter "Hanya prodi yang disebut secara langsung" membatasi ke nama prodi dalam sumber. Kombinasi fakultas, jenjang dan klaster harus terpenuhi oleh program studi yang sama.
- Gunakan pengelompokan fakultas UGM untuk klaster. Program D4 Sekolah Vokasi tidak dipetakan ke klaster berdasarkan fakultas saja. Alias katalog harus cocok utuh; alias ambigu tidak menebak. Klaster/fakultas tidak ditulis sebagai syarat prodi spesifik.
- Validasi jenis target profil model sebelum ekspor. Nama prodi dalam kolom klaster dipulihkan hanya bila cocok dengan katalog dan kutipan sumber. Aturan yang jelas dalam pengumuman terkini tidak boleh hilang jika model memberi hasil parsial.
- Normalisasi nama tempat yang unik pada lokasi bersumber; tidak menganggap asal mahasiswa atau nama merek tim sebagai lokasi. Rujukan administratif: BPS, BMKG, dan peraturan pemerintah. Kepulauan Selayar (Sulawesi Selatan), Tana Lia (Kalimantan Utara), Maratua (Kalimantan Timur), Pulau Sumba (NTT), Bangka (Kepulauan Bangka Belitung), Mandeh (Sumatera Barat), Gunungwungkal (Jawa Tengah), Togean (Sulawesi Tengah; UU 32/2003). https://peraturan.go.id/files/UU0322003.pdf
- Rekrutmen tim pengusung dengan ajakan daftar dan kanal pendaftaran/kontak tanpa tenggat menjadi kontak langsung. Tanggal pelaksanaan KKN bukan tenggat pelamar; status penutupan yang jelas tetap diutamakan.
- Pencegahan regresi: tests/test_filter_quality.py, tests/filter_logic.cjs (wajib sebelum rilis), validasi target katalog pada tests/browser/cohort.py dan pengujian Chromium/Firefox pada tests/browser/filter_quality.cjs. Tidak memerlukan pemanggilan LLM tambahan untuk memperbaiki profil tersimpan karena validasi dijalankan kembali saat ekspor.
- Urutan hasil saat filter prodi aktif: prodi spesifik wajib, prodi spesifik diutamakan, prodi disebut, klaster/fakultas wajib, klaster/fakultas diutamakan, klaster spesifik terbuka, lalu terbuka untuk semua prodi/klaster; status dan tenggat menjadi pemecah seri. Pilihan urutan eksplisit (tenggat, terbaru, nama) tetap dihormati.

### Kontak narahubung (31 Desember 2026)

- `src/contacts.py` adalah modul sempit tanpa model/LLM. Ia hanya mengekstrak nomor yang berada di dekat label eksplisit narahubung/contact person/CP/hubungi/WhatsApp/WA pada pengumuman tim `year == 2027`. Nomor `08...`/`+62...` dinormalisasi ke `628...`, peran klaster dibatasi, duplikat dibuang, maksimal enam entri per tim; nama yang terbaca tetap internal dan tidak diekspor.
- `project()` menyimpan hasilnya di field terstruktur `contacts` dan tetap menjalankan `scrub` pada `body`; `_contacts` internal tetap dipakai untuk heuristik pengelompokan. `semantic.merge_groups` dapat mengambil kontak dari pengumuman sebelumnya hanya bila pengumuman terbaru tidak punya kontak dan bukan `closing`/`cancellation`.
- `build_site.py` memvalidasi ulang dengan `public_contacts()` menjadi `{role, wa}` tanpa nama sebelum menulis `data.json`. `profile.py` merender pembungkus `cp-wrap` (garis + tombol `https://wa.me/<62...>`) rata kanan di baris aksi hanya pada halaman detail tim 2027; `site.js` menandai baris bersama (`is-cp-row`) agar garis pembatas berada di tengah ruang antara tombol aksi kiri dan grup CP, sementara baris yang membungkus tetap rata kanan. Keterangan terstruktur: `1 CP`/`Chat`, `N CP` dengan `CP 1..N`, `N CP per klaster` dengan label klaster, atau campuran `Tim`/klaster; badan teks dan halaman non-2027 tidak menampilkan kontak.
- Gate: `tests/test_contacts.py`, allowlist CP di `tests/browser/publiccheck.py`, validasi bentuk/jumlah/tombol di `tests/browser/cohort.py`, dan E2E Chromium/Firefox `tests/browser/contacts.cjs`. Audit staging 31 Desember 2026: 0 nomor CP di teks terlihat, 0 tautan WA di luar tombol CP, dan 0 kebocoran pada halaman non-2027.
