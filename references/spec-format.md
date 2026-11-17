# Spec JSON format (input of `scripts/create/build.py`)

The spec describes *what* the process is. Positions are computed by the layout engine — never write coordinates.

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

## Top level
| key | meaning |
|---|---|
| `name` | diagram / output base name |
| `options.single_start_end` | default `true` — exactly 1 start & 1 end per white pool (validator error otherwise) |
| `options.lane_order` | `"best"` (default: tries the listed order and an optimised one, keeps the one with fewer crossings), `"given"` (keep the listed order) or `"auto"` (always optimise) |
| `pools[]` | `id`, `name`, `lanes[]` (`id`,`name`) or none; `blackbox:true` for an empty external pool; `position` `"top"`(default)/`"bottom"` for black-box pools |
| `nodes[]` | flow elements (below) |
| `flows[]` | sequence flows: `from`, `to`, optional `label` (shown on the arrow) |
| `messageFlows[]` | `from`/`to` = a node id **or a pool id** (black box), optional `name`; must cross pools |
| `associations[]` | annotation/data ↔ node links |

`id`s: any unique strings (use readable slugs: `t_hitung_biaya`, `gw_perlu_lab`). A pool without `lanes` is allowed; then
nodes use `"pool": "<id>"` instead of `"lane"`.

## Node types
Common keys: `id`, `type`, `name`, and `lane` (or `pool`). Optional: `doc` (documentation text).

| `type` | notes |
|---|---|
| `startEvent` | `trigger`: `none` (default) / `message` / `timer` |
| `endEvent` | `result`: `none` (default) / `message` / `terminate` |
| `task`, `userTask`, `manualTask`, `serviceTask`, `sendTask`, `receiveTask`, `businessRuleTask` | `scriptTask` also takes `script` (code text) |
| `exclusiveGateway`, `parallelGateway`, `inclusiveGateway`, `eventBasedGateway` | aliases `xor`, `and`, `or` also accepted |
| `intermediateCatchEvent`, `intermediateThrowEvent` | `trigger`: `timer` / `message` / `link` / `signal`; for `link` set `link` (the pair name; defaults to `name`); timer: optional `duration` ISO-8601 e.g. `PT30M` (kept in `.bpmn`) |
| shortcuts | `timerCatch`, `messageCatch`, `messageThrow`, `linkThrow`, `linkCatch` |
| `boundaryEvent` | `attachedTo` (task/sub-process id), `trigger` `timer`/`error`/`message`, `interrupting` (default `true`; `false` = dashed non-interrupting). Shortcuts `boundaryTimer`, `boundaryError`. **No lane** — it sits on its host. Its outgoing flow goes in `flows` with `from` = the boundary event id. |
| `subProcess` | `children: { "nodes": [...], "flows": [...] }` (no lanes inside). Expanded in `.bpmn`, collapsed (`[+]`) in `.bpm` with contents on a drill-down page |
| `textAnnotation` | `name` = the note text; connect with an `associations` entry |
| `dataObject`, `dataStore` | `.bpmn` only (see limits); connect with `associations` |

## Layout hints (use only to repair a layout problem)
Per node: `"layer": <int>` forces the column; `"slot": <int>` prefers a row inside its lane (0 = top, negative allowed).
Reordering `pools[].lanes` is usually the better fix (the default `lane_order: "best"` already tries an optimised order).

## Rules the builder enforces while loading
Unknown node/lane/flow references fail with a message; nodes may not be placed in a black-box pool; boundary events need a
valid `attachedTo`; duplicate ids fail.

## Typical event/flow skeletons
```json
{ "id": "bnd_30", "type": "boundaryTimer", "name": "30 menit", "attachedTo": "t_sampel", "interrupting": false },
{ "id": "t_notif", "type": "serviceTask", "name": "Mengirim notifikasi keterlambatan", "lane": "lane_lab" },
{ "id": "or_join", "type": "inclusiveGateway", "name": "", "lane": "lane_lab" }
```
flows: `t_sampel → t_catat → or_join`, `bnd_30 → t_notif → or_join`, `or_join → next`.

Link pair (same pool, same `link` name):
```json
{ "id": "lt", "type": "linkThrow", "name": "Pelayanan Obat dan Administrasi", "lane": "lane_dokter" },
{ "id": "lc", "type": "linkCatch", "name": "Pelayanan Obat dan Administrasi", "lane": "lane_apotek" }
```
Full worked examples: `examples/klinik-pratama.spec.json` (lanes, black-box pool, boundary timers/error, link events, inclusive join) and
`examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, message event, annotation, send/receive/script/business-rule tasks).
