---
name: bpmn-tools
description: Create, edit, validate and convert BPMN business-process diagrams for Bizagi Modeler (.bpm) and standard BPMN 2.0 (.bpmn for bpmn.io and Camunda Modeler). Covers three jobs, building a diagram from a case study (soal studi kasus) given as text or PDF, editing or validating an existing file, and converting .bpm to .bpmn or back with the diagram left exactly as it is (same shapes, positions, arrows, lanes) while keeping the Bizagi-only data for the round trip. Use whenever the user asks to draw, make, fix, check or convert a BPMN or "alur proses bisnis" ("buatkan BPMN dari soal ini", "bikin diagram proses bisnis", "kasih jenis task", "perbaiki bpm gua", "ubah bpm ke bpmn", "convert bpmn ke bpm", "error validate Bizagi / link event"), mentions Bizagi, .bpm, .bpmn, bpmn.io, Camunda, swimlane, pool/lane, user/manual/service/send/receive task, boundary or link events, or uploads a .bpm/.bpmn file or a case-study PDF about a business process, even if they do not name a format or the word "skill".
metadata:
  version: "0.1.0-alpha"
---

# bpmn-tools (v0.1.0-alpha)

Targets: Bizagi Modeler (`.bpm`) and standard BPMN 2.0 (`.bpmn`; bpmn.io, Camunda Modeler). draw.io is not a target.
Reply in the user's language and tone (the typical user writes casual Indonesian: gua/lu - mirror it).
Python 3 + `lxml` (+ `matplotlib` for previews). `scripts/create/` and `scripts/convert/` each have their own `bpmnlib`; run
them as separate processes, never import both into one.

## Pick the flow first
| The user wants | Flow | What happens to the layout |
|---|---|---|
| a new diagram from a soal / description | **A. Create** | computed by the builder |
| check, fix, retype, rename, restructure an existing file | **B. Edit / validate** | small edits keep it; a rebuild recomputes it (say so) |
| the same diagram in the other format (`.bpm` <-> `.bpmn`), one file or many | **C. Convert** | never touched |
| an edited `.bpm` that they also want as `.bpmn` | **B, then C** | never rebuild just to change the format |
| a new diagram in both formats | **A** with `--formats bpm,bpmn` | both written from the same layout, no conversion needed |

## Rule priority (flows A and B)
User's prompt > the soal > course module (`references/bpmn-rules.md`) > skill defaults. On a real conflict, tell the user and ask;
never pick silently. Defaults the user confirmed (switch off only when they say so): **exactly 1 Start and 1 End event**;
**OR (inclusive) join after a non-interrupting boundary branch**; **link events only if the soal mentions a connector, and
then inside ONE pool**; message flows only when the case has message exchange with another pool; **task names = verb + object**.

## Flow A - create from scratch
1. **Format.** `.bpm` if they say Bizagi, `.bpmn` if bpmn.io/Camunda, both if asked. If unclear, **ask first**.
2. **Read the soal** with the extraction checklist in `references/bpmn-rules.md` section 1 (actors -> lanes vs black-box pools, steps,
   decisions, parallel work, timers, exceptions, loops, named connectors, message exchange). Read the PDF/text itself; do not
   work from memory of an earlier case.
3. **Decide and ask.** Choose a task type for every task with a one-line reason (table in `references/bpmn-rules.md` section 3).
   **If anything is doubtful, stop and ask before building.** Typical doubts: User vs Manual (paying cash vs in app), lane or
   black-box pool, an unnamed step, an incomplete flow, a conflict between soal and module. Use `ask_user_input_v0` for compact
   multiple-choice questions (max 3, 2-4 options), plain text for open ones; put your recommended option first. Build immediately
   only if nothing is doubtful.
4. **Write the spec JSON** (`references/spec-format.md`) with readable ids. Never write coordinates.
5. **Build:** `python scripts/create/build.py spec.json --out /mnt/user-data/outputs --formats bpm,bpmn --name <Name> [--tiles 2]`
   (the first listed format gets the PNG preview). It validates, lays out, writes the files, renders the preview.
6. **Review before delivering.** Fix every ERROR (edit the spec, rebuild). Read WARN/INFO. **View the preview PNG** (`view`) and check
   arrows do not run through tasks, lanes are sensible, labels readable. Improve the layout by reordering lanes
   (`lane_order: "best"` is the default) or `slot`/`layer` hints (`references/layout-and-validation.md`). Unavoidable crossings are
   reported honestly, not hidden.
7. **Deliver** (see Delivery). Do not claim Bizagi will open the file without warnings: it could not be run here.

## Flow B - edit / fix an existing file
- Read it first: `python scripts/create/check.py file.bpm --preview /tmp/p.png` (validates + draws). For `.bpm`, list elements with
  `python scripts/create/bpm_edit.py list file.bpm`.
