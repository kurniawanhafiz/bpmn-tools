# Layout engine & validator

## How the layout works (`bpmnlib/layout.py`)
1. **Layers (columns):** longest path from the start events. Loop-back edges are detected (DFS) and ignored for layering.
   Link-event pairs add a *virtual* edge throw→catch so the second part of the diagram lands to the right of the first.
2. **Rows (slots) per lane:** a node tries the row of its main predecessor (straight arrows); the exception branch of a
   boundary event prefers the row below its host; conflicts shift to the nearest free row; long straight runs are kept free
   of other nodes. Lane height grows with the number of rows.
3. **Columns are as wide as their widest node + margin**, events/gateways give narrow columns.
4. **Routing:** each sequence flow leaves from a *port* (E/S/N centre of the source, W as a last resort) and enters at a port of the
   target (W/N/S centre, E last). A 20 px stub is kept straight at both ends, then the two stub ends are joined by an orthogonal
   route (straight, L, Z, or a U with a track above/below). Only valid routes are scored (right direction at both ends, never through
   its own source/target). Cost = passing through a node (500) + crossing another arrow (40; 25 when the two arrows share a node) +
   running on top of another arrow (120; 60 when they share a node) + bends + length + port preference. Short edges are routed first,
   so loop-backs adapt to the straight arrows. When the best centre-port route still crosses or overlaps something, richer shapes and
   **shifted ports** (a task/sub-process side offers two extra points at +-14 px / +-22 px) are tried, so two arrows can enter the same
   side without sharing a segment. Candidates are scored in order of their static cost and the search stops as soon as that lower bound
   reaches the best full cost. Labels of arrows leaving a gateway go below a horizontal arrow / left of an upward one (the gateway name
   sits above-right of the diamond).
5. Message flows: vertical from the node's top/bottom border to the black-box pool (x chosen to avoid crossings).
   Black-box pools stack above (default) or below the white pools. Artifacts are put next to their node in a free spot.
6. `.bpm` uses collapsed sub-processes (120×80) with contents on a drill-down page; `.bpmn` expands them in place.

`build.py` lays out a *copy* of the model per format, so `.bpm` and `.bpmn` may differ slightly (sub-processes).

## Improving a result
| symptom | fix |
|---|---|
| many crossings between lanes | the default `lane_order: "best"` already compares your order with an optimised one; also try reordering `pools[].lanes` yourself so busy neighbours are adjacent (a hand-tuned order often beats `auto`) |
| one task sits oddly high/low in its lane | node `"slot": n` hint |
| a node is in the wrong column | node `"layer": n` hint (rare) |
| diagram very wide | normal for long, linear processes (one column per step); consider splitting with link events only if the soal asks |
| a crossing that cannot be removed (e.g. an early-exit arrow to the single End) | keep it, state the count in the reply |

## Validator codes (`bpmnlib/validate.py`, run by `build.py`, `check.py`)
ERROR (must fix): `start-count`, `end-count` (single start/end rule), `start-flow`, `end-flow`, `boundary-flow`,
`link-flow`, `dangling`, `link-pair` (link throw/catch must pair in one pool), `eventbased`, `seq-cross-pool`,
`msg-same-pool`, `task-name`, and geometry errors `overlap`, `lane`, `pool-bounds`, `no-points`, `endpoint`, `through-node`.
WARN (review): `gateway-mixed`, `gateway-useless`, `flow-label` (unlabelled flow out of an X/O split),
`gateway-name` (split without a name), `non-interrupting-join` (non-interrupting branch rejoins through a parallel join),
`blackbox-unused`, `diagonal`, `overlap-flows` (any two arrows sharing a segment longer than 8 px, also arrows that share a node).
INFO: `crossing` (arrow crossings, counted in the summary), `msg-crossings`, `task-name` (not verb+object),
`task-type` (Manual task mentions a system), `send-no-msg`, `recv-no-msg`.

Exit codes: `build.py` 0 ok / 1 errors remain / 2 spec cannot be loaded; `check.py` 1 on errors.

## `.bpmn` output (`bpmnlib/bpmn_io.py`)
Plain BPMN 2.0 (`bpmn:` MODEL namespace) + BPMNDI shapes/edges with absolute coordinates, `collaboration` with participants
(black box = participant without `processRef`), `laneSet` per process, `messageFlow` in the collaboration, boundary events with
`attachedToRef` and `cancelActivity="false"` for non-interrupting, link events as `linkEventDefinition name=…`, expanded
sub-processes with nested DI, annotations/associations, data object/store references. No vendor extensions. Opens in bpmn.io and
Camunda Modeler (draw.io is not a target). Bizagi's own `.bpmn` export adds `extensionElements` and a hidden "Main Process"
participant — the reader ignores both.
Lane shapes start at `pool.x + 30` in `.bpmn` (bpmn.io header width) but at `pool.x + 50` in `.bpm`.

## Converting
Not done by this skill any more: plain `.bpm` ⇄ `.bpmn` conversion (positions and arrows untouched, Bizagi data kept for the
round trip) is the convert flow (`scripts/convert/convert.py`, see SKILL.md flow C and `references/convert-format-notes.md`).
`check.py file.bpm --dump-spec spec.json` dumps an editable spec.
