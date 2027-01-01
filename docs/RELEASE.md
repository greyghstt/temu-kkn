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

### Arsip Atlas di ponsel
Aturan `.record` dari arsip lama di `site.css` ikut mengenai baris arsip Atlas dan menambahkan awalan "S.d." pada layar kecil. Baris arsip Atlas kini memakai kelas terpisah `.atlasRecord`; tata letak sampai 600 px memakai kolom fleksibel, tanggal dan tenggat dapat membungkus, dan label status tidak memaksa lebar. `tests/browser/atlas.cjs` memeriksa posisi setiap sel, teks yang keluar dari sel, tumpang tindih, serta tidak adanya awalan buatan pada 12 lebar 320 sampai 1366 px.
Staging: 119 unit test (118 lulus, 1 dilewati); 1.781 halaman dan 1.732 tautan internal lulus dengan pola data privat nol. Chromium dan Firefox lulus `atlas.cjs`, `journey.cjs`, `next.cjs`, `controls.cjs`, dan `recruitment.cjs`; axe pada arsip Atlas 320 dan 390 tidak menemukan pelanggaran otomatis. `journey.cjs` disesuaikan dengan filter, perbandingan eksplisit 2 sampai 4 tim, dan agenda saat ini; `test.cjs` hanya diperbarui pemilih kelas arsipnya.

Rilis produksi 19.00 WIB: hash c5d20230085f09b4; 813 pengumuman, 188 kelompok, 15 dibuka, 15 kontak langsung, 1 akan dibuka, 1 info, 156 tutup; 175 terpetakan di 30 provinsi. Gate 1.782 halaman dan 1.733 tautan internal lulus, pola data privat nol; healthz dan beranda cocok byte dengan origin, aset publik memakai kelas arsip terpisah. Chromium dan Firefox lulus atlas, journey, next, controls, recruitment; header CSP, framing, referrer, permissions, dan cache benar, path privat 404.

### Verifikasi post baru dan divisi TI
Tiga post baru kanal (rekrutmen Maluku 19.16 WIB, perpanjangan Toba Nabasa 19.29 WIB, acara komunitas 19.42 WIB) diverifikasi ujung ke ujung: ingest run 375/376 menerima 3 revisi baru lalu dedup 97; analisis OpenCode selesai tanpa error; poster memakai arsip vision terverifikasi; guidebook bit.ly/4m21pqn sudah dianalisis 17 halaman; profil semantik tersimpan termasuk Toba Nabasa dan KKN · Maluku; konsolidasi 955 post, 956 revisi, 189 grup, 815 event; rilis web 815 pengumuman, 189 tim, 905 arsip detail. Rekonsiliasi WAHA 212 teks/288 baris cocok dan Baileys 609 teks/880 baris cocok, tanpa unmatched; kontak pribadi disamarkan dan gate privasi nol temuan. Tier review/archive tidak memicu alert baru; digest terjadwal 20.00 WIB tetap terkirim.
Pola peran Teknologi informasi tidak lagi mencocokkan kata Inggris "it" atau nama prodi; hanya akronim IT dalam konteks daftar peran atau frasa "informasi dan teknologi". Halaman arsip rttjogja dan Kelana Hara tidak lagi menampilkan divisi yang salah, sedangkan item dengan divisi IT eksplisit tetap terdeteksi. Unit 120 lulus (1 dilewati); staging 1.785 halaman dan 1.735 tautan, error nol; Chromium dan Firefox lulus next, atlas 12 lebar, journey.

Rilis produksi 21.26 WIB: hash 577a54fc60ef49b0; 815 pengumuman, 189 tim, 15 dibuka, 16 kontak langsung, 1 akan dibuka, 1 info, 156 tutup; 176 terpetakan di 30 provinsi. Gate 1.785 halaman dan 1.735 tautan internal lulus, error nol, pola data privat nol; healthz dan beranda cocok byte dengan origin, kontak pribadi tersamar, halaman arsip rttjogja dan Kelana Hara tidak lagi menampilkan divisi TI palsu. Chromium dan Firefox lulus next, atlas 12 lebar, journey.

