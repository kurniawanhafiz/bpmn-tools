---
name: bpmn-tools
description: Membuat, menyunting, memvalidasi, dan mengonversi diagram proses bisnis BPMN untuk Bizagi Modeler (.bpm) dan BPMN 2.0 standar (.bpmn untuk bpmn.io dan Camunda Modeler). Tiga pekerjaan: membuat diagram dari soal studi kasus (teks atau PDF), menyunting atau memvalidasi berkas yang sudah ada, dan mengonversi .bpm ke .bpmn atau sebaliknya tanpa mengubah diagram (bentuk, posisi, panah, lane sama persis) sambil menjaga data khusus Bizagi. Pakai setiap kali pengguna meminta menggambar, membuat, memperbaiki, memeriksa, atau mengonversi BPMN atau "alur proses bisnis", menyebut Bizagi, .bpm, .bpmn, bpmn.io, Camunda, swimlane, pool/lane, jenis task, boundary event atau link event, atau mengunggah berkas .bpm/.bpmn atau PDF studi kasus proses bisnis, walaupun tidak menyebut format maupun kata "skill".
metadata:
  version: "0.2.0-alpha"
---

# bpmn-tools (v0.2.0-alpha)

Target: Bizagi Modeler (`.bpm`) dan BPMN 2.0 standar (`.bpmn`; bpmn.io, Camunda Modeler). draw.io bukan target.
Balas dalam bahasa dan nada pengguna (pengguna biasanya menulis bahasa Indonesia santai: gua/lu, ikuti gayanya). Seluruh keluaran skill ini berbahasa Indonesia.
Python 3 + `lxml` (+ `matplotlib` untuk pratinjau). `scripts/create/` dan `scripts/convert/` masing-masing punya `bpmnlib` sendiri; jalankan
sebagai proses terpisah, jangan pernah mengimpor keduanya ke satu proses.

## Pilih alurnya dulu
| Pengguna ingin | Alur | Nasib layout |
|---|---|---|
| diagram baru dari soal / deskripsi | **A. Buat** | dihitung oleh builder |
| memeriksa, memperbaiki, mengganti tipe, mengganti nama, menyusun ulang berkas yang ada | **B. Sunting / validasi** | suntingan kecil menjaganya; build ulang menghitung ulang (sampaikan ke pengguna) |
| diagram yang sama di format lain (`.bpm` <-> `.bpmn`), satu berkas atau banyak | **C. Konversi** | tidak disentuh |
| `.bpm` hasil suntingan yang juga diinginkan sebagai `.bpmn` | **B, lalu C** | jangan build ulang hanya untuk mengganti format |
| diagram baru di dua format sekaligus | **A** dengan `--formats bpm,bpmn` | keduanya ditulis dari layout yang sama, tanpa konversi |

## Prioritas aturan (alur A dan B)
Prompt pengguna > soal > modul kuliah (`references/bpmn-rules.md`) > default skill. Jika ada konflik nyata, beri tahu pengguna dan tanyakan;
jangan memilih diam-diam. Default yang sudah disetujui pengguna (matikan hanya bila pengguna meminta): **tepat 1 Start dan 1 End event**;
**OR (inclusive) join setelah cabang boundary event non-interrupting**; **link event hanya jika soal menyebut konektor, dan
hanya di dalam SATU pool**; message flow hanya bila kasus punya pertukaran pesan dengan pool lain; **nama task = kata kerja + objek**.

## Alur A - buat dari nol
1. **Format.** `.bpm` bila pengguna menyebut Bizagi, `.bpmn` bila bpmn.io/Camunda, keduanya bila diminta. Bila belum jelas, **tanya dulu**.
2. **Baca soal** dengan daftar ekstraksi di `references/bpmn-rules.md` bagian 1 (aktor -> lane atau black-box pool, langkah, keputusan,
   kerja paralel, timer, pengecualian, loop, konektor bernama, pertukaran pesan). Baca sendiri PDF/teksnya; jangan mengandalkan
   ingatan dari kasus sebelumnya.
3. **Putuskan dan tanya.** Pilih tipe task untuk setiap task beserta alasan satu baris (tabel di `references/bpmn-rules.md` bagian 3).
   **Jika ada yang meragukan, berhenti dan tanya sebelum membangun.** Keraguan yang umum: User vs Manual (bayar tunai vs lewat aplikasi), lane atau
   black-box pool, langkah yang tidak bernama, alur yang tidak lengkap, konflik antara soal dan modul. Pakai alat pilihan tappable
   (`ask_user_input_v0` atau `AskUserQuestion`) untuk pertanyaan pilihan ganda ringkas (maks. 3, 2-4 opsi) dan teks biasa untuk pertanyaan terbuka;
   taruh opsi yang kamu sarankan di urutan pertama. Langsung bangun hanya bila tidak ada yang meragukan.
