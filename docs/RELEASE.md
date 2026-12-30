## Pembaruan produksi — 30 Desember 2026, 14.12 WIB

- Rilis `000ee6440793a98f` dipublikasi atomik setelah gate privasi, link, cohort dan integritas lulus. HTTPS dan healthz cocok; 809 pengumuman, 204 grup publik tahun 2027, 13 terbuka, 138 tutup, 53 cek jadwal. 181 grup terpetakan ke 30 provinsi. 29 grup memakai profil model, 166 identitas model, 9 fallback lokal; 22 nama belum pasti. Angka adalah snapshot, bukan seluruh tim resmi maupun cakupan seluruh sejarah saluran.
- Pemeriksaan rilis: 1.760 HTML, 1.655 tautan terperiksa, tidak ada error; deteksi pola telepon/email/WA/path privat nol. SQLite konsolidasi `quick_check=ok`; 16 rekonsiliasi tercatat. Tes browser Chromium dan Firefox (1366, 390, 320) lulus; Krida accordion DDD dan tidak ada overflow pada ketiga ukuran setelah koreksi.
- Krida Kranggan: 26–30 Desember 2026, pengumuman berkas 2 Januari, wawancara 3–5 Januari, hasil 6 Januari 2027; Sekretaris, Sponfunds, DDD, Medis dipisahkan. Toba Nabasa memakai perpanjangan 31 Desember tanpa jam buatan. Semua judul salah pada sampel tangkapan layar tidak muncul pada indeks publik.
- Arsip: 131 PDF (2.078 halaman), 177 poster; seluruh halaman diindeks, bukan berarti seluruhnya telah ditinjau vision atau dianalisis model. Dokumen yang meminta akses atau gagal diunduh tetap dicatat; tidak menerobos izin. Queue model dan review visual aktif, proses inkremental masih berjalan.
- Unit web 91 tes: 90 lulus, 1 skip; Radar 123: 122 lulus, 1 skip. Uji grup pada snapshot: 278 grup awal menjadi 250 grup setelah identitas (semua tahun), 25 grup gabungan; fingerprint worker dan web identik. Uji nyata Luna untuk gabungan 3 pengumuman Toba Nabasa diterima, 7 syarat, 5 berkas, 5 divisi, 4 jadwal, termasuk perpanjangan yang sesuai sumber.
- Model: Luna melalui VansRouter untuk identitas dan profil terstruktur; DeepSeek High via RouterPlus untuk retry dan peninjauan visual. Beberapa respons Luna tidak valid JSON dan masuk queue retry; tidak dipublikasikan sebagai fakta. Tidak ada subagent. Timer web, semantic dan vision aktif. Sumber mentah dan kredensial tidak masuk repo publik. 
## Perbaikan jadwal dan kartu — 30 Desember 2026

- Status berdasarkan jadwal pendaftaran terbaru yang memiliki bukti, termasuk perpanjangan; wawancara dan hasil seleksi bukan tenggat pendaftaran. Pendaftaran lampau atau tahap seleksi yang sudah lewat dapat menetapkan status tutup tanpa mengarang tanggal. Pengumuman pembukaan mendatang yang jelas dapat berstatus akan dibuka tanpa tanggal. Konflik yang masih berdampak pada status dan informasi yang betul-betul kurang tetap ditandai Cek jadwal.
- Kalender menyembunyikan tenggat lama bila sudah ada tenggat revisi yang berlaku; jam tanpa informasi khusus tidak ditampilkan sebagai keterangan tambahan. Kartu menampilkan lokasi, status, tenggat dan kecocokan prodi/klaster secara terpisah, dengan satu label per jenis syarat. Tombol kalender dan tautan sumber dirapikan.
- Staging: 807 pengumuman, 202 grup tahun 2027, 13 dibuka, 1 akan dibuka, 152 tutup, 36 cek jadwal (sebelumnya 50 pada pembandingan ID yang sama). QA 1.778 halaman dan 1.708 tautan lulus; temuan pola data privat nol. Chromium dan Firefox lulus alur filter, tersimpan, kalender, atlas, alias dan responsivitas.
- Unit test: 103 dijalankan, 102 lulus, satu dilewati. Tes mencakup perubahan waktu, prioritas perpanjangan, provider fallback dan retry pembacaan database. Angka staging bukan angka produksi terkini.
Rilis produksi 17.07 WIB: hash 92c70b4f7b95f70b; 810 pengumuman, 202 kelompok, 198 profil hasil model, 14 dibuka, 1 akan dibuka, 153 tutup, 34 cek jadwal. Dibandingkan rilis sebelumnya, 18 kelompok keluar dari cek jadwal: 16 tutup, 1 dibuka, 1 akan dibuka. Hasil 1.785 halaman, 1.718 tautan, pola data privat nol, integritas lulus; data.json publik identik dengan hasil lokal, lima halaman utama HTTP 200. Cek lintas rilis juga menemukan duplikat Lentera Samparaja karena satu pengumuman tanpa periode; perbaikan konfirmasi formulir dan lokasi ditambahkan, beserta uji yang mencegah penggabungan periode berbeda.

### Gate rekrutmen
Jalankan fixture `test_recruitment_intent.py` dan `tests/browser/recruitment.cjs` terhadap rilis staging, bersama suite browser dan gate rilis yang sudah ada. Pastikan identitas, tanggal, status, dan alias konsisten. Lihat [aturan rekonsiliasi](RECRUITMENT-INTENT.md).

### Penyempurnaan tampilan
Atlas menghitung kebutuhan klaster/divisi dari aturan eksplisit, prodi yang diutamakan dari aturan prodi, dan daftar tenggat terdekat dari rekrutmen terbuka. Tab pengumuman tim hanya tampil saat filter lama dipilih. Verifikasi dengan `test_minor_polish.py`, pengujian browser Atlas/rekrutmen, dan gate markup pesan asli.

### Atlas ringkas
Sesuai evaluasi pengguna, Atlas hanya menampilkan tiga angka utama (jumlah tim, rekrutmen dibuka, provinsi), peta, daftar provinsi, periode, tenggat terdekat, dan arsip. Panel statistik status, klaster, prodi, dan divisi ditiadakan karena mengulang atau kurang relevan. Filter status dan data akademik di direktori tetap tersedia. QA browser memastikan panel lama tidak ada, tiga metrik tetap sejajar pada desktop/mobile, dan filter kontak langsung tetap berfungsi.

### Judul tab dan tanda baca
Judul tab beranda cukup Temu KKN; halaman lain mempertahankan nama halaman dan merek. Teks antarmuka tidak menggunakan em dash. Teks pengumuman asli dan aturan ekstraksi tetap utuh.