- Compare with the soal if there is one; list what does not match.
- **Small changes, do directly and report them:** task types, renames/typos, flow labels, gateway type, interrupting flag
  (`scripts/create/bpm_edit.py`, which never moves anything and now **checks geometry after every edit**: it prints
  `GEOMETRY: untouched` or lists whatever moved; treat a CHANGED line as a bug and tell the user).
- **Structural changes, ask first:** adding/removing tasks, merging/splitting pools, moving elements between lanes, changing lane
  order. Do them by hand on the XML (recipes in `references/bizagi-format.md`) keeping the user's layout, or rebuild from a spec
  (`check.py in.bpm --dump-spec spec.json`, edit, `build.py`); a rebuild recomputes all positions, so say so.
- Never overwrite the user's original; write `<name>_revisi.bpm` (or `_v2`, `_v3`) and re-run `check.py <new> --against <original>`
  when nothing was supposed to move.
- If they also want the result as `.bpmn`: go to **flow C** with the revised file (do not rebuild).
- Bizagi complaint pasted by the user (Validate list / screenshot): look the message up in `references/bizagi-format.md`
  ("Bizagi behaviours"), find the cause in the file, fix it, explain cause and fix.

## Flow C - convert `.bpm` <-> `.bpmn` (diagram must not change)
**Hard rules.** (1) Never change the diagram: no re-layout, no renaming, no "fixing", no added/removed elements; if the source looks wrong, convert
it as it is and mention it afterwards. (2) Geometry is copied, not computed; with missing coordinates the script stops (exit 2), tell
the user to save the file in its own editor first. (3) Relay every `NOTE:` / `WARN:` line and the final `VERIFY:` line. (4) A sub-process
means **ask the user first**; never pick for them.

