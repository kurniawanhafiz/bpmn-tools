# Format notes - conversion (scripts/convert)

## Containers
`.bpm` = zip: `<guid>.diag` (a zip: `Diagram.xml` (XPDL 2.2), `ExtendedAttributeValues.xml`, `BPSimData.xml`, `BPSimDataResult.xml`,
`Actions.xml`), `ModelInfo.xml`, `Participants.xml`, `Preferences.bpp`, `Users/...`. `Package/@Id` = the guid of the `.diag` name.
Every file has a hidden pool "Main Process" (`BoundaryVisible="false"`); it is never shown in the `.bpmn` and is restored on the way back.

## Geometry mapping (no maths involved)
| Thing | .bpm (XPDL) | .bpmn (BPMNDI) |
|---|---|---|
| Pool | `Pool/NodeGraphicsInfo` Coordinates + Width/Height | `BPMNShape(participant)` Bounds, same numbers |
| Lane | Coordinates x=50, y relative to the pool | `BPMNShape(lane)` absolute; x = pool.x + 30 (width shrinks accordingly) |
| Element | Coordinates (top-left) + Width/Height | Bounds x/y/width/height, same numbers |
| Label | TextX/TextY/TextWidth/TextHeight | `BPMNLabel/Bounds` (written for named events/gateways) |
| Arrow | `ConnectorGraphicsInfo/Coordinates` list | `di:waypoint` list, same numbers |
Numbers are rounded to 0.1; the writer treats differences <= 0.06 as "unchanged" and then leaves the stored Bizagi XML byte-for-byte.
Lane membership: Bizagi = centre of the element inside the lane band; BPMN = `flowNodeRef`. The reader of `.bpm` derives it from geometry.

## Sub-process
Bizagi stores the collapsed shape on the parent page and the children in `ActivitySet` (own page, coordinates relative to that page).
- `collapsed`: `BPMNShape isExpanded="false"` + a second `BPMNDiagram/BPMNPlane bpmnElement="<subprocess id>"` holding the children with the **same page coordinates** (bpmn.io drill-down).
- `expanded`: shape drawn at Bizagi's `ExpandedWidth/Height`; children at host.x/y + page coordinate - 40 (the 40 px page margin Bizagi uses).
Reading back: children in their own plane = page coordinates untouched; children drawn inline = shifted back by the same 40 px and the host shape restored to its stored collapsed size (default 120x80 when it never came from Bizagi; a NOTE says so).

## Embedded Bizagi data (standard extension points, namespace `urn:bpm-bpmn-convert:bizagi:1` - a format identifier, kept unchanged on purpose)
- `collaboration/extensionElements/bizagi:package` - base64(zlib(JSON)): package header XML, hidden pool/process XML, every non-diagram file of the container.
- `.../extensionElements/bizagi:original` on participant, lane, every flow node, sequenceFlow, messageFlow, textAnnotation, association - base64(zlib(JSON), shared dictionary `bpmnlib/zdict.py`): `id` (original Bizagi id), `bz` (original element XML) and small helpers (`bz_geo`, `bz_sig`, `bz_pts`, ...) used to decide what the editor changed.
Writing back: stored XML is patched (name, endpoints, bounds/waypoints only when they differ from the stored ones). If an element's type changed (signature differs) it is regenerated and a NOTE says its Bizagi extras were reset. Elements without a payload are generated in Bizagi's own forms.

## Generated (no payload) forms and what is unverified
Generated forms mirror XML saved by Bizagi Modeler 4.x (task types, gateways incl. `GatewayType="Inclusive"`, timer/link/error/message events, boundary events with `Interrupting="false"`, annotations). Never seen in a real Bizagi file, written by analogy with a NOTE: message throw, message/timer start, message/terminate end, signal events. Not written at all: data objects/stores, loop/multi-instance markers.
Link events must pair inside one pool in Bizagi (Validate errors otherwise) - the converter does not change pools to satisfy that.

## Checks
`scripts/convert/verify.py a b [--geometry-only]` compares pools, lanes, elements (id, name, kind, type, trigger, boundary flags, lane), bounds (tol 0.1), flows (endpoints, label, waypoints), message flows, associations and sub-process children. `scripts/selftest.py` runs the round-trip suite on `tests/samples/`.

## Optional / experimental
- **Shared zlib dictionary** (`bpmnlib/zdict.py`, built by `make_zdict.py` from typical Bizagi element XML): shrinks the embedded payloads (about 35% smaller `.bpmn` on the two test samples). The reader also accepts payloads written without a dictionary. Part of the format: only regenerate on a format bump.
- **Sidecar** (`--keep-source` / `--use-source`, `bpmnlib/sidecar.py`): stores the original `.bpmn` as zip member `BpmnSource/original.bpmn` of the `.bpm` and restores timer durations, flow conditions, documentation and data objects/stores from it. Default OFF; not verified that Bizagi accepts the extra member, and Bizagi drops it when the file is saved again.
- **Batch** (`--outdir`): files, folders and `.zip` archives; sub-process choice per file (`--subprocess-for name=mode`); files that still need a choice are reported as `ASK` and skipped, the rest is converted.
- **Geometry-only compare** (`verify.py --geometry-only`, used by `bpm_edit.py` after every edit and by `check.py --against`): ignores names/types/labels, reports any moved shape, lane or arrow.