Rilis produksi 21.42 WIB: hash 0190c1da7f74db69; 816 pengumuman, 189 tim, 906 arsip detail, 15 dibuka, 16 kontak langsung, 1 akan dibuka, 1 info, 156 tutup. Post baru ALOR CARITA (21.18 WIB, tenggat 30 Des 2026) otomatis masuk: alert dikirim satu kali tanpa kontak pribadi, poster terverifikasi vision, profil semantik tersimpan, tautan pendaftaran terbit sebagai formulir (bukan panduan), halaman detail menyamarkan kontak; 1.786 halaman dan 1.736 tautan lulus, pola data privat nol, browser lulus.

## Audit filter prodi, lokasi, dan Sikka Bersua - 31 Desember 2026

Rilis produksi `20261231-124122-88eba316e781e57d` (hash `88eba316e781e57d`) aktif 12.45 WIB; kode publik `e1b0627`. Audit 883 unggahan, 193 kelompok: 13 dibuka, 17 kontak langsung, 1 akan dibuka, 1 info, 161 tutup, 0 cek jadwal; 192 terpetakan di 30 provinsi dan 1 (Ekspedisi Togean) tetap belum terpetakan karena nama tim bukan bukti lokasi. Sikka Bersua mengikuti pengumuman terbaru 28 Desember 2026 sebagai kontak langsung tanpa tenggat di Nusa Tenggara Timur, bukan "Cek jadwal". Filter prodi tidak lagi memakai tim yang prodi/klasternya belum disebut, tidak diketahui, atau dikecualikan secara default. Gate 164 unit test (163 lulus, 1 dilewati), 26 assertion predikat filter, 1.821 halaman, 1.802 tautan, privasi 0 temuan; Chromium/Firefox dan axe lulus, healthz dan aset cocok byte lewat HTTPS, layanan web dan konsolidasi sukses. GitHub Actions run 52911210454 sukses.
Rebuild timer 12.57-13.00 WIB juga sukses dan mempromosikan `20261231-125623-9b087998ab0de128` (hash `9b087998ab0de128`) dengan hitungan identik; verifikasi HTTPS byte-for-byte terhadap healthz, data, history, provinces, JS, dan CSS lulus.

## Prioritas urutan filter prodi - 31 Desember 2026

Saat filter prodi aktif, urutan default kini memprioritaskan prodi spesifik (prodi wajib/diutamakan/disebut) di atas klaster/fakultas, lalu klaster spesifik terbuka, lalu terbuka untuk semua prodi/klaster; status dan tenggat menjadi pemecah seri. Pilihan urutan eksplisit tetap dihormati dan berlaku di Beranda serta Tersimpan. Kode publik `3d556e2`; rilis `20261231-171224-3febeada12a2b34d` (hash `3febeada12a2b34d`) terverifikasi HTTPS byte-for-byte dan browser Chromium/Firefox lulus.

## Tombol narahubung/CP - 31 Desember 2026

- `src/contacts.py` mengekstrak narahubung/CP eksplisit tim 2027 dan memvalidasi payload; `src/profile.py` merender bagian Narahubung dengan tombol WhatsApp; `tests/browser/publiccheck.py` hanya mengizinkan `data.json.contacts`, sedangkan `tests/browser/cohort.py` memeriksa jumlah/bentuk tombol dan ketiadaan kontak pada tim tanpa CP. Badan pengumuman tetap disamarkan dan nomor tidak ditampilkan di teks terlihat.
- Staging: 305 kontak pada 186 tim (301 nomor unik); 171 unit test (170 lulus, 1 dilewati); 1.836 halaman/1.819 tautan error nol; privasi 0 temuan; Chromium/Firefox termasuk axe dan `contacts.cjs` lulus. Produksi: rilis `20261231-204755-5ee5b713094d4e19` (hash `5ee5b713094d4e19`) terverifikasi HTTPS byte-for-byte, header benar, path privat 404, browser live lulus.
- Commit publik `58e2e5c` dan `3abaedf`; `./smoke.sh` lulus; GitHub Actions run `52975710119` dan `52977868040` sukses.
- Rebuild timer otomatis mempromosikan `20261231-210339-d0d2c17775c5da85` (hash `d0d2c17775c5da85`); gate, HTTPS byte-for-byte, audit privasi, dan `contacts.cjs` live lulus. Commit dokumen `06424b8`; Actions run `52978146057` sukses.

