# Skrip, detail konversi, dan batas yang diketahui

Dibaca bila perlu: daftar skrip dan flag, perilaku konversi, aturan nama berkas, serta batas skill.

## Skrip
| skrip | fungsi |
|---|---|
| `create/build.py spec.json --out DIR --formats bpm,bpmn` | spec -> berkas + validasi + pratinjau. Flag: `--lane-order best\|given\|auto`, `--tiles N`, `--no-preview`, `--no-single-start-end`, `--name`, `--verbose` |
| `create/check.py file.(bpm\|bpmn\|json) [--preview x.png] [--dump-spec out.json] [--against ASLI] [--verbose]` | memvalidasi / membuat pratinjau berkas yang ada (`--relayout` menghitung ulang posisi); `--dump-spec` menulis spec yang bisa disunting; `--against` memeriksa tidak ada yang bergeser |
| `create/bpm_edit.py` | suntingan `.bpm` yang menjaga layout (tipe, ganti nama, interrupting, tipe gateway, label flow) + pemeriksaan geometri |
| `create/bpm_repair.py in.bpm [out.bpm]` | membuat `.bpm` dari skill versi lama bisa dibuka di Bizagi (id GUID, `DiagramAttributeValues`, kerangka bpsim); geometri tidak disentuh. Pakai bila Bizagi menampilkan `There is an error in XML document (2, 2)` |
| `convert/convert.py` | `.bpm` -> `.bpmn`, `--inspect`, batch (`--outdir`), `--no-verify` |
| `convert/verify.py a b [--geometry-only]` | membandingkan dua berkas: elemen, nama/tipe, bounds, waypoint |
| `selftest.py` | rangkaian uji regresi; jalankan setelah mengubah skrip mana pun |

Keluaran build/check memadatkan butir INFO per kode (perpotongan panah tetap dirinci) dan tidak mengulang butir yang sama untuk format kedua; `--verbose` merincinya.

## Konversi `.bpm` -> `.bpmn` (satu arah)
Hasilnya BPMN 2.0 polos tanpa data khusus Bizagi (warna, font, properti runtime tidak dibawa); bpmn.io dan Camunda membukanya apa adanya.
Bentuk, posisi, waypoint, posisi label, dan label flow disalin persis. `.bpmn -> .bpm` tidak didukung (konverter menolak dengan exit 2);
diagram baru di dua format dibuat dari spec dengan `build.py --formats bpm,bpmn`.
Kode exit konversi: 0 ok, 1 ada selisih, 2 input salah, 3 butuh keputusan.

Batch: hanya `.bpm` yang diproses (berkas, folder, `.zip`); berkas yang masih butuh pilihan sub-process didaftar sebagai `ASK` dan dilewati (exit 3),
sisanya dikonversi; tanyakan pengguna untuk berkas itu lalu jalankan lagi dengan `--subprocess-for nama=mode`.

## Nama berkas hasil
`build.py` menamai hasil dengan judul (`--name`, atau nama di spec; karakter terlarang `\ / : * ? " < > |` diganti `-`):
`BPM (Bizagi) - [judul].bpm`, `BPMN (all) - [judul].bpmn`, `Pratinjau - [judul].png`. Konversi menghasilkan `BPMN (all) - [judul].bpmn`; judul = nama sumber tanpa awalan
`BPM (Bizagi) - ` (`BPM (Bizagi) - X.bpm` -> `BPMN (all) - X.bpmn`; sumber tanpa awalan, mis. `klinik.bpm` -> `BPMN (all) - klinik.bpmn`).

## Batas yang diketahui (sebutkan bila relevan)
- Tidak dijalankan di dalam Bizagi/bpmn.io di sini; pratinjau hanya pendekatan dan konversi diverifikasi dengan membaca ulang dan membandingkan dengan sumber, bukan di aplikasinya.
  Minta pengguna membuka hasilnya dan melaporkan. Tata letak paket (id GUID, `ExtendedAttributeValues`, `BPSimData`) dikoreksi terhadap `.bpm` hasil ekspor
  Bizagi Modeler (lihat `bizagi-format.md`); bila Bizagi tetap menolak sebuah berkas, minta pesan persisnya dan, bila bisa, berkas kecil yang disimpan Bizagi,
  lalu bandingkan dengan `Diagram.xml` / berkas XML kecilnya.
- Konstruksi `.bpm` yang belum pernah terlihat di berkas Bizagi asli ditulis berdasarkan analogi dan ditandai: message **throw** event, message/timer start event,
  message/terminate end event, signal event. Data object/store **dilewati di `.bpm`**. Timer tidak membawa durasi yang terbaca mesin di `.bpm`.
- Layout otomatis (alur A) satu kolom per langkah di sepanjang jalur terpanjang: proses yang panjang jadi lebar; beberapa perpotongan bisa tersisa.

## Contoh kerja
`examples/klinik-pratama.spec.json` (klinik, 74 node) dan `examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, anotasi,
script/business-rule task): **acuan gaya dan struktur saja**; setiap kasus berbeda, jangan pernah menyalin diagram.
