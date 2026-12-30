# Operasi

## Alur privat

Jalankan modul engine dari direktori engine. Batasi izin berkas dengan umask 077. Impor hanya dari kanal yang diizinkan. Simpan konfigurasi lokal di luar Git. Pastikan pengiriman dan akses langsung tetap mati di lingkungan uji.

1. Radar menyimpan identitas sumber dan revisi, lalu menganalisis revisi terkini. Jalankan pengumpulan bertahap dengan satu penulis. Periksa cakupan dengan python3 -m deploy.reconcile_channel. Ketiadaan teks pada pesan media tidak membuktikan kecocokan.
2. Gunakan python3 -IB deploy/guidebooks.py --limit 12 --seconds 315 --ocr 0. Pembatasan batch melindungi layanan bersama. Jangan melonggarkan pemeriksaan redirect, host, ukuran, jenis file atau hash. Akses privat dan folder ambigu memerlukan verifikasi pemilik.
3. Periksa poster dengan python3 -m deploy.posters. Jalankan python3 -m deploy.native_index sebelum .ocr/bin/python -m deploy.vision_archive. Versi Linux dengan Landlock ABI 3+, libseccomp2, curl, poppler-utils dan mupdf-tools diperlukan. Isolasi parser tanpa jaringan. Simpan data/vision dan data/guidebooks di luar root HTTP. Periksa python3 -m deploy.vision_status. Tinjau setiap review/unreadable secara manual.
4. Siapkan OpenCode CLI dengan provider routerplus di konfigurasi pengguna layanan, model deepseek-flash-1214 dan effort max. Gunakan hanya setelah memeriksa kebijakan pemrosesan data. Jalankan python3 -m deploy.guide_hermes lalu python3 -m deploy.poster_evidence. Perlakukan teks sebagai masukan tidak tepercaya. Validasi kutipan dengan halaman asal dan cegah instruksi dokumen mengakses alat.
5. Setelah build sukses, jalankan python3 -m deploy.consolidate --root "$PWD" --web /srv/temu-kkn/current. Konsolidasi adalah turunan privat. Periksa foreign_key_check, quick_check, bukti, jumlah kelompok dan alias. Jangan mengganti radar.sqlite dengan consolidated.sqlite.

## Dependensi media terpisah

Dari engine, gunakan dua venv untuk mengisolasi dependensi Pillow dan ONNX. OCR memakai RapidOCR lokal. Transkrip lama dipertahankan bersama asalnya.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-media.txt
python3 -m venv .ocr
.ocr/bin/pip install -r requirements-ocr.txt
curl -fL --proto '=https' --proto-redir '=https' -o .ocr/latin.tmp https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx
echo "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a  .ocr/latin.tmp" | sha256sum -c - && mv .ocr/latin.tmp .ocr/latin.onnx
OCR_LIVE=1 .ocr/bin/python -m unittest discover -s tests
```

## Rilis

Dari root repo jalankan PROJECT="$PWD" BASE=/srv/temu-kkn DB=/path/to/approved/radar.sqlite bash deploy/release.sh dengan direktori khusus rilis dan database yang disetujui. Sesuaikan domain contoh pada kode/config untuk instalasi sendiri. Pemeriksaan integritas dan privasi menahan promosi jika gagal. Simpan nama rilis sebelumnya dan uji BASE=/srv/temu-kkn bash deploy/rollback.sh NAMA_RILIS di staging. Pertahankan versi aplikasi yang sesuai saat rollback. Sesuaikan contoh nginx dan uji nginx -t. Batasi origin ke loopback, gunakan proxy TLS, cache aset dan mitigasi DDoS di edge sesuai kapasitas. Pantau error, waktu pembaruan, antrean model, disk, pemulihan cadangan dan kedaluwarsa sumber. Jangan jalankan beban serangan di produksi.

[Rujukan OCR](https://github.com/RapidAI/RapidOCR) · [Izin OpenCode](https://opencode.ai/docs/permissions/) · [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) · [Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html)

## Versi panduan

Ikuti hanya subfolder berlabel panduan dan tautan PDF publik dalam batas redirect. Beberapa versi dengan hash berbeda tetap berstatus version-review dan disimpan sebagai varian. Jangan menetapkan salah satunya sebagai sumber syarat tim tanpa verifikasi. Bukti yang mengandung kontak harus disaring lagi pada proyeksi publik. Tinjau daftar kegagalan akses tanpa mencoba kredensial lain.

## Pemeriksaan berkala

Dari engine, jalankan `python3 -m deploy.audit_documents --hash` sesudah antrean selesai. Kode keluar nonnol menandakan masalah integritas atau pekerjaan tersisa. Kolom review mencatat tautan tanpa akses, versi ambigu dan gambar tanpa teks yang terbaca. Kolom checked mencakup hasil kosong yang sah. Jumlah checked tidak menjamin kelengkapan isi atau ketepatan semantik.

CI hanya memakai fixture sintetis. Ia tidak memakai rahasia, mengirim notifikasi, mengambil panduan atau mempromosikan rilis produksi.

## Snapshot domain dan analisis dokumen

Build kini menghasilkan snapshot SQLite privat mode 0600 di luar webroot, dengan pemeriksaan foreign key dan quick_check sebelum promosi. Mesin bukti PDF/poster schema 3 memproses semua bagian halaman terbaca secara resumable, memeriksa kutipan terhadap sumber, dan tidak menghapus fakta lama sampai hasil baru lengkap. Tautan multiversi memerlukan review; hanya fakta bersama dipublikasikan. Jangan taruh SQLite, hasil OCR, arsip aktual, atau rahasia dalam repositori.

## Shift-left document processing

The tool-free `engine/deploy/document_pipeline.py` uses digest-bound local evidence and bounded AI batches via the configured OpenCode provider. Local and AI coverage are separate. Keep cache private; use the source-hash and quotation validation before publishing. The consolidated database schema 2 adds document_processing and schedule_events. Never treat a partial model result as complete, bypass provider cooldown, or publish raw source archives.

### UI regression tests

The program picker uses the public program catalog and supports name, abbreviation,
faculty, and degree search. Native selects have a richer picker in supported
browsers and retain the system picker otherwise. Set `KKN_MODULES` to a directory
with Playwright and @axe-core/playwright and run `node tests/browser/controls.cjs <origin>`
against a served test build. No private data is needed.
