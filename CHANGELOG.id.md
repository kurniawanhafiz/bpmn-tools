# Changelog

[English](CHANGELOG.md) | Bahasa Indonesia

Format mengikuti [Keep a Changelog](https://keepachangelog.com/). Versi mengikuti [SemVer](https://semver.org/) dengan tag pra-rilis.

## 0.1.0-alpha - 2026-11-17
Rilis publik pertama `bpmn-tools`, gabungan dari skill lama `create-bpmn` dan `bpm-bpmn-convert`.

### Ditambahkan
- **Membuat** diagram BPMN dari studi kasus (spec JSON -> `.bpm` / `.bpmn`) lengkap dengan validasi, layout otomatis, dan pratinjau PNG.
- **Mengedit / memvalidasi** `.bpm` / `.bpmn` yang sudah ada: `check.py` (validasi, pratinjau, `--dump-spec`, `--against ORIGINAL`) dan `bpm_edit.py`
  (edit yang menjaga layout, membandingkan geometri dengan file asal setelah setiap edit).
- **Mengonversi** `.bpm` <-> `.bpmn` tanpa mengubah layout (bounds, waypoint, dan label disalin). Data khusus Bizagi disimpan di
  `<bpmn:extensionElements>`, sehingga `.bpm -> .bpmn -> .bpm` menghasilkan `Diagram.xml` yang identik. Skill bertanya dulu soal representasi
  sub-process (collapsed drill-down atau expanded). `VERIFY` bawaan berjalan setelah setiap konversi.
- Konversi massal (file, folder, `.zip`, pilihan sub-process per file, `.zip` hasil opsional).
- Kamus zlib bersama untuk data tertanam (`.bpmn` sekitar 35% lebih kecil pada sampel).
- `bpm_repair.py`: memperbaiki file `.bpm` dari build pra-rilis (error Bizagi `There is an error in XML document (2, 2)`).
- Eksperimental, mati secara default: sidecar `--keep-source` / `--use-source` (belum terverifikasi di Bizagi).
- `scripts/selftest.py`: suite regresi untuk create, convert, edit, batch, sidecar, dan pengecekan format file.
- File repositori: README dan CHANGELOG dwibahasa (EN/ID), `LICENSE` MIT, `.gitignore`, `requirements.txt`, gambar pratinjau contoh.

### Diperbaiki (ditemukan dengan membuka file hasil di Bizagi Modeler dan membandingkannya dengan `.bpm` hasil ekspor Bizagi sendiri)
- `.bpm` terbuka di Bizagi: `ExtendedAttributeValues.xml` memakai `DiagramAttributeValues` / `ElementAttributeValues` untuk pool yang terlihat,
  aktivitas dan transisi tingkat atas; `BPSimData.xml` adalah shell skenario bpsim milik Bizagi.
- Id GUID: kedua writer (`create`, `convert`) mengganti setiap id non-GUID dengan GUID di semua tempat yang merujuknya; sub-process menjaga
  `ActivitySet/@Id == Activity/@Id`. `verify.py` dan sidecar memasangkan elemen lewat jenis/nama/bounds bila id berbeda.
- Routing tanpa panah yang bertumpuk: kandidat rute berbasis port, hanya rute valid yang dinilai, tumpang tindih dihukum juga antar panah yang
  berbagi node, persilangan antar panah tersebut lebih mahal, branch-and-bound menjaga waktu layout tetap rendah. Pada contoh: tumpang tindih
  3 -> 0 (klinik), 1 -> 0 (kasus KRS); persilangan 1 -> 0 (permintaan IT); persilangan klinik tetap (2).
- Label panah yang keluar dari gateway tidak lagi bertabrakan dengan nama gateway.
- `validate.py`: `overlap-flows` juga melaporkan panah yang berbagi node.

### Keterbatasan yang diketahui
- Belum diuji secara sistematis di dalam Bizagi / bpmn.io (baru tes struktural dan round-trip).
- Data object/store dan beberapa jenis event tidak ditulis ke `.bpm` (belum ada bentuk Bizagi yang terverifikasi).
- Tata letak paket `.bpm` dicek terhadap satu file hasil ekspor Bizagi; belum ada sampel buatan Bizagi di `tests/samples`.
