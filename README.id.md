# bpmn-tools

[English](README.md) | Bahasa Indonesia

![version](https://img.shields.io/badge/version-0.1.0--alpha-orange) ![license](https://img.shields.io/badge/license-MIT-blue) ![python](https://img.shields.io/badge/python-3-informational)

Membuat, mengedit, memvalidasi, dan mengonversi diagram proses bisnis **BPMN 2.0** untuk **Bizagi Modeler** (`.bpm`) dan **`.bpmn`** standar
(bpmn.io, Camunda Modeler). Proyek ini adalah [skill Claude](https://docs.claude.com/en/docs/claude-code/skills) (`SKILL.md` + script), dan
setiap script juga bisa dipakai sendiri lewat command line.

> **Status: alpha.** File diverifikasi secara struktural (validasi, round trip, suite regresi). Belum diuji sistematis di dalam Bizagi
> atau bpmn.io. Lihat [Keterbatasan](#keterbatasan).

![Contoh pratinjau](docs/example-preview.png)

## Daftar isi
- [Fitur](#fitur)
- [Instalasi](#instalasi)
- [Pemakaian dengan Claude](#pemakaian-dengan-claude)
- [Pemakaian lewat command line](#pemakaian-lewat-command-line)
- [Format spec](#format-spec)
- [Cara kerja konversi](#cara-kerja-konversi)
- [Struktur repositori](#struktur-repositori)
- [Pengujian](#pengujian)
- [Keterbatasan](#keterbatasan)
- [Changelog](#changelog) / [Lisensi](#lisensi)

## Fitur
| Pekerjaan | Yang dilakukan |
|---|---|
| **Membuat** | Membangun diagram dari studi kasus (soal) lewat spec JSON kecil. Builder memvalidasi, menghitung layout (pool, lane, panah tanpa tumpang tindih), menulis `.bpm` dan/atau `.bpmn`, dan merender pratinjau PNG. Lu tidak perlu menulis koordinat. |
| **Mengedit / memvalidasi** | Mengecek file yang ada (`check.py`) dan mengedit `.bpm` tanpa mengubah layout (ganti nama, jenis task, jenis gateway, flag interrupting boundary, label flow). Geometri dibandingkan dengan file asal setelah setiap edit. |
| **Mengonversi** | `.bpm` <-> `.bpmn` dengan diagram dibiarkan persis sama: bentuk, posisi, panah, lane. Data khusus Bizagi (warna, font, properti runtime, id) disimpan di dalam `.bpmn`, sehingga `.bpm -> .bpmn -> .bpm` menghasilkan `Diagram.xml` yang identik. Bisa satu file atau massal (file, folder, `.zip`). |
| **Memperbaiki** | `bpm_repair.py` membuat `.bpm` dari build lama bisa dibuka di Bizagi (id GUID, file atribut). |

Elemen yang didukung: pool, lane, black-box pool, message flow, jenis task (user, manual, service, send, receive, script, business rule),
gateway exclusive / parallel / inclusive / event-based, event start / end / intermediate / boundary (interrupting dan non-interrupting) / link,
sub-process, text annotation.

## Instalasi

Kebutuhan: Python 3 (diuji di 3.13), [`lxml`](https://lxml.de/), dan `matplotlib` hanya kalau mau pratinjau PNG.

```bash
pip install -r requirements.txt
```

### Sebagai skill Claude Code
Clone repositori ke folder skills. Root repositori adalah folder skill-nya.
```bash
git clone https://github.com/kurniawanhafiz/bpmn-tools.git ~/.claude/skills/bpmn-tools
```
Pakai `.claude/skills/bpmn-tools` di dalam proyek kalau skill hanya untuk proyek itu.

### Sebagai skill Claude.ai (upload)
Zip foldernya supaya `bpmn-tools/SKILL.md` ada di bagian atas arsip, lalu upload lewat *Settings -> Capabilities -> Skills*.
```bash
git clone https://github.com/kurniawanhafiz/bpmn-tools.git
zip -r bpmn-tools.zip bpmn-tools -x "bpmn-tools/.git/*"
```

### Command line saja
Clone di mana saja dan jalankan script langsung (bagian berikutnya). Tidak ada langkah instalasi selain requirements.

## Pemakaian dengan Claude
Setelah terpasang, tinggal minta saja. Skill aktif untuk permintaan soal BPMN, Bizagi, `.bpm`, `.bpmn`, swimlane, atau studi kasus proses bisnis.
Contoh:

- "Buatkan BPMN dari soal studi kasus ini" (lampirkan PDF atau tempel teksnya)
- "Bikin diagram proses bisnis format Bizagi, kasih jenis task-nya"
- "Perbaiki bpm gua, Bizagi bilang error pas Validate"
- "Ubah bpm ini ke bpmn" / "convert bpmn ke bpm"
- "Create a BPMN for this order-handling process, both .bpm and .bpmn"

Perilaku yang perlu diketahui:
- Kalau ada yang meragukan di kasus (user vs manual task, lane vs black-box pool, langkah yang hilang), Claude **bertanya dulu sebelum membangun**.
- Untuk `.bpm -> .bpmn` yang punya sub-process, Claude **bertanya** apakah dibiarkan collapsed (drill-down) atau di-expand.
- Default: tepat satu Start dan satu End event, join OR (inclusive) setelah cabang boundary non-interrupting, link event hanya bila soal menyebut
  konektor, nama task berpola kata kerja + objek. Bilang ke Claude kalau mau lain.
- Claude membalas dalam bahasa yang lu pakai.

## Pemakaian lewat command line
Path relatif terhadap root repositori. Tambahkan `-I` pada `python3` kalau dijalankan pada file yang tidak dipercaya.

**Membuat** dari spec (lihat [`examples/`](examples)):
```bash
python3 scripts/create/build.py examples/pengajuan-layanan-it.spec.json --out out --formats bpm,bpmn --name Demo
# -> out/Demo.bpm, out/Demo.bpmn, out/Demo_preview.png (pratinjau milik format pertama yang disebut)
# flag: --lane-order best|given|auto  --tiles N  --no-preview  --no-single-start-end
```

**Validasi / pratinjau** file yang ada:
```bash
python3 scripts/create/check.py Demo.bpm --preview preview.png
python3 scripts/create/check.py Revisi.bpm --against Asli.bpm           # tidak boleh ada yang bergeser
python3 scripts/create/check.py Demo.bpm --dump-spec spec.json          # spec yang bisa diedit, tanpa geometri
```

**Mengedit** `.bpm` tanpa menyentuh layout:
```bash
python3 scripts/create/bpm_edit.py list Demo.bpm
python3 scripts/create/bpm_edit.py Demo.bpm Demo_v2.bpm rename "Tutup tiket tanpa respons" "Menutup tiket"
python3 scripts/create/bpm_edit.py Demo.bpm Demo_v2.bpm set-type "Diagnosis awal" service
# perintah lain: interrupting, gateway-type, label-flow   (masing-masing mencetak "GEOMETRY: untouched" bila tidak ada yang bergeser)
```

**Mengonversi**:
```bash
python3 scripts/convert/convert.py --inspect Demo.bpm                              # pool, jumlah, sub-process, geometri
python3 scripts/convert/convert.py Demo.bpm Demo.bpmn --subprocess collapsed       # flag hanya bila ada sub-process
python3 scripts/convert/convert.py Demo.bpmn Demo_balik.bpm
python3 scripts/convert/convert.py --outdir converted a.bpm b.bpmn folder/ pack.zip --zip converted.zip   # massal
python3 scripts/convert/verify.py a.bpm b.bpmn [--geometry-only]                   # bandingkan dua file apa saja
```
Exit code `convert.py`: `0` ok, `1` terkonversi tetapi `VERIFY` menemukan perbedaan, `2` input buruk, `3` butuh keputusan (sub-process).

**Memperbaiki** `.bpm` dari build lama:
```bash
python3 scripts/create/bpm_repair.py rusak.bpm baik.bpm
```

> `scripts/create/` dan `scripts/convert/` masing-masing membawa `bpmnlib` sendiri. Jalankan sebagai proses terpisah dan jangan import keduanya
> ke dalam satu proses.

## Format spec
Spec adalah JSON yang menjelaskan *apa* prosesnya: pool, lane, node, flow, message flow, dan association. Posisi dihitung otomatis.

```json
{
  "name": "Order handling",
  "pools": [{ "id": "p", "name": "Shop", "lanes": [{ "id": "l_c", "name": "Customer" }, { "id": "l_s", "name": "Staff" }] }],
  "nodes": [
    { "id": "start", "type": "startEvent", "name": "Order received", "lane": "l_c" },
    { "id": "t_check", "type": "userTask", "name": "Check stock", "lane": "l_s" },
    { "id": "end", "type": "endEvent", "name": "Order shipped", "lane": "l_s" }
  ],
  "flows": [{ "from": "start", "to": "t_check" }, { "from": "t_check", "to": "end" }]
}
```
Referensi lengkap: [`references/spec-format.md`](references/spec-format.md). Dua contoh yang lebih besar ada di [`examples/`](examples): klinik
(lane, black-box pool, timer boundary, link event, join inclusive) dan permintaan layanan IT (sub-process, event-based gateway, annotation,
task script dan business rule). Pakai sebagai acuan gaya dan struktur, bukan untuk disalin.

## Cara kerja konversi
- Geometri (bounds, waypoint, posisi label) **disalin, tidak pernah dihitung**. Tidak ada re-layout, penggantian nama, atau "perbaikan". Kalau
  ada koordinat yang hilang, script berhenti dengan exit code 2 dan meminta file disimpan dulu di editornya sendiri.
- `.bpm -> .bpmn` menyimpan XML Bizagi setiap elemen di `<bpmn:extensionElements>` standar. bpmn.io dan Camunda mempertahankannya, sehingga arah
  baliknya bisa memulihkan. Edit di antaranya (geser, ganti nama, ganti jenis, tambah, hapus) diterapkan; elemen baru memakai tampilan default
  Bizagi. `--no-embed` menulis `.bpmn` polos yang lebih kecil (satu arah).
- Setiap konversi dibaca ulang dan dibandingkan dengan sumbernya; `VERIFY: OK` berarti tidak ada yang berubah.
- Sub-process: **collapsed** mempertahankan tampilan Bizagi dan menaruh anak-anaknya di bidang drill-down; **expanded** menggambar anak-anaknya di
  dalam bentuk, yang membesar ke ukuran expanded Bizagi dan bisa menimpa elemen di sebelahnya.

| Item | .bpm -> .bpmn | .bpmn -> .bpm |
|---|---|---|
| Pool, lane, black-box pool, message flow, jenis task, gateway, event, annotation | ya | ya |
| Bounds, waypoint, posisi label, label flow | persis | persis |
| Warna, font, properti runtime, id Bizagi | disimpan | dipulihkan |
| Data object / data store | n/a | tidak ditulis (dicatat di NOTE) |
| Durasi timer, kondisi, atribut `camunda:` | n/a | tidak disimpan Bizagi |

Detail: [`references/convert-format-notes.md`](references/convert-format-notes.md).

## Struktur repositori
```
bpmn-tools/
├── SKILL.md                 definisi skill dan instruksi untuk Claude
├── README.md, README.id.md  berkas ini (EN / ID)
├── CHANGELOG.md, CHANGELOG.id.md
├── LICENSE, requirements.txt, .gitignore
├── scripts/
│   ├── create/              build.py, check.py, bpm_edit.py, bpm_repair.py, bpmnlib/
│   ├── convert/             convert.py, verify.py, make_zdict.py, bpmnlib/
│   └── selftest.py          suite regresi
├── references/              aturan pemodelan, format spec, internal Bizagi, layout dan validasi, catatan konversi
├── assets/bpm_boilerplate/  file XML tetap yang dibutuhkan setiap paket .bpm
├── examples/                dua contoh spec
├── tests/samples/           pasangan sampel .bpm / .bpmn untuk self-test
└── docs/                    gambar untuk README
```

## Pengujian
```bash
python3 scripts/selftest.py        # mencetak PASS/FAIL per pengecekan, diakhiri ALL PASSED
```
Jalankan setelah mengubah script apa pun. Cakupannya: create, round trip konversi, edit, konversi massal, sidecar eksperimental, id GUID,
file atribut Bizagi, dan tumpang tindih panah.

## Keterbatasan
- Belum dijalankan sistematis di dalam Bizagi atau bpmn.io. Pratinjau hanya perkiraan. Buka hasilnya di aplikasi lu dan laporkan kalau ada yang
  aneh. Kalau Bizagi menolak sebuah file, pesan error persisnya (dan bila bisa, file kecil yang disimpan Bizagi) adalah laporan bug paling berguna.
- Konstruksi `.bpm` yang belum pernah terlihat di file Bizagi asli ditulis berdasarkan analogi dan diberi tanda: message **throw** event, start
  event message/timer, end event message/terminate, signal event. Data object dan store dilewati di `.bpm`. Timer tidak punya durasi yang bisa
  dibaca mesin di `.bpm`.
- Layout otomatis menaruh satu kolom per langkah di sepanjang jalur terpanjang: proses panjang jadi lebar dan beberapa persilangan bisa tersisa.
  Validator melaporkannya, tidak menyembunyikannya.
- `--keep-source` / `--use-source` eksperimental dan mati secara default; Bizagi membuang file tambahan itu saat `.bpm` disimpan ulang.
- draw.io bukan format target.

## Changelog
Lihat [CHANGELOG.id.md](CHANGELOG.id.md) ([English](CHANGELOG.md)). Versi saat ini: **0.1.0-alpha**.

## Lisensi
[MIT](LICENSE) © 2026 Kurniawan Hafiz. Bizagi adalah merek dagang Bizagi Ltd; Camunda adalah merek dagang Camunda Services GmbH. Proyek ini
independen dan tidak berafiliasi dengan mereka.
