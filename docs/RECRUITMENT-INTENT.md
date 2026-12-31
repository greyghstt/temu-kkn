# Klasifikasi rekrutmen dan rekonsiliasi — 2026-12-30

## Tujuan
Status menjawab apakah mahasiswa dapat mendaftar, harus menghubungi tim, atau hanya membaca informasi. Pengumuman bukan identitas tim. Jangan menganggap jumlah pesan sebagai jumlah tim.

| Status | Bukti |
|---|---|
| Dibuka | Rentang pendaftaran atau tenggat yang masih berlaku. |
| Kontak langsung | Ajakan melengkapi/membentuk tim, rekrutmen terbatas atau arahan menghubungi CP tanpa jadwal terverifikasi. Bukan jaminan masih tersedia. |
| Segera dibuka | Ajakan eksplisit menantikan pendaftaran yang akan dibuka (bukan teaser umum). |
| Info tim | Teaser umum tanpa bukti pendaftaran. |
| Ditutup | Tenggat lewat atau penutupan/hasil seleksi eksplisit. |
| Cek jadwal | Bukti jadwal belum cukup atau bertentangan; jangan menebak. |

Tanggal tanpa jam berlaku sampai akhir tanggal setempat; UI tidak perlu menampilkan jam yang tidak disebutkan. Pengumuman "hari terakhir" yang bertanggal dan jelas terkait pendaftaran dapat menggunakan tanggal publikasi. Perpanjangan bertanggal valid mengalahkan tenggat sebelumnya; tanggal tahun yang bertentangan tidak boleh ditebak, tetapi last call dan jadwal seleksi yang telah selesai dapat mendukung status ditutup.

## Pengolahan sumber dan identitas
- Simpan pesan, poster dan panduan asli secara privat. Ikuti shortlink yang diizinkan; format berkas yang secara eksplisit merupakan panduan bukan formulir respons.
- Fakta jadwal dari poster dan guidebook dipakai bersama pengumuman. Jika model melewatkan lini masa di panduan, cari baris jadwal pada arsip Markdown vision yang terikat ke satu digest PDF; periksa tanggal, konflik dan waktu sebelum menerima. Jangan campur varian PDF.
- Bukti poster yang diberikan secara manual hanya diterima dengan hash file dan hash isi pesan yang cocok, serta tautan yang benar. Ledger privat tidak dipublikasikan.
- Gabungkan teaser dan pengumuman berikutnya hanya dengan identitas kuat (nama/akun tim, periode dan lokasi yang kompatibel); gabungkan ajakan langsung yang sangat mirip berdasarkan lokasi dan kontak yang sama. Identitas kontak di-hash privat untuk pengelompokan dan tidak dimasukkan ke data publik; narahubung/CP eksplisit tim 2027 hanya dapat tampil sebagai tombol WhatsApp terstruktur di baris aksi tanpa nama/nomor di teks. Pertahankan histori dan alias URL lama.
- Teaser umum terbaru tidak boleh menghapus jadwal rekrutmen yang telah tersedia. Rekrutmen baru eksplisit dapat memulai siklus baru.
- Tidak mengubah sumber WhatsApp atau mengaktifkan pemantauan yang dijeda.

## QA sebelum rilis
- Fixture: teaser vs jadwal, direct vs closed, hari terakhir, tahun kontradiktif, tenggat lintas tahun, bukti hash, arsip guidebook yang terlewat, varian PDF ambigu dan penggabungan yang tidak sah.
- Gate: database snapshot integritas, kecocokan data dan histori, allowlist publik, tautan internal dan aksesibilitas dasar.
- Browser: status, filter, kalender, simpan, Atlas, alias serta overflow di 320/390/1366 px. Rilis atomik dan rollback ke symlink sebelumnya bila gate gagal.
- Dataset uji awal: 811 pengumuman, 190 tim/kelompok, 34 entri Cek jadwal sebelumnya terklasifikasi; angka merupakan snapshot, bukan janji semua sumber akan selalu lengkap.

### Penyempurnaan 30 Desember 2026
- Nama tim yang sama dengan lokasi rinci identik (termasuk singkatan kec./kab./prov.), tahun sama, dan pengumuman rekrutmen sesudah teaser dalam 60 hari dapat digabung meskipun teaser tidak mencantumkan periode. Periode yang bertentangan atau lokasi yang hanya setingkat provinsi tidak cukup.
- "Akan dibuka" berarti tim pernah secara eksplisit mengumumkan rencana pendaftaran; bukan jaminan tanggal atau bahwa pendaftaran masih belum berlangsung. Tampilkan tanggal sumber jika jadwal belum diumumkan. Teaser umum tetap ada di Semua dan Arsip; URL filter lama tetap berfungsi.
