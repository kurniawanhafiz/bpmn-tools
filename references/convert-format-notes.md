# Catatan format - konversi (scripts/convert)

## Kontainer
`.bpm` = zip: `<guid>.diag` (sebuah zip: `Diagram.xml` (XPDL 2.2), `ExtendedAttributeValues.xml`, `BPSimData.xml`, `BPSimDataResult.xml`,
`Actions.xml`), `ModelInfo.xml`, `Participants.xml`, `Preferences.bpp`, `Users/...`. `Package/@Id` = guid dari nama `.diag`.
Setiap berkas punya pool tersembunyi "Main Process" (`BoundaryVisible="false"`); tidak pernah ditampilkan di `.bpmn`.

## Pemetaan geometri (tanpa perhitungan)
| Hal | .bpm (XPDL) | .bpmn (BPMNDI) |
|---|---|---|
| Pool | `Pool/NodeGraphicsInfo` Coordinates + Width/Height | `BPMNShape(participant)` Bounds, angka sama |
| Lane | Coordinates x=50, y relatif terhadap pool | `BPMNShape(lane)` absolut; x = pool.x + 30 (lebar menyusut sesuai) |
| Elemen | Coordinates (kiri atas) + Width/Height | Bounds x/y/width/height, angka sama |
| Label | TextX/TextY/TextWidth/TextHeight | `BPMNLabel/Bounds` (ditulis untuk event/gateway bernama) |
| Panah | daftar `ConnectorGraphicsInfo/Coordinates` | daftar `di:waypoint`, angka sama |
Angka dibulatkan ke 0,1.
Keanggotaan lane: Bizagi = pusat elemen berada di dalam pita lane; BPMN = `flowNodeRef`. Pembaca `.bpm` menurunkannya dari geometri.

## Sub-process
Bizagi menyimpan bentuk yang diciutkan di halaman induk dan anak-anaknya di `ActivitySet` (halaman sendiri, koordinat relatif terhadap halaman itu).
- `collapsed`: `BPMNShape isExpanded="false"` + `BPMNDiagram/BPMNPlane bpmnElement="<subprocess id>"` kedua yang memuat anak-anak dengan **koordinat halaman yang sama** (drill-down bpmn.io).
- `expanded`: bentuk digambar pada `ExpandedWidth/Height` Bizagi; anak-anak pada host.x/y + koordinat halaman - 40 (margin halaman 40 px yang dipakai Bizagi).
Saat `.bpmn` dibaca ulang untuk verifikasi: anak-anak di plane sendiri = koordinat halaman tidak disentuh; anak-anak yang digambar inline = digeser balik 40 px yang sama dan bentuk host dibaca sebagai ukuran ciut bawaan (120x80).

## Pemeriksaan
`scripts/convert/verify.py a b [--geometry-only]` membandingkan pool, lane, elemen (id, nama, jenis, tipe, trigger, penanda boundary, lane), bounds (toleransi 0,1), flow (titik ujung, label, waypoint), message flow, asosiasi, dan anak sub-process. `scripts/selftest.py` menjalankan konversi dan verifikasi pada `tests/samples/`.

## Batch dan perbandingan geometri
- **Batch** (`--outdir`): berkas `.bpm`, folder, dan arsip `.zip`; pilihan sub-process per berkas (`--subprocess-for name=mode`); berkas yang masih memerlukan pilihan dilaporkan sebagai `ASK` dan dilewati, sisanya dikonversi.
- **Perbandingan geometry-only** (`verify.py --geometry-only`, dipakai `bpm_edit.py` setelah setiap suntingan dan oleh `check.py --against`): mengabaikan nama/tipe/label, melaporkan setiap bentuk, lane, atau panah yang bergeser.
