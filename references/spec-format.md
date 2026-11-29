# Format spec JSON (masukan `scripts/create/build.py`)

Spec menjelaskan *apa* prosesnya. Posisi dihitung oleh layout engine; jangan pernah menulis koordinat.

```json
{
  "name": "Klinik Pratama",
  "options": { "single_start_end": true, "lane_order": "best" },
  "pools": [
    { "id": "pool_klinik", "name": "Klinik Pratama",
      "lanes": [ { "id": "lane_pasien", "name": "Pasien" }, { "id": "lane_sistem", "name": "Sistem Klinik" } ] },
    { "id": "pool_bpjs", "name": "BPJS", "blackbox": true, "position": "top" }
  ],
  "nodes": [
    { "id": "start", "type": "startEvent", "name": "Pasien membuka aplikasi", "lane": "lane_pasien" },
    { "id": "t_isi", "type": "userTask", "name": "Mengisi formulir", "lane": "lane_pasien" },
    { "id": "gw_aktif", "type": "exclusiveGateway", "name": "BPJS aktif?", "lane": "lane_sistem" }
  ],
  "flows": [
    { "from": "start", "to": "t_isi" },
    { "from": "gw_aktif", "to": "t_isi", "label": "iya" }
  ],
  "messageFlows": [ { "from": "t_kirim", "to": "pool_bpjs", "name": "Data pelayanan" } ],
  "associations": [ { "from": "note_1", "to": "t_isi" } ]
}
```

## Tingkat atas
| key | arti |
|---|---|
| `name` | nama diagram / nama dasar berkas keluaran |
| `options.single_start_end` | default `true`: tepat 1 start dan 1 end per white pool (bila tidak, validator memberi error) |
| `options.lane_order` | `"best"` (default: mencoba urutan yang ditulis dan urutan hasil optimasi, memakai yang persilangannya lebih sedikit), `"given"` (pertahankan urutan yang ditulis) atau `"auto"` (selalu optimasi) |
| `pools[]` | `id`, `name`, `lanes[]` (`id`,`name`) atau tanpa lane; `blackbox:true` untuk pool eksternal kosong; `position` `"top"` (default) / `"bottom"` untuk black-box pool |
| `nodes[]` | elemen alur (di bawah) |
| `flows[]` | sequence flow: `from`, `to`, `label` opsional (ditampilkan pada panah) |
| `messageFlows[]` | `from`/`to` = id node **atau id pool** (black box), `name` opsional; harus melintasi pool |
| `associations[]` | hubungan anotasi/data ↔ node |

`id` boleh berupa string unik apa saja (gunakan slug yang mudah dibaca: `t_hitung_biaya`, `gw_perlu_lab`). Pool tanpa `lanes`
diperbolehkan; maka node memakai `"pool": "<id>"` sebagai ganti `"lane"`.

## Tipe node
Key umum: `id`, `type`, `name`, dan `lane` (atau `pool`). Opsional: `doc` (teks dokumentasi).

| `type` | catatan |
|---|---|
| `startEvent` | `trigger`: `none` (default) / `message` / `timer` |
| `endEvent` | `result`: `none` (default) / `message` / `terminate` |
| `task`, `userTask`, `manualTask`, `serviceTask`, `sendTask`, `receiveTask`, `businessRuleTask` | `scriptTask` juga menerima `script` (teks kode) |
| `exclusiveGateway`, `parallelGateway`, `inclusiveGateway`, `eventBasedGateway` | alias `xor`, `and`, `or` juga diterima |
| `intermediateCatchEvent`, `intermediateThrowEvent` | `trigger`: `timer` / `message` / `link` / `signal`; untuk `link` isi `link` (nama pasangan; default `name`); timer: `duration` ISO-8601 opsional, mis. `PT30M` (disimpan di `.bpmn`) |
| shortcut | `timerCatch`, `messageCatch`, `messageThrow`, `linkThrow`, `linkCatch` |
| `boundaryEvent` | `attachedTo` (id task/sub-process), `trigger` `timer`/`error`/`message`, `interrupting` (default `true`; `false` = non-interrupting putus-putus). Shortcut `boundaryTimer`, `boundaryError`. **Tanpa lane**: menempel pada host-nya. Flow keluarnya ditulis di `flows` dengan `from` = id boundary event. |
| `subProcess` | `children: { "nodes": [...], "flows": [...] }` (tanpa lane di dalamnya). Diperluas (expanded) di `.bpmn`, diciutkan (`[+]`) di `.bpm` dengan isi pada halaman drill-down |
| `textAnnotation` | `name` = teks catatan; hubungkan dengan entri `associations` |
| `dataObject`, `dataStore` | hanya `.bpmn` (lihat batasan); hubungkan dengan `associations` |

## Petunjuk layout (pakai hanya untuk memperbaiki masalah layout)
Per node: `"layer": <int>` memaksa kolom; `"slot": <int>` memilih baris di dalam lane-nya (0 = paling atas, boleh negatif).
Mengubah urutan `pools[].lanes` biasanya perbaikan yang lebih baik (default `lane_order: "best"` sudah mencoba urutan hasil optimasi).

## Aturan yang ditegakkan builder saat memuat
Rujukan node/lane/flow yang tidak dikenal gagal dengan pesan; node tidak boleh ditaruh di black-box pool; boundary event butuh
`attachedTo` yang valid; id ganda gagal.

## Kerangka event/flow yang umum
```json
{ "id": "bnd_30", "type": "boundaryTimer", "name": "30 menit", "attachedTo": "t_sampel", "interrupting": false },
{ "id": "t_notif", "type": "serviceTask", "name": "Mengirim notifikasi keterlambatan", "lane": "lane_lab" },
{ "id": "or_join", "type": "inclusiveGateway", "name": "", "lane": "lane_lab" }
```
flows: `t_sampel → t_catat → or_join`, `bnd_30 → t_notif → or_join`, `or_join → next`.

Pasangan link (pool sama, nama `link` sama):
```json
{ "id": "lt", "type": "linkThrow", "name": "Pelayanan Obat dan Administrasi", "lane": "lane_dokter" },
{ "id": "lc", "type": "linkCatch", "name": "Pelayanan Obat dan Administrasi", "lane": "lane_apotek" }
```
Contoh lengkap: `examples/klinik-pratama.spec.json` (lane, black-box pool, boundary timer/error, link event, inclusive join) dan
`examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, message event, anotasi, send/receive/script/business-rule task).
