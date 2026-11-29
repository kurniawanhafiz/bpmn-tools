# Skrip, detail konversi, dan batas yang diketahui

Dibaca bila perlu: daftar skrip dan flag, perilaku bolak-balik, fitur eksperimental, serta batas skill.

## Skrip
| skrip | fungsi |
|---|---|
| `create/build.py spec.json --out DIR --formats bpm,bpmn` | spec -> berkas + validasi + pratinjau. Flag: `--lane-order best\|given\|auto`, `--tiles N`, `--no-preview`, `--no-single-start-end`, `--name`, `--verbose` |
| `create/check.py file.(bpm\|bpmn\|json) [--preview x.png] [--dump-spec out.json] [--against ASLI] [--verbose]` | memvalidasi / membuat pratinjau berkas yang ada (`--relayout` menghitung ulang posisi); `--dump-spec` menulis spec yang bisa disunting; `--against` memeriksa tidak ada yang bergeser |
| `create/bpm_edit.py` | suntingan `.bpm` yang menjaga layout (tipe, ganti nama, interrupting, tipe gateway, label flow) + pemeriksaan geometri |
| `create/bpm_repair.py in.bpm [out.bpm]` | membuat `.bpm` dari skill versi lama bisa dibuka di Bizagi (id GUID, `DiagramAttributeValues`, kerangka bpsim); geometri tidak disentuh. Pakai bila Bizagi menampilkan `There is an error in XML document (2, 2)` |
| `convert/convert.py` | `.bpm` <-> `.bpmn`, `--inspect`, batch (`--outdir`), `--no-embed`, `--keep-source` / `--use-source` |
| `convert/verify.py a b [--geometry-only]` | membandingkan dua berkas: elemen, nama/tipe, bounds, waypoint |
| `selftest.py` | rangkaian uji regresi; jalankan setelah mengubah skrip mana pun |

Keluaran build/check memadatkan butir INFO per kode (perpotongan panah tetap dirinci) dan tidak mengulang butir yang sama untuk format kedua; `--verbose` merincinya.

## Bolak-balik `.bpm` <-> `.bpmn`
`.bpm -> .bpmn` menyematkan XML Bizagi tersimpan dari setiap elemen (warna, font, properti runtime, id asli, berkas simulasi/preferensi)
di `<bpmn:extensionElements>` standar; bpmn.io dan Camunda mempertahankannya, sehingga `.bpmn -> .bpm` memulihkannya
(`.bpm -> .bpmn -> .bpm` menghasilkan `Diagram.xml` identik, sudah diuji). Suntingan di antaranya (pindah, ganti nama, ganti tipe, tambah, hapus)
diterapkan, selebihnya dipertahankan; elemen baru mendapat tampilan default Bizagi. `--no-embed` menulis `.bpmn` polos yang lebih kecil
(ekspor satu arah; peringatkan bahwa kembali ke `.bpm` tidak bisa memulihkan data tambahan). `.bpmn` yang tidak pernah berasal dari Bizagi
tetap bisa dikonversi, `.bpm`-nya bergaya default.

| Hal | .bpm -> .bpmn | .bpmn -> .bpm |
|---|---|---|
| Pool, lane, black-box pool, message flow, tipe task, gateway, event (termasuk boundary, link), anotasi | ya | ya |
| Bounds bentuk, waypoint, posisi label, label flow | persis | persis |
| Warna, font, properti runtime, id Bizagi | disematkan | dipulihkan |
| Data object / data store | n/a | **tidak ditulis** (NOTE mendaftarnya) kecuali bolak-balik `--use-source` |
| Durasi timer, kondisi, atribut camunda: | n/a | tidak disimpan Bizagi |

Peringatan `.bpmn -> .bpm`: pita header pool Bizagi selebar 50 px (bpmn.io 30) dan keanggotaan lane murni geometris; skrip memperingatkan bila sebuah
elemen mulai di dalam pita atau berada di luar semua lane, tetapi tidak pernah memindahkan apa pun. Kode exit konversi: 0 ok, 1 ada selisih, 2 input salah, 3 butuh keputusan.

Batch: setiap sumber diubah ke format lainnya; berkas yang masih butuh pilihan sub-process didaftar sebagai `ASK` dan dilewati (exit 3), sisanya
dikonversi; tanyakan pengguna untuk berkas itu lalu jalankan lagi dengan `--subprocess-for nama=mode`.

## Eksperimental (nonaktif secara bawaan, hanya atas permintaan)
`--keep-source` (`.bpmn` -> `.bpm`) menyimpan `.bpmn` asli di dalam `.bpm`; `--use-source` (`.bpm` -> `.bpmn`) memulihkan durasi timer, kondisi flow,
dokumentasi, dan data object/store darinya. Belum terverifikasi bahwa Bizagi membuka `.bpm` dengan berkas tambahan itu, dan Bizagi membuangnya saat
berkas disimpan ulang: minta pengguna mengujinya pada salinan.

## Batas yang diketahui (sebutkan bila relevan)
- Tidak dijalankan di dalam Bizagi/bpmn.io di sini; pratinjau hanya pendekatan dan konversi diverifikasi secara struktural (bolak-balik), bukan di aplikasinya.
  Minta pengguna membuka hasilnya dan melaporkan. Tata letak paket (id GUID, `ExtendedAttributeValues`, `BPSimData`) dikoreksi terhadap `.bpm` hasil ekspor
  Bizagi Modeler (lihat `bizagi-format.md`); bila Bizagi tetap menolak sebuah berkas, minta pesan persisnya dan, bila bisa, berkas kecil yang disimpan Bizagi,
  lalu bandingkan dengan `Diagram.xml` / berkas XML kecilnya.
- Konstruksi `.bpm` yang belum pernah terlihat di berkas Bizagi asli ditulis berdasarkan analogi dan ditandai: message **throw** event, message/timer start event,
  message/terminate end event, signal event. Data object/store **dilewati di `.bpm`**. Timer tidak membawa durasi yang terbaca mesin di `.bpm`.
- Layout otomatis (alur A) satu kolom per langkah di sepanjang jalur terpanjang: proses yang panjang jadi lebar; beberapa perpotongan bisa tersisa.

## Contoh kerja
`examples/klinik-pratama.spec.json` (klinik, 74 node) dan `examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, anotasi,
script/business-rule task): **acuan gaya dan struktur saja**; setiap kasus berbeda, jangan pernah menyalin diagram.