## Desain ulang tombol CP di baris aksi - 1 Januari 2027

- CP dipindahkan ke baris aksi bersama Daftar/Panduan asli/Simpan/Bagikan dengan garis pembatas, tanpa bagian terpisah, tanpa nama, dan tombol terpisah per klaster atau `Tim`/`Tim N`. `data.json.contacts` hanya `{role, wa}`.
- Staging 1.838 halaman/1.812 tautan error nol; 305 kontak/186 tim; unit 171 (170 lulus, 1 dilewati); privasi 0; seluruh browser Chromium/Firefox termasuk axe/contacts lulus. Produksi rilis `20270101-012404-d89ffcfbe6bb37e2` (hash `d89ffcfbe6bb37e2`): HTTPS byte-for-byte, header, path privat 404, audit 0 kebocoran, dan seluruh browser live lulus.
- Commit publik `c4842bb`; `./smoke.sh` lulus; GitHub Actions run `53016325080` sukses.

## CP rata kanan di baris aksi - 1 Januari 2027

- Grup CP didorong ke tepi kanan baris aksi dengan garis pembatas; test `contacts.cjs` memeriksa perataan kanan. Build `8fc18d0e718cd229` lulus gate; produksi `20270101-015232-0945ba41c9360af0` (hash `0945ba41c9360af0`) lolos HTTPS byte-for-byte, privasi, dan browser live Chromium/Firefox termasuk axe. Commit `9d24174`/publik `5594f45`; Actions run `53020340096` sukses.

## Keterangan CP terstruktur dan tata letak rapi - 1 Januari 2027

- Grup CP memakai caption terstruktur: `1 CP` (tombol `Chat`/klaster), `N CP` (tombol `CP 1..N`), `N CP per klaster` (label klaster), dan campuran (`Tim`/klaster). Pembungkus garis+CP rata kanan dan tetap satu blok saat membungkus.
- Staging `899f0cdd5a92a081`: statis 1.841 halaman/1.815 tautan; privasi 0; cohort memvalidasi semua caption/label/aria; 175 unit test; seluruh browser Chromium/Firefox termasuk `contacts.cjs` untuk semua layout lulus. Produksi `20270101-183956-3eddc1b9042ed9e3` (hash `3eddc1b9042ed9e3`) lulus HTTPS byte-for-byte, header, path privat 404, dan seluruh E2E live. Commit `9fcdd4e`/publik `b9e91f0`; CI `53133169243` sukses.

## Garis pembatas CP di tengah ruang - 1 Januari 2027

- Garis pembatas vertikal kini berada di tengah ruang antara tombol aksi kiri dan grup CP saat keduanya berbagi satu baris; saat CP turun baris (tablet/5 tombol) blok tetap rata kanan, dan mobile memakai garis horizontal. Test `contacts.cjs` memeriksa jarak kiri-kanan garis dan perilaku tablet 768/mobile.
- Staging `de4555df59c1ca94`: 1.841 halaman/1.815 tautan, privasi 0, cohort 186, 175 unit test, 8 suite browser Chromium/Firefox lulus. Produksi `20270101-190011-aff457eb8cea3127` (hash `aff457eb8cea3127`) lolos HTTPS byte-for-byte, header, path privat 404, audit 0 kebocoran, dan seluruh 8 suite live. Commit `f902d23`/publik `7d69a11`; CI `53135297580` sukses.
