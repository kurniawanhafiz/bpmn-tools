# Catatan format - konversi (scripts/convert)

## Kontainer
`.bpm` = zip: `<guid>.diag` (sebuah zip: `Diagram.xml` (XPDL 2.2), `ExtendedAttributeValues.xml`, `BPSimData.xml`, `BPSimDataResult.xml`,
`Actions.xml`), `ModelInfo.xml`, `Participants.xml`, `Preferences.bpp`, `Users/...`. `Package/@Id` = guid dari nama `.diag`.
Setiap berkas punya pool tersembunyi "Main Process" (`BoundaryVisible="false"`); tidak pernah ditampilkan di `.bpmn` dan dipulihkan saat kembali.

## Pemetaan geometri (tanpa perhitungan)
| Hal | .bpm (XPDL) | .bpmn (BPMNDI) |
|---|---|---|
| Pool | `Pool/NodeGraphicsInfo` Coordinates + Width/Height | `BPMNShape(participant)` Bounds, angka sama |
| Lane | Coordinates x=50, y relatif terhadap pool | `BPMNShape(lane)` absolut; x = pool.x + 30 (lebar menyusut sesuai) |
| Elemen | Coordinates (kiri atas) + Width/Height | Bounds x/y/width/height, angka sama |
| Label | TextX/TextY/TextWidth/TextHeight | `BPMNLabel/Bounds` (ditulis untuk event/gateway bernama) |
| Panah | daftar `ConnectorGraphicsInfo/Coordinates` | daftar `di:waypoint`, angka sama |
Angka dibulatkan ke 0,1; writer menganggap selisih <= 0,06 sebagai "tidak berubah" dan membiarkan XML Bizagi yang tersimpan apa adanya (byte demi byte).
Keanggotaan lane: Bizagi = pusat elemen berada di dalam pita lane; BPMN = `flowNodeRef`. Pembaca `.bpm` menurunkannya dari geometri.

## Sub-process
Bizagi menyimpan bentuk yang diciutkan di halaman induk dan anak-anaknya di `ActivitySet` (halaman sendiri, koordinat relatif terhadap halaman itu).
- `collapsed`: `BPMNShape isExpanded="false"` + `BPMNDiagram/BPMNPlane bpmnElement="<subprocess id>"` kedua yang memuat anak-anak dengan **koordinat halaman yang sama** (drill-down bpmn.io).
- `expanded`: bentuk digambar pada `ExpandedWidth/Height` Bizagi; anak-anak pada host.x/y + koordinat halaman - 40 (margin halaman 40 px yang dipakai Bizagi).
Saat dibaca kembali: anak-anak di plane sendiri = koordinat halaman tidak disentuh; anak-anak yang digambar inline = digeser balik 40 px yang sama dan bentuk host dipulihkan ke ukuran ciutnya yang tersimpan (default 120x80 bila tidak pernah berasal dari Bizagi; sebuah NOTE menyatakannya).

## Data Bizagi yang disematkan (titik ekstensi standar, namespace `urn:bpm-bpmn-convert:bizagi:1` - pengenal format, sengaja tidak diubah)
- `collaboration/extensionElements/bizagi:package` - base64(zlib(JSON)): XML header package, XML pool/proses tersembunyi, setiap berkas non-diagram di kontainer.
- `.../extensionElements/bizagi:original` pada participant, lane, setiap flow node, sequenceFlow, messageFlow, textAnnotation, association - base64(zlib(JSON), kamus bersama `bpmnlib/zdict.py`): `id` (id Bizagi asli), `bz` (XML elemen asli) dan pembantu kecil (`bz_geo`, `bz_sig`, `bz_pts`, ...) yang dipakai untuk menentukan apa yang diubah editor.
Penulisan kembali: XML tersimpan ditambal (nama, titik ujung, bounds/waypoint hanya bila berbeda dari yang tersimpan). Bila tipe elemen berubah (signature berbeda), elemen dibuat ulang dan sebuah NOTE menyatakan ekstra Bizagi-nya direset. Elemen tanpa payload dibuat dalam bentuk asli Bizagi.

## Bentuk yang dibuat (tanpa payload) dan yang belum terverifikasi
Bentuk yang dibuat meniru XML yang disimpan Bizagi Modeler 4.x (tipe task, gateway termasuk `GatewayType="Inclusive"`, event timer/link/error/message, boundary event dengan `Interrupting="false"`, anotasi). Belum pernah terlihat di berkas Bizagi asli, ditulis berdasarkan analogi dengan NOTE: message throw, start message/timer, end message/terminate, signal event. Tidak ditulis sama sekali: data object/store, penanda loop/multi-instance.
Link event harus berpasangan di dalam satu pool di Bizagi (bila tidak, galat Validate); konverter tidak mengubah pool untuk memenuhi hal itu.

## Pemeriksaan
`scripts/convert/verify.py a b [--geometry-only]` membandingkan pool, lane, elemen (id, nama, jenis, tipe, trigger, penanda boundary, lane), bounds (toleransi 0,1), flow (titik ujung, label, waypoint), message flow, asosiasi, dan anak sub-process. `scripts/selftest.py` menjalankan rangkaian uji bolak-balik pada `tests/samples/`.

## Opsional / eksperimental
- **Kamus zlib bersama** (`bpmnlib/zdict.py`, dibuat oleh `make_zdict.py` dari XML elemen Bizagi yang umum): memperkecil payload yang disematkan (`.bpmn` sekitar 35% lebih kecil pada dua sampel uji). Pembaca juga menerima payload yang ditulis tanpa kamus. Bagian dari format: regenerasi hanya saat versi format dinaikkan.
- **Sidecar** (`--keep-source` / `--use-source`, `bpmnlib/sidecar.py`): menyimpan `.bpmn` asli sebagai anggota zip `BpmnSource/original.bpmn` di dalam `.bpm` dan memulihkan durasi timer, kondisi flow, dokumentasi, dan data object/store darinya. Default MATI; belum terverifikasi bahwa Bizagi menerima anggota tambahan itu, dan Bizagi membuangnya saat berkas disimpan lagi.
- **Batch** (`--outdir`): berkas, folder, dan arsip `.zip`; pilihan sub-process per berkas (`--subprocess-for name=mode`); berkas yang masih memerlukan pilihan dilaporkan sebagai `ASK` dan dilewati, sisanya dikonversi.
- **Perbandingan geometry-only** (`verify.py --geometry-only`, dipakai `bpm_edit.py` setelah setiap suntingan dan oleh `check.py --against`): mengabaikan nama/tipe/label, melaporkan setiap bentuk, lane, atau panah yang bergeser.