4. **Tulis spec JSON** (`references/spec-format.md`) dengan id yang mudah dibaca. Jangan pernah menulis koordinat.
5. **Build:** `python scripts/create/build.py spec.json --out /mnt/user-data/outputs --formats bpm,bpmn --name <Nama> [--tiles 2]`
   (format yang disebut pertama mendapat pratinjau PNG). Skrip ini memvalidasi, menata layout, menulis berkas, dan membuat pratinjau.
6. **Tinjau sebelum mengirim.** Perbaiki setiap ERROR (sunting spec, build ulang). Baca WARN/INFO. **Lihat PNG pratinjau** (`view`) dan periksa
   panah tidak menembus task, lane masuk akal, label terbaca. Perbaiki layout dengan mengurutkan ulang lane
   (`lane_order: "best"` adalah default) atau petunjuk `slot`/`layer` (`references/layout-and-validation.md`). Perpotongan yang tak terhindarkan
   dilaporkan apa adanya, tidak disembunyikan.
7. **Kirim** (lihat Pengiriman). Jangan mengklaim Bizagi akan membuka berkas tanpa peringatan: hal itu tidak bisa dijalankan di sini.

## Alur B - sunting / perbaiki berkas yang ada
- Baca dulu: `python scripts/create/check.py file.bpm --preview /tmp/p.png` (memvalidasi + menggambar). Untuk `.bpm`, daftar elemen dengan
  `python scripts/create/bpm_edit.py list file.bpm`.
- Bandingkan dengan soal bila ada; catat apa yang tidak cocok.
- **Perubahan kecil, kerjakan langsung dan laporkan:** tipe task, ganti nama/typo, label flow, tipe gateway, flag interrupting
  (`scripts/create/bpm_edit.py`, yang tidak pernah memindahkan apa pun dan **memeriksa geometri setelah setiap suntingan**: mencetak
  `GEOMETRY: untouched` atau mendaftar apa yang bergeser; anggap baris CHANGED sebagai bug dan beri tahu pengguna).
- **Perubahan struktural, tanya dulu:** menambah/menghapus task, menggabung/memecah pool, memindah elemen antar lane, mengubah urutan
  lane. Kerjakan manual pada XML (resep di `references/bizagi-format.md`) sambil menjaga layout pengguna, atau build ulang dari spec
  (`check.py in.bpm --dump-spec spec.json`, sunting, `build.py`); build ulang menghitung ulang semua posisi, jadi sampaikan hal itu.
- Jangan menimpa berkas asli pengguna; tulis `<nama>_revisi.bpm` (atau `_v2`, `_v3`) lalu jalankan `check.py <baru> --against <asli>`
  bila tidak ada yang seharusnya bergeser.
- Bila pengguna juga ingin hasilnya sebagai `.bpmn`: lanjut ke **alur C** dengan berkas hasil revisi (jangan build ulang).
- Keluhan Bizagi yang ditempel pengguna (daftar Validate / tangkapan layar): cari pesannya di `references/bizagi-format.md`
  ("Perilaku Bizagi"), temukan penyebabnya di berkas, perbaiki, lalu jelaskan penyebab dan perbaikannya.

## Alur C - konversi `.bpm` <-> `.bpmn` (diagram tidak boleh berubah)
**Aturan keras.** (1) Jangan ubah diagram: tanpa layout ulang, tanpa ganti nama, tanpa "memperbaiki", tanpa menambah/menghapus elemen; bila sumbernya terlihat
salah, konversi apa adanya lalu sebutkan sesudahnya. (2) Geometri disalin, tidak dihitung; bila koordinat hilang skrip berhenti (exit 2), minta
pengguna menyimpan berkas di editornya sendiri dulu. (3) Teruskan setiap baris `NOTE:` / `WARN:` dan baris `VERIFY:` terakhir. (4) Bila ada sub-process,
**tanya pengguna dulu**; jangan memilih untuk mereka.

1. **Lihat dulu:** `python scripts/convert/convert.py --inspect <file>` (pool, jumlah elemen, sub-process, data Bizagi tersemat, apakah geometri lengkap).
2. **Keputusan sub-process (hanya `.bpm` -> `.bpmn`).** Bila `--inspect` mencetak `DECISION` (atau konverter exit 3 / mencetak `ASK_USER`), tanyakan pilihan mana, sebutkan nama sub-process-nya:
   - **collapsed**: tampilan Bizagi dipertahankan persis, bentuk diciutkan, anak-anaknya di bidang drill-down sendiri (panah drill-down bpmn.io). *Diagram tidak berubah.*
   - **expanded**: anak-anak digambar di dalam bentuk; bentuk membesar ke ukuran expanded Bizagi dan dapat menimpa tetangganya. *Bentuk induk berubah terlihat.*

   Pakai alat pilihan tappable bila tersedia, kalau tidak satu kalimat pendek. `.bpmn` -> `.bpm` tidak perlu bertanya: sub-process yang digambar expanded
   di `.bpmn` ditulis collapsed (satu-satunya bentuk Bizagi yang terverifikasi) dan sebuah NOTE menyatakannya. Bila ada banyak berkas, tanya sekali **per berkas yang punya sub-process**.
