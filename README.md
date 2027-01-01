# Temu KKN

Direktori independen untuk mencari dan membandingkan tim KKN-PPM UGM 2027. [Situs](https://kkn.greyghst.my.id/) · [Atlas](https://kkn.greyghst.my.id/statistik/) · [Agenda](https://kkn.greyghst.my.id/tenggat/)

Pilih program studi, cek perbedaan syarat wajib dan prioritas, lalu periksa sumber tim. Tenggat yang tidak pasti tetap ditandai dan tidak diekspor sebagai tanggal kalender pasti. Atlas menampilkan sebaran tim, periode KKN, peta provinsi, tenggat terdekat, dan arsip pengumuman. Catatan, pilihan dan progres ada di peramban pengguna. Kanal merupakan sumber pengumuman dan tidak mewakili seluruh kegiatan UGM.

## Coba lokal

Linux, Python 3.12, SQLite FTS5, bash. Dari checkout bersih, jalankan `./smoke.sh` untuk uji offline. Dua uji opsional memerlukan snapshot katalog dan OCR lokal. Untuk membuka demo sintetis dari root repo gunakan

```sh
mkdir -p out
(cd engine && python3 -m radar --db ../out/test.sqlite import fixtures/sample.jsonl --fixture && python3 -m radar --db ../out/test.sqlite analyze)
python3 src/build_site.py --db out/test.sqlite --out out/demo
python3 -m http.server --bind 127.0.0.1 --directory out/demo 8090
```

Buka [semua status](http://127.0.0.1:8090/?status=all). Contoh memakai tenggat historis. Jangan arahkan server ke root repositori.

## Struktur

- `src/` membangun direktori statis, halaman tim, kalender, alias dan agregat. `assets/` berisi JS, CSS, peta dan katalog. Lihat [katalog](docs/KATALOG.md) dan lisensi pihak ketiga di `assets/legal/`.
- `engine/radar/` menangani masukan, versi SQLite, klasifikasi dan adapter. Konfigurasi contoh menonaktifkan akses langsung dan pengiriman. Kredensial, dokumen asli dan database produksi sengaja tidak didistribusikan.
- `engine/deploy/` menangani unduhan terbatas, ekstraksi, transkrip dan konsolidasi. Nama lama guide_hermes dan kolom hermes dipertahankan untuk kompatibilitas. Inferensi baru melalui OpenCode. [Operasi dan batas](docs/OPERATIONS.md).
- `tests/browser/` menguji situs dengan dataset lengkap. Pasang Playwright, @axe-core/playwright, Chromium dan Firefox pada lingkungan QA dan tunjuk KKN_MODULES ke direktori absolut node_modules. Skrip test.cjs, atlas.cjs dan journey.cjs menerima URL staging sebagai argumen pertama. Sampel dua tim hanya untuk smoke test.

Gunakan sumber yang diizinkan. Pastikan detail pendaftaran pada tim bersangkutan. Jangan lampirkan pesan, tangkapan layar berisi kontak, cookie, database atau kunci dalam laporan masalah.

## Data dan QA

Direktori 2027 menyediakan pencarian dan filter prodi/fakultas, profil, atlas, agenda acara dengan ekspor kalender opsional, serta shortlist lokal dengan catatan, checklist dan perbandingan. Tombol narahubung WhatsApp hanya tampil di baris aksi untuk tim 2027 yang mencantumkan CP eksplisit di pengumuman publik, rata kanan, dengan keterangan terstruktur (1 CP, N CP, N CP per klaster, atau campuran) tanpa nama; nomor tidak ditampilkan di teks dan badan pengumuman tetap disamarkan. Pipeline menggunakan snapshot domain privat tervalidasi; rekaman mentah tidak menjadi indeks publik. Pipeline shift-left membaca PDF dan gambar secara lokal, menggunakan vision bila diperlukan, lalu mengonsolidasi informasi seluruh sumber per tim dengan LLM. Cakupan lokal dan AI dibedakan; kutipan harus cocok dengan sumber dan tanggal yang tidak pasti tetap ditandai.

Jalankan `./smoke.sh` untuk unit test dan build sintetis. Untuk uji browser, sediakan Playwright melalui `KKN_MODULES` dan jalankan `tests/browser/run.sh <site>`. Data fixture tidak menggambarkan data produksi.

### Konsolidasi identitas dan profil

Pengumuman dan dokumen diarsipkan sebagai sumber, lalu dianalisis menjadi profil terstruktur sebelum web dibuat. Lihat [alur konsolidasi](docs/SEMANTIC-PIPELINE.md), termasuk validasi sumber, jadwal perpanjangan, penyimpanan privat, review vision, dan retry model.

Pipeline data: [docs/PIPELINE.md](docs/PIPELINE.md).
