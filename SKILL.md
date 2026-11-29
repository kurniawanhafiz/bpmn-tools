---
name: bpmn-tools
description: Membuat, menyunting, memvalidasi, dan mengonversi diagram BPMN untuk Bizagi Modeler (.bpm) dan BPMN 2.0 standar (.bpmn; bpmn.io, Camunda). Dari soal studi kasus (teks/PDF), berkas yang sudah ada, atau konversi .bpm ke .bpmn tanpa mengubah diagram (satu arah). Pakai saat pengguna meminta menggambar/membuat/memperbaiki/memeriksa/mengonversi BPMN atau "alur proses bisnis", menyebut Bizagi, .bpm, .bpmn, swimlane, pool/lane, jenis task, boundary/link event, atau mengunggah .bpm/.bpmn atau PDF studi kasus proses bisnis, walau tidak menyebut format atau "skill".
metadata:
  version: "0.4.0-alpha"
---

# bpmn-tools (v0.4.0-alpha)

Target: Bizagi (`.bpm`) dan BPMN 2.0 (`.bpmn`). draw.io bukan target. Balas dalam bahasa dan nada pengguna (biasanya Indonesia santai: gua/lu, ikuti).
Python 3 + `lxml` (+ `matplotlib`). `scripts/create/` dan `scripts/convert/` punya `bpmnlib` masing-masing: jalankan sebagai proses terpisah, jangan impor keduanya sekaligus.
Daftar skrip/flag, detail konversi, dan batas skill: `references/skrip-dan-batas.md` (baca bila perlu).

## Pilih alur
| Pengguna ingin | Alur | Layout |
|---|---|---|
| diagram baru dari soal | **A. Buat** | dihitung builder |
| periksa/perbaiki/ganti tipe/ganti nama/susun ulang berkas | **B. Sunting** | suntingan kecil menjaganya; build ulang menghitung ulang (sampaikan) |
| `.bpm` jadi `.bpmn`, satu atau banyak berkas (arah sebaliknya tidak didukung) | **C. Konversi** | tidak disentuh |
| `.bpm` hasil suntingan juga sebagai `.bpmn` | **B, lalu C** | jangan build ulang hanya untuk ganti format |
| diagram baru di dua format | **A** `--formats bpm,bpmn` | satu layout, tanpa konversi |

## Prioritas aturan (A dan B)
Prompt pengguna > soal > modul kuliah (`references/bpmn-rules.md`) > default skill. Konflik nyata: beri tahu dan tanya, jangan memilih diam-diam.
Default yang sudah disetujui (matikan hanya bila diminta): **tepat 1 Start dan 1 End**; **OR join setelah cabang boundary non-interrupting**;
**link event hanya bila soal menyebut konektor, di dalam SATU pool**; message flow hanya bila ada pertukaran pesan dengan pool lain; **nama task = kata kerja + objek**.

## Alur A - buat dari nol
1. **Format:** `.bpm` bila Bizagi, `.bpmn` bila bpmn.io/Camunda, keduanya bila diminta; belum jelas -> **tanya dulu**.
2. **Baca soal** (PDF/teks asli, bukan ingatan kasus lain) dengan daftar ekstraksi `references/bpmn-rules.md` bagian 1.
3. **Putuskan dan tanya.** Pilih tipe task + alasan satu baris (tabel bagian 3). **Ragu = berhenti dan tanya sebelum membangun** (User vs Manual,
   lane vs black-box pool, langkah tak bernama, alur tak lengkap, konflik soal vs modul). Pakai alat pilihan tappable (`AskUserQuestion`/`ask_user_input_v0`,
   maks. 3 pertanyaan, 2-4 opsi, saranmu di urutan pertama); teks biasa untuk pertanyaan terbuka. Tidak ada keraguan -> langsung bangun.
4. **Tulis spec JSON** (`references/spec-format.md`), id mudah dibaca, tanpa koordinat.
5. **Build:** `python scripts/create/build.py spec.json --out /mnt/user-data/outputs --formats bpm,bpmn --name <Judul> [--tiles 2]` (format pertama dapat pratinjau PNG). `<Judul>` = judul kasus dari soal.
6. **Tinjau:** perbaiki setiap ERROR (sunting spec, build ulang), baca WARN/INFO, **lihat PNG pratinjau** (panah tidak menembus task, lane masuk akal, label terbaca).
   Perbaiki layout lewat urutan lane (`lane_order: "best"` default) atau `slot`/`layer` (`references/layout-and-validation.md`). Perpotongan yang tak terhindarkan dilaporkan apa adanya.
7. **Kirim** (lihat Pengiriman). Jangan mengklaim Bizagi membuka berkas tanpa peringatan: tidak bisa dijalankan di sini.

## Alur B - sunting / perbaiki
- Baca: `python scripts/create/check.py file.bpm --preview /tmp/p.png`; untuk `.bpm` daftar elemen: `python scripts/create/bpm_edit.py list file.bpm`. Bandingkan dengan soal bila ada.
- **Kecil, kerjakan langsung dan laporkan:** tipe task, ganti nama/typo, label flow, tipe gateway, flag interrupting lewat `bpm_edit.py` (tidak memindahkan apa pun dan
  memeriksa geometri tiap suntingan: `GEOMETRY: untouched` atau daftar yang bergeser; baris CHANGED = bug, beri tahu pengguna).