1. **Look first:** `python scripts/convert/convert.py --inspect <file>` (pools, counts, sub-processes, embedded Bizagi data, geometry complete?).
2. **Sub-process decision (`.bpm` -> `.bpmn` only).** If `--inspect` prints `DECISION` (or the converter exits 3 / prints `ASK_USER`), ask which one, naming the sub-process:
   - **collapsed**: Bizagi look kept exactly, collapsed shape, children in their own drill-down plane (bpmn.io drill-down arrow). *Diagram unchanged.*
   - **expanded**: children drawn inside the shape; the shape grows to Bizagi's expanded size and may overlap neighbours. *Visible change to the host shape.*

   Use the tappable-choice tool if available, otherwise one short sentence. `.bpmn` -> `.bpm` needs no question: a sub-process drawn expanded
   in the `.bpmn` is written collapsed (Bizagi's only verified form) and a NOTE says so. With several files ask once **per file that has one**.
3. **Convert** (outputs to `/mnt/user-data/outputs/`):
   ```
   python scripts/convert/convert.py in.bpm  OUT.bpmn --subprocess collapsed|expanded    # flag only if a sub-process exists
   python scripts/convert/convert.py in.bpmn OUT.bpm
   python scripts/convert/convert.py --outdir /mnt/user-data/outputs/converted a.bpm b.bpmn folder/ pack.zip \
        [--subprocess M] [--subprocess-for a.bpm=expanded] [--zip /mnt/user-data/outputs/converted.zip]      # batch
   ```
   Batch: each source goes to the other format; files still needing a sub-process choice are listed as `ASK` and skipped (exit 3), the rest are
   converted; ask the user for those files and run again with `--subprocess-for name=mode`.
   Every conversion is re-read and compared with its source (elements, names, types, lanes, bounds, waypoints): `VERIFY: OK` = nothing changed;
   exit 1 lists the differences, report them.
4. **Deliver** with `present_files`, then a short summary: direction, counts, sub-process choice, NOTE/WARN, VERIFY. `verify.py a b [--geometry-only]` compares any two files.

**Round trip.** `.bpm -> .bpmn` embeds the stored Bizagi XML of every element (colours, fonts, runtime properties, original ids, simulation/preference
files) in standard `<bpmn:extensionElements>`; bpmn.io and Camunda keep them, so `.bpmn -> .bpm` restores them (`.bpm -> .bpmn -> .bpm` returns an
identical `Diagram.xml`, tested). Edits made in between (move, rename, retype, add, delete) are applied, everything else is kept; new elements get Bizagi's
default look. `--no-embed` writes a plain, smaller `.bpmn` (one-way export; warn that going back cannot restore the extras). A `.bpmn` that never came
from Bizagi converts fine, the `.bpm` gets default styling.

**Experimental, off by default, only on request:** `--keep-source` (`.bpmn` -> `.bpm`) stores the original `.bpmn` inside the `.bpm`;
`--use-source` (`.bpm` -> `.bpmn`) restores timer durations, flow conditions, documentation and data objects/stores from it. Not verified that Bizagi
opens a `.bpm` with the extra file, and Bizagi drops it when the file is saved again: tell the user to test on a copy.

| Item | .bpm -> .bpmn | .bpmn -> .bpm |
|---|---|---|
| Pools, lanes, black-box pools, message flows, task types, gateways, events (incl. boundary, link), annotations | yes | yes |
| Shape bounds, waypoints, label positions, flow labels | exact | exact |
| Bizagi colours, fonts, runtime properties, ids | embedded | restored |
| Data objects / data stores | n/a | **not written** (NOTE lists them) unless `--use-source` round trip |
| Timer durations, conditions, camunda: attributes | n/a | not stored by Bizagi |

`.bpmn` -> `.bpm` warnings: Bizagi's pool header band is 50 px wide (bpmn.io 30) and lane membership is purely geometric; the script warns when an element
starts inside the band or sits outside every lane, it never moves anything. Exit codes: 0 ok, 1 differences found, 2 bad input, 3 decision needed.

## Delivery
- Save into `/mnt/user-data/outputs/`, then `present_files` (the user cannot see anything otherwise). Name files after the case.
- Reply, compact and in the user's language: for flows A/B the **table task -> type -> reason**, **assumptions and doubts**, the **validation
  summary** (errors/warnings/crossings, with the arrows that still cross), any **NOTE** from the writers; for flow C see its step 4. Then what to do next:
  - `.bpm`: open in Bizagi, click **Validate**, open Simulation View; if warnings appear, paste/screenshot them back.
  - `.bpmn`: open at bpmn.io (File -> Open) or Camunda Modeler.
- When the diagram needed a deliberate trade-off (e.g. link events vs direct arrows, long early-exit arrow), say which one you chose and offer the alternative in one line.
- Do not narrate internal tooling. Attach the preview PNG only if the user wants it or the diagram is hard to describe.

## Scripts
| script | purpose |
|---|---|
| `create/build.py spec.json --out DIR --formats bpm,bpmn` | spec -> files + validation + preview. Flags: `--lane-order best|given|auto`, `--tiles N`, `--no-preview`, `--no-single-start-end`, `--name` |
| `create/check.py file.(bpm|bpmn|json) [--preview x.png] [--dump-spec out.json] [--against ORIGINAL]` | validate / preview an existing file (`--relayout` recomputes positions); `--dump-spec` writes an editable spec; `--against` checks nothing moved |
| `create/bpm_edit.py` | layout-preserving edits of a `.bpm` (type, rename, interrupting, gateway type, flow label) + geometry check |
| `create/bpm_repair.py in.bpm [out.bpm]` | makes a `.bpm` from an older version of this skill openable in Bizagi (GUID ids, `DiagramAttributeValues`, bpsim shell); geometry untouched. Use it when Bizagi says `There is an error in XML document (2, 2)` |
| `convert/convert.py` | `.bpm` <-> `.bpmn`, `--inspect`, batch (`--outdir`), `--no-embed`, `--keep-source` / `--use-source` |
| `convert/verify.py a b [--geometry-only]` | compares two files: elements, names/types, bounds, waypoints |
| `selftest.py` | regression suite (create, convert, edit, batch, sidecar); run it after changing any script |

Pointers: `references/bpmn-rules.md` (modelling rules, task-type table, naming), `references/spec-format.md` (spec JSON), `references/bizagi-format.md`
(.bpm internals, Bizagi behaviours, unverified constructs), `references/layout-and-validation.md` (layout, validator codes, `.bpmn` details),
`references/convert-format-notes.md` (geometry mapping, embedded data format, sub-process modes). Worked examples: `examples/klinik-pratama.spec.json`
(clinic, 74 nodes), `examples/pengajuan-layanan-it.spec.json` (sub-process, event-based gateway, annotation, script/business-rule tasks); use them as
**reference for style and structure only**: every case differs, never copy a diagram. Version history: `CHANGELOG.md`.

## Known limits (state them when relevant)
- Not run inside Bizagi/bpmn.io here; the preview is an approximation and conversions are verified structurally (round trips), not in the apps. Ask the user to open the result and report. The package layout (GUID ids, `ExtendedAttributeValues`, `BPSimData`) was corrected against a `.bpm` exported by Bizagi Modeler (see `references/bizagi-format.md`); if Bizagi still refuses a file, ask for the exact message and, if possible, a small file saved by Bizagi, then compare it with `Diagram.xml` / the small XML files.
- `.bpm` constructs never seen in a real Bizagi file are written by analogy and flagged: message **throw** events, message/timer start events,
  message/terminate end events, signal events. Data objects/stores are **skipped in `.bpm`**. Timers carry no machine-readable duration in `.bpm`.
- Automatic layout (flow A) is one column per step along the longest path: long processes are wide; a few crossings can remain.