3. **Konversi** (hasil ke `/mnt/user-data/outputs/`):
   ```
   python scripts/convert/convert.py in.bpm  OUT.bpmn --subprocess collapsed|expanded    # flag hanya bila ada sub-process
   python scripts/convert/convert.py in.bpmn OUT.bpm
   python scripts/convert/convert.py --outdir /mnt/user-data/outputs/converted a.bpm b.bpmn folder/ pack.zip \
        [--subprocess M] [--subprocess-for a.bpm=expanded] [--zip /mnt/user-data/outputs/converted.zip]      # batch
   ```
   Batch: setiap sumber diubah ke format lainnya; berkas yang masih butuh pilihan sub-process didaftar sebagai `ASK` dan dilewati (exit 3), sisanya
   dikonversi; tanyakan pengguna untuk berkas itu lalu jalankan lagi dengan `--subprocess-for nama=mode`.
   Setiap hasil konversi dibaca ulang dan dibandingkan dengan sumbernya (elemen, nama, tipe, lane, bounds, waypoints): `VERIFY: OK` = tidak ada yang berubah;
   exit 1 mendaftar selisihnya, laporkan.
4. **Kirim** dengan `present_files`, lalu ringkasan singkat: arah, jumlah, pilihan sub-process, NOTE/WARN, VERIFY. `verify.py a b [--geometry-only]` membandingkan dua berkas mana pun.

**Bolak-balik.** `.bpm -> .bpmn` menyematkan XML Bizagi tersimpan dari setiap elemen (warna, font, properti runtime, id asli, berkas simulasi/preferensi)
di `<bpmn:extensionElements>` standar; bpmn.io dan Camunda mempertahankannya, sehingga `.bpmn -> .bpm` memulihkannya (`.bpm -> .bpmn -> .bpm` menghasilkan
`Diagram.xml` identik, sudah diuji). Suntingan di antaranya (pindah, ganti nama, ganti tipe, tambah, hapus) diterapkan, selebihnya dipertahankan; elemen baru mendapat
tampilan default Bizagi. `--no-embed` menulis `.bpmn` polos yang lebih kecil (ekspor satu arah; peringatkan bahwa kembali ke `.bpm` tidak bisa memulihkan data tambahan). `.bpmn` yang tidak pernah
berasal dari Bizagi tetap bisa dikonversi, `.bpm`-nya bergaya default.

**Eksperimental, nonaktif secara bawaan, hanya atas permintaan:** `--keep-source` (`.bpmn` -> `.bpm`) menyimpan `.bpmn` asli di dalam `.bpm`;
`--use-source` (`.bpm` -> `.bpmn`) memulihkan durasi timer, kondisi flow, dokumentasi, dan data object/store darinya. Belum terverifikasi bahwa Bizagi
membuka `.bpm` dengan berkas tambahan itu, dan Bizagi membuangnya saat berkas disimpan ulang: minta pengguna mengujinya pada salinan.

| Hal | .bpm -> .bpmn | .bpmn -> .bpm |
|---|---|---|
| Pool, lane, black-box pool, message flow, tipe task, gateway, event (termasuk boundary, link), anotasi | ya | ya |
| Bounds bentuk, waypoint, posisi label, label flow | persis | persis |
| Warna, font, properti runtime, id Bizagi | disematkan | dipulihkan |
| Data object / data store | n/a | **tidak ditulis** (NOTE mendaftarnya) kecuali bolak-balik `--use-source` |
| Durasi timer, kondisi, atribut camunda: | n/a | tidak disimpan Bizagi |

Peringatan `.bpmn` -> `.bpm`: pita header pool Bizagi selebar 50 px (bpmn.io 30) dan keanggotaan lane murni geometris; skrip memperingatkan bila sebuah elemen
mulai di dalam pita atau berada di luar semua lane, tetapi tidak pernah memindahkan apa pun. Kode exit: 0 ok, 1 ada selisih, 2 input salah, 3 butuh keputusan.