- **Struktural, tanya dulu:** tambah/hapus task, gabung/pecah pool, pindah elemen antar lane, ubah urutan lane. Kerjakan manual pada XML (resep di `references/bizagi-format.md`)
  menjaga layout, atau build ulang dari spec (`check.py in.bpm --dump-spec spec.json`, sunting, `build.py`); build ulang menghitung ulang posisi, sampaikan.
- Jangan menimpa berkas asli: tulis `<nama>_revisi.bpm` (`_v2`, `_v3`), lalu `check.py <baru> --against <asli>` bila tidak ada yang seharusnya bergeser.
- Pengguna juga mau `.bpmn` -> **alur C** dengan berkas revisi (jangan build ulang).
- Keluhan Bizagi yang ditempel (daftar Validate/tangkapan layar): cari di `references/bizagi-format.md` ("Perilaku Bizagi"), temukan penyebab di berkas, perbaiki, jelaskan.

## Alur C - konversi `.bpm` -> `.bpmn` (diagram tidak boleh berubah)
**Aturan keras.** (1) Jangan ubah diagram: tanpa layout ulang, ganti nama, "perbaikan", tambah/hapus elemen; sumber terlihat salah -> konversi apa adanya, sebutkan sesudahnya.
(2) Geometri disalin, bukan dihitung; koordinat hilang -> skrip berhenti (exit 2), minta pengguna menyimpan berkas di editornya dulu. (3) Teruskan setiap baris `NOTE:`/`WARN:` dan `VERIFY:` terakhir.
(4) Ada sub-process -> **tanya pengguna dulu**, jangan memilih untuk mereka. (5) Hanya `.bpm` -> `.bpmn`: diminta `.bpmn` -> `.bpm`, katakan tidak didukung dan tawarkan membangun ulang dari spec/soal (alur A, `--formats bpm`).

1. **Lihat:** `python scripts/convert/convert.py --inspect <file>`.
2. **Sub-process.** Bila `--inspect` mencetak `DECISION` (atau konverter exit 3 / `ASK_USER`), tanyakan dengan menyebut namanya:
   **collapsed** (tampilan Bizagi tetap, anak di bidang drill-down; *diagram tidak berubah*) atau **expanded** (anak di dalam bentuk; bentuk membesar dan bisa menimpa tetangga; *bentuk induk berubah*).
   Banyak berkas: tanya sekali **per berkas yang punya sub-process**.
3. **Konversi** (hasil ke `/mnt/user-data/outputs/`):
   ```
   python scripts/convert/convert.py in.bpm  OUT.bpmn --subprocess collapsed|expanded    # flag hanya bila ada sub-process
   python scripts/convert/convert.py --outdir DIR a.bpm folder/ pack.zip [--subprocess M] [--subprocess-for a.bpm=expanded] [--zip DIR/converted.zip]   # batch
   ```
   Tiap hasil dibaca ulang dan dibandingkan dengan sumbernya: `VERIFY: OK` = tidak ada yang berubah; exit 1 mendaftar selisih, laporkan.
   Batch: berkas yang butuh pilihan sub-process dilewati sebagai `ASK` (exit 3); tanyakan lalu ulangi dengan `--subprocess-for`.
4. **Kirim** dengan `present_files` + ringkasan singkat: arah, jumlah, pilihan sub-process, NOTE/WARN, VERIFY.
Detail konversi dan nama berkas: `references/skrip-dan-batas.md`.

## Pengiriman
- Simpan ke `/mnt/user-data/outputs/`, lalu `present_files`. **Nama berkas** (judul = judul kasus, tanpa `\ / : * ? " < > |`): versi Bizagi `BPM (Bizagi) - [judul].bpm`,
  versi BPMN `BPMN (all) - [judul].bpmn`, pratinjau `Pratinjau - [judul].png` (`build.py` menerapkannya otomatis lewat `--name`). Hasil konversi: `BPMN (all) - [judul].bpmn`, judul diambil dari nama sumber tanpa awalan `BPM (Bizagi) - ` (batch menerapkannya otomatis; satu berkas: beri nama itu pada OUT).
- Balasan ringkas, bahasa pengguna. Alur A/B: **tabel task -> tipe -> alasan**, **asumsi dan keraguan**, **ringkasan validasi** (error/warning/perpotongan beserta panah yang masih berpotongan), NOTE dari penulis berkas. Alur C: lihat langkah 4.
- Langkah berikutnya: `.bpm` buka di Bizagi, klik **Validate**, buka Simulation View, tempel/tangkap layar bila ada peringatan; `.bpmn` buka di bpmn.io (File -> Open) atau Camunda Modeler.
- Ada kompromi yang disengaja (link event vs panah langsung, panah keluar-awal yang panjang): sebutkan pilihanmu dan tawarkan alternatifnya dalam satu baris.
- Jangan menceritakan perkakas internal. Lampirkan PNG pratinjau hanya bila diminta atau diagram sulit dideskripsikan.

## Rujukan
`references/bpmn-rules.md` (aturan, tipe task, penamaan), `spec-format.md` (spec JSON), `bizagi-format.md` (isi `.bpm`, perilaku Bizagi), `layout-and-validation.md` (layout, kode validator),
`convert-format-notes.md` (geometri, data tersemat, sub-process), `skrip-dan-batas.md` (skrip, konversi, nama berkas, batas). Riwayat versi: `CHANGELOG.md`.
