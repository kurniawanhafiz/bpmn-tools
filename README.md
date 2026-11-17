# bpmn-tools

English | [Bahasa Indonesia](README.id.md)

![version](https://img.shields.io/badge/version-0.1.0--alpha-orange) ![license](https://img.shields.io/badge/license-MIT-blue) ![python](https://img.shields.io/badge/python-3-informational)

Create, edit, validate and convert **BPMN 2.0** business-process diagrams for **Bizagi Modeler** (`.bpm`) and standard **`.bpmn`**
(bpmn.io, Camunda Modeler). It is a [Claude skill](https://docs.claude.com/en/docs/claude-code/skills) (`SKILL.md` + scripts), and every
script also works on its own from the command line.

> **Status: alpha.** Files are verified structurally (validation, round trips, regression suite). They are not systematically tested inside
> Bizagi or bpmn.io. See [Known limits](#known-limits).

![Example preview](docs/example-preview.png)

## Contents
- [Features](#features)
- [Installation](#installation)
- [Usage with Claude](#usage-with-claude)
- [Usage from the command line](#usage-from-the-command-line)
- [The spec format](#the-spec-format)
- [How conversion works](#how-conversion-works)
- [Repository layout](#repository-layout)
- [Testing](#testing)
- [Known limits](#known-limits)
- [Changelog](#changelog) / [License](#license)

## Features
| Job | What it does |
|---|---|
| **Create** | Builds a diagram from a case study (soal studi kasus) as a small JSON spec. The builder validates it, computes the layout (pools, lanes, arrows without overlaps), writes `.bpm` and/or `.bpmn`, and renders a PNG preview. You never write coordinates. |
| **Edit / validate** | Checks an existing file (`check.py`) and makes layout-preserving edits to a `.bpm` (rename, task type, gateway type, boundary interrupting flag, flow label). Geometry is compared with the input after every edit. |
| **Convert** | `.bpm` <-> `.bpmn` with the diagram left exactly as it is: same shapes, positions, arrows, lanes. Bizagi-only data (colours, fonts, runtime properties, ids) is embedded in the `.bpmn`, so `.bpm -> .bpmn -> .bpm` returns an identical `Diagram.xml`. Single file or batch (files, folders, `.zip`). |
| **Repair** | `bpm_repair.py` makes a `.bpm` from an older build openable in Bizagi (GUID ids, attribute files). |

Supported elements: pools, lanes, black-box pools, message flows, task types (user, manual, service, send, receive, script, business rule),
exclusive / parallel / inclusive / event-based gateways, start / end / intermediate / boundary (interrupting and non-interrupting) / link events,
sub-processes, text annotations.

## Installation

Requirements: Python 3 (tested on 3.13), [`lxml`](https://lxml.de/), and `matplotlib` only if you want PNG previews.

```bash
pip install -r requirements.txt
```

### As a Claude Code skill
Clone the repository into your skills folder. The repository root is the skill folder.
```bash
git clone https://github.com/kurniawanhafiz/bpmn-tools.git ~/.claude/skills/bpmn-tools
```
Use `.claude/skills/bpmn-tools` inside a project instead of `~/.claude/skills/...` for a project-only skill.

### As a Claude.ai skill (upload)
Zip the folder so that `bpmn-tools/SKILL.md` is at the top of the archive, then upload it under *Settings -> Capabilities -> Skills*.
```bash
git clone https://github.com/kurniawanhafiz/bpmn-tools.git
zip -r bpmn-tools.zip bpmn-tools -x "bpmn-tools/.git/*"
```

### Command line only
Clone anywhere and run the scripts directly (next sections). No installation step besides the requirements.

## Usage with Claude
Once installed, just ask. The skill triggers on requests about BPMN, Bizagi, `.bpm`, `.bpmn`, swimlanes or a business-process case study.
Examples:

- "Buatkan BPMN dari soal studi kasus ini" (attach the PDF or paste the text)
- "Bikin diagram proses bisnis format Bizagi, kasih jenis task-nya"
- "Perbaiki bpm gua, Bizagi bilang error pas Validate"
- "Ubah bpm ini ke bpmn" / "convert bpmn ke bpm"
- "Create a BPMN for this order-handling process, both .bpm and .bpmn"

Behaviour worth knowing:
- If anything in the case is doubtful (user vs manual task, lane vs black-box pool, a missing step), Claude **asks before building**.
- For `.bpm -> .bpmn` with a sub-process, Claude **asks** whether to keep it collapsed (drill-down) or expand it.
- Defaults: exactly one Start and one End event, OR (inclusive) join after a non-interrupting boundary branch, link events only if the case
  mentions a connector, task names as verb + object. Tell Claude if you want something different.
- Claude replies in the language you write in.

## Usage from the command line
Paths are relative to the repository root. Add `-I` to `python3` if you run it on files you do not trust.

**Create** from a spec (see [`examples/`](examples)):
```bash
python3 scripts/create/build.py examples/pengajuan-layanan-it.spec.json --out out --formats bpm,bpmn --name Demo
# -> out/Demo.bpm, out/Demo.bpmn, out/Demo_preview.png (the preview belongs to the first listed format)
# flags: --lane-order best|given|auto  --tiles N  --no-preview  --no-single-start-end
```

**Validate / preview** an existing file:
```bash
python3 scripts/create/check.py Demo.bpm --preview preview.png
python3 scripts/create/check.py Revised.bpm --against Original.bpm      # nothing may have moved
python3 scripts/create/check.py Demo.bpm --dump-spec spec.json          # editable spec without geometry
```

**Edit** a `.bpm` without touching the layout:
```bash
python3 scripts/create/bpm_edit.py list Demo.bpm
python3 scripts/create/bpm_edit.py Demo.bpm Demo_v2.bpm rename "Tutup tiket tanpa respons" "Menutup tiket"
python3 scripts/create/bpm_edit.py Demo.bpm Demo_v2.bpm set-type "Diagnosis awal" service
# other commands: interrupting, gateway-type, label-flow   (each prints "GEOMETRY: untouched" when nothing moved)
```

**Convert**:
```bash
python3 scripts/convert/convert.py --inspect Demo.bpm                              # pools, counts, sub-processes, geometry
python3 scripts/convert/convert.py Demo.bpm Demo.bpmn --subprocess collapsed       # flag only if a sub-process exists
python3 scripts/convert/convert.py Demo.bpmn Demo_back.bpm
python3 scripts/convert/convert.py --outdir converted a.bpm b.bpmn folder/ pack.zip --zip converted.zip   # batch
python3 scripts/convert/verify.py a.bpm b.bpmn [--geometry-only]                   # compare any two files
```
Exit codes of `convert.py`: `0` ok, `1` converted but `VERIFY` found differences, `2` bad input, `3` a decision is needed (sub-process).

**Repair** a `.bpm` from an older build:
```bash
python3 scripts/create/bpm_repair.py broken.bpm fixed.bpm
```

> `scripts/create/` and `scripts/convert/` each ship their own `bpmnlib`. Run them as separate processes and never import both into one.

## The spec format
A spec is JSON describing *what* the process is: pools, lanes, nodes, flows, message flows and associations. Positions are computed.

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
Full reference: [`references/spec-format.md`](references/spec-format.md). Two larger worked examples are in [`examples/`](examples): a clinic
(lanes, black-box pool, boundary timers, link events, inclusive join) and an IT request (sub-process, event-based gateway, annotation,
script and business-rule tasks). Use them as a guide to style and structure, not to copy.

## How conversion works
- Geometry (bounds, waypoints, label positions) is **copied, never computed**. No re-layout, renaming or "fixing". If a coordinate is missing,
  the script stops with exit code 2 and asks you to save the file in its own editor first.
- `.bpm -> .bpmn` embeds the stored Bizagi XML of every element in standard `<bpmn:extensionElements>`. bpmn.io and Camunda keep it, so the
  way back restores it. Edits made in between (move, rename, retype, add, delete) are applied; new elements get Bizagi's default look.
  `--no-embed` writes a smaller plain `.bpmn` (one-way).
- Every conversion is re-read and compared with its source; `VERIFY: OK` means nothing changed.
- Sub-processes: **collapsed** keeps Bizagi's look and puts children on a drill-down plane; **expanded** draws children inside the shape, which
  grows to Bizagi's expanded size and may overlap neighbours.

| Item | .bpm -> .bpmn | .bpmn -> .bpm |
|---|---|---|
| Pools, lanes, black-box pools, message flows, task types, gateways, events, annotations | yes | yes |
| Bounds, waypoints, label positions, flow labels | exact | exact |
| Bizagi colours, fonts, runtime properties, ids | embedded | restored |
| Data objects / data stores | n/a | not written (a NOTE lists them) |
| Timer durations, conditions, `camunda:` attributes | n/a | not stored by Bizagi |

Details: [`references/convert-format-notes.md`](references/convert-format-notes.md).

## Repository layout
```
bpmn-tools/
├── SKILL.md                 skill definition and instructions for Claude
├── README.md, README.id.md  this file (EN / ID)
├── CHANGELOG.md, CHANGELOG.id.md
├── LICENSE, requirements.txt, .gitignore
├── scripts/
│   ├── create/              build.py, check.py, bpm_edit.py, bpm_repair.py, bpmnlib/
│   ├── convert/             convert.py, verify.py, make_zdict.py, bpmnlib/
│   └── selftest.py          regression suite
├── references/              modelling rules, spec format, Bizagi internals, layout and validation, conversion notes
├── assets/bpm_boilerplate/  fixed XML files that every .bpm package needs
├── examples/                two worked spec files
├── tests/samples/           sample .bpm / .bpmn pairs used by the self-test
└── docs/                    images used by the README
```

## Testing
```bash
python3 scripts/selftest.py        # prints PASS/FAIL per check, ends with ALL PASSED
```
Run it after changing any script. It covers create, convert round trips, edit, batch conversion, the experimental sidecar, GUID ids, the
Bizagi attribute files and arrow overlaps.

## Known limits
- Not run systematically inside Bizagi or bpmn.io. The preview is an approximation. Open the result in your tool and report anything odd.
  If Bizagi refuses a file, the exact message (and, if possible, a small file saved by Bizagi) is the most useful bug report.
- `.bpm` constructs never seen in a real Bizagi file are written by analogy and flagged: message **throw** events, message/timer start events,
  message/terminate end events, signal events. Data objects and stores are skipped in `.bpm`. Timers carry no machine-readable duration in `.bpm`.
- Automatic layout puts one column per step along the longest path: long processes are wide and a few crossings can remain. The validator
  reports them instead of hiding them.
- `--keep-source` / `--use-source` are experimental and off by default; Bizagi drops the extra file when the `.bpm` is saved again.
- draw.io is not a target format.

## Changelog
See [CHANGELOG.md](CHANGELOG.md) ([Bahasa Indonesia](CHANGELOG.id.md)). Current version: **0.1.0-alpha**.

## License
[MIT](LICENSE) © 2026 Kurniawan Hafiz. Bizagi is a trademark of Bizagi Ltd; Camunda is a trademark of Camunda Services GmbH. This project is
independent and not affiliated with them.