## Pengiriman
- Simpan ke `/mnt/user-data/outputs/`, lalu `present_files` (pengguna tidak bisa melihat apa pun tanpa itu). Beri nama berkas sesuai kasus.
- Balasan, ringkas dan dalam bahasa pengguna: untuk alur A/B tampilkan **tabel task -> tipe -> alasan**, **asumsi dan keraguan**, **ringkasan
  validasi** (error/warning/perpotongan, beserta panah yang masih berpotongan), dan setiap **NOTE** dari penulis berkas; untuk alur C lihat langkah 4. Lalu apa yang dilakukan berikutnya:
  - `.bpm`: buka di Bizagi, klik **Validate**, buka Simulation View; bila muncul peringatan, tempel/tangkap layar kembali ke sini.
  - `.bpmn`: buka di bpmn.io (File -> Open) atau Camunda Modeler.
- Bila diagram membutuhkan kompromi yang disengaja (mis. link event vs panah langsung, panah keluar-awal yang panjang), sebutkan pilihanmu dan tawarkan alternatifnya dalam satu baris.
- Jangan menceritakan perkakas internal. Lampirkan PNG pratinjau hanya bila pengguna menginginkannya atau diagramnya sulit dideskripsikan.

## Skrip
| skrip | fungsi |
|---|---|
| `create/build.py spec.json --out DIR --formats bpm,bpmn` | spec -> berkas + validasi + pratinjau. Flag: `--lane-order best|given|auto`, `--tiles N`, `--no-preview`, `--no-single-start-end`, `--name` |
| `create/check.py file.(bpm|bpmn|json) [--preview x.png] [--dump-spec out.json] [--against ASLI]` | memvalidasi / membuat pratinjau berkas yang ada (`--relayout` menghitung ulang posisi); `--dump-spec` menulis spec yang bisa disunting; `--against` memeriksa tidak ada yang bergeser |
| `create/bpm_edit.py` | suntingan `.bpm` yang menjaga layout (tipe, ganti nama, interrupting, tipe gateway, label flow) + pemeriksaan geometri |
| `create/bpm_repair.py in.bpm [out.bpm]` | membuat `.bpm` dari skill versi lama bisa dibuka di Bizagi (id GUID, `DiagramAttributeValues`, kerangka bpsim); geometri tidak disentuh. Pakai bila Bizagi menampilkan `There is an error in XML document (2, 2)` |
| `convert/convert.py` | `.bpm` <-> `.bpmn`, `--inspect`, batch (`--outdir`), `--no-embed`, `--keep-source` / `--use-source` |
| `convert/verify.py a b [--geometry-only]` | membandingkan dua berkas: elemen, nama/tipe, bounds, waypoint |
| `selftest.py` | rangkaian uji regresi (buat, konversi, sunting, batch, sidecar); jalankan setelah mengubah skrip mana pun |

Rujukan: `references/bpmn-rules.md` (aturan pemodelan, tabel tipe task, penamaan), `references/spec-format.md` (spec JSON), `references/bizagi-format.md`
(isi `.bpm`, perilaku Bizagi, konstruksi yang belum terverifikasi), `references/layout-and-validation.md` (layout, kode validator, detail `.bpmn`),
`references/convert-format-notes.md` (pemetaan geometri, format data tersemat, mode sub-process). Contoh kerja: `examples/klinik-pratama.spec.json`
(klinik, 74 node), `examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, anotasi, script/business-rule task); pakai sebagai
**acuan gaya dan struktur saja**: setiap kasus berbeda, jangan pernah menyalin diagram. Riwayat versi: `CHANGELOG.md`.

## Batas yang diketahui (sebutkan bila relevan)
- Tidak dijalankan di dalam Bizagi/bpmn.io di sini; pratinjau hanya pendekatan dan konversi diverifikasi secara struktural (bolak-balik), bukan di aplikasinya. Minta pengguna membuka hasilnya dan melaporkan. Tata letak paket (id GUID, `ExtendedAttributeValues`, `BPSimData`) sudah dikoreksi terhadap `.bpm` hasil ekspor Bizagi Modeler (lihat `references/bizagi-format.md`); bila Bizagi tetap menolak sebuah berkas, minta pesan persisnya dan, bila bisa, berkas kecil yang disimpan Bizagi, lalu bandingkan dengan `Diagram.xml` / berkas XML kecilnya.
- Konstruksi `.bpm` yang belum pernah terlihat di berkas Bizagi asli ditulis berdasarkan analogi dan ditandai: message **throw** event, message/timer start event,
  message/terminate end event, signal event. Data object/store **dilewati di `.bpm`**. Timer tidak membawa durasi yang terbaca mesin di `.bpm`.
- Layout otomatis (alur A) satu kolom per langkah di sepanjang jalur terpanjang: proses yang panjang jadi lebar; beberapa perpotongan bisa tersisa.
