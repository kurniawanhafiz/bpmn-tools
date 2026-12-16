# Changelog

[English](CHANGELOG.en.md) | Bahasa Indonesia

Format mengikuti [Keep a Changelog](https://keepachangelog.com/). Versi mengikuti [SemVer](https://semver.org/) dengan tag pra-rilis.

## 0.4.0-alpha - 2026-11-29
Rilis penyederhanaan konversi dan penamaan berkas.

### Dibuang (atas permintaan)
- Konversi `.bpmn` -> `.bpm`; `convert.py` kini hanya `.bpm` -> `.bpmn` dan menolak arah sebaliknya dengan exit 2.
- Penyematan data Bizagi di `.bpmn` (`--no-embed` tidak ada lagi karena `.bpmn` selalu polos), sidecar eksperimental (`--keep-source` / `--use-source`), `bpmnlib/sidecar.py`, `bpmnlib/zdict.py`, `make_zdict.py`, peringatan pita pool, dan uji bolak-balik.
- `bpm_io.py` konversi tinggal pembaca (788 -> sekitar 180 baris); `.bpmn` hasil konversi tidak lagi memuat namespace `bizagi`. Batch hanya memproses `.bpm`.

### Diubah
- Nama berkas `build.py`: `BPM (Bizagi) - [judul].bpm`, `BPMN (all) - [judul].bpmn`, `Pratinjau - [judul].png`; karakter terlarang di judul diganti `-`, spasi dipertahankan.
- Hasil konversi bernama `BPMN (all) - [judul].bpmn`; judul = nama sumber tanpa awalan `BPM (Bizagi) - ` (batch menerapkannya otomatis).
- `SKILL.md`, `references/`, dan kedua README disesuaikan; `selftest.py` diperbarui (uji nama berkas, `.bpmn` -> `.bpm` ditolak, batch hanya `.bpm`).

## 0.3.0-alpha - 2026-11-29
Rilis hemat token. Tidak ada fitur yang dibuang; perilaku, format berkas, dan kode exit tidak berubah.

### Diubah
- `SKILL.md` diringkas dari 15,4 KB (142 baris) menjadi sekitar 8 KB (79 baris); `description` dipendekkan dari 1.065 menjadi sekitar 560 karakter dengan pemicu yang sama.
- Alur A/B/C tetap lengkap di `SKILL.md`. Tabel skrip dan flag, penjelasan bolak-balik, tabel fitur konversi, sidecar eksperimental, dan batas yang diketahui dipindah ke
  `references/skrip-dan-batas.md` (baru), dibaca hanya bila diperlukan.
- `build.py` dan `check.py`: butir INFO diringkas per kode (perpotongan panah tetap dirinci) dan butir yang sama tidak dicetak ulang untuk format kedua; flag baru `--verbose` merincinya.
  `validate.format_report` menerima `verbose` dan `seen`. ERROR dan WARN tetap lengkap.

## 0.2.0-alpha - 2026-11-29
Rilis bahasa: seluruh skill kini berbahasa Indonesia. Tidak ada perubahan perilaku, logika, format berkas, maupun kode exit.

### Diubah
- `SKILL.md` (termasuk `description`) dan kelima file di `references/` ditulis ulang dalam bahasa Indonesia; nomor bagian dan isi teknisnya tetap.
- Semua skrip Python: komentar, docstring, teks `--help`, dan kalimat pesan (NOTE, WARN, laporan validator, ringkasan, selisih `verify.py`, keluaran `--inspect`) berbahasa Indonesia.
- Kata kunci yang dipakai untuk saling mengenali tetap Inggris: `NOTE:`, `WARN:`, `ERROR`, `INFO`, `VERIFY:`, `GEOMETRY: untouched`, `CHANGED`, `ASK`, `ASK_USER`, `DECISION`, kode validator (mis. `overlap-flows`), nama flag CLI, dan nilai `collapsed` / `expanded`.
- `selftest.py`: label uji berbahasa Indonesia; pencocokan keluaran disesuaikan (`tidak ada yang perlu diubah`, `saling bertumpuk`).
- Beberapa label keluaran berganti: `written:` -> `ditulis:`, `preview:` -> `pratinjau:`, `SUMMARY` -> `RINGKASAN`.

### Catatan
- Pembanding AST terhadap v0.1.0-alpha: struktur kode semua skrip identik (hanya string dan komentar yang berbeda). `selftest.py` lulus semua.
- `README.md` dan `README.id.md` hanya dinaikkan nomor versinya; `CHANGELOG.md` mencatat rilis ini dalam bahasa Inggris.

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
