# Changelog

English | [Bahasa Indonesia](CHANGELOG.id.md)

Format follows [Keep a Changelog](https://keepachangelog.com/). Versions follow [SemVer](https://semver.org/) with a pre-release tag.

## 0.4.0-alpha - 2026-11-29
Release that simplifies conversion and file naming.

### Removed (on request)
- `.bpmn` -> `.bpm` conversion; `convert.py` is now `.bpm` -> `.bpmn` only and rejects the reverse with exit 2.
- Embedded Bizagi data in `.bpmn` (`--no-embed` is gone because the `.bpmn` is always plain), the experimental sidecar (`--keep-source` / `--use-source`), `bpmnlib/sidecar.py`, `bpmnlib/zdict.py`, `make_zdict.py`, the pool-band warning, and the round-trip tests.
- The convert `bpm_io.py` is now reader-only (788 -> about 180 lines); converted `.bpmn` no longer declares the `bizagi` namespace. Batch only processes `.bpm`.

### Changed
- `build.py` file names: `BPM (Bizagi) - [title].bpm`, `BPMN (all) - [title].bpmn`, `Pratinjau - [title].png`; forbidden characters in the title become `-`, spaces are kept.
- Conversion writes `BPMN (all) - [title].bpmn`; the title is the source name without the `BPM (Bizagi) - ` prefix (batch does it automatically).
- `SKILL.md`, `references/`, and both READMEs updated; `selftest.py` updated (file-name test, `.bpmn` -> `.bpm` rejected, `.bpm`-only batch).

## 0.3.0-alpha - 2026-11-29
Token-saving release. No feature was removed; behaviour, file formats, and exit codes are unchanged.

### Changed
- `SKILL.md` shrank from 15.4 KB (142 lines) to about 8 KB (79 lines); `description` shortened from 1,065 to about 560 characters with the same triggers.
- Flows A/B/C stay complete in `SKILL.md`. The script/flag table, round-trip notes, conversion feature table, experimental sidecar, and known limits moved to
  `references/skrip-dan-batas.md` (new), read only when needed.
- `build.py` and `check.py`: INFO items are summarised per code (arrow crossings stay detailed) and identical items are not printed again for the second format; new `--verbose` flag shows all of them.
  `validate.format_report` takes `verbose` and `seen`. ERROR and WARN stay in full.

## 0.2.0-alpha - 2026-11-29
Language release: the whole skill is now written in Indonesian. No change to behaviour, logic, file formats, or exit codes.

### Changed
- `SKILL.md` (including `description`) and the five files in `references/` were rewritten in Indonesian; section numbers and technical content are unchanged.
- All Python scripts: comments, docstrings, `--help` text, and message sentences (NOTE, WARN, validator report, summaries, `verify.py` differences, `--inspect` output) are in Indonesian.
- Keywords the pieces use to recognise each other stay in English: `NOTE:`, `WARN:`, `ERROR`, `INFO`, `VERIFY:`, `GEOMETRY: untouched`, `CHANGED`, `ASK`, `ASK_USER`, `DECISION`, validator codes (e.g. `overlap-flows`), CLI flag names, and the `collapsed` / `expanded` values.
- `selftest.py`: test labels in Indonesian; output matching adjusted (`tidak ada yang perlu diubah`, `saling bertumpuk`).
- A few output labels changed: `written:` -> `ditulis:`, `preview:` -> `pratinjau:`, `SUMMARY` -> `RINGKASAN`.

### Notes
- AST comparison against v0.1.0-alpha: the code structure of every script is identical (only strings and comments differ). `selftest.py` passes.
- `README.md` and `README.id.md` only had their version number bumped.

## 0.1.0-alpha - 2026-11-17
First public release of `bpmn-tools`, the merged successor of the former `create-bpmn` and `bpm-bpmn-convert` skills.

### Added
- **Create** a BPMN diagram from a case study (spec JSON -> `.bpm` / `.bpmn`) with validation, automatic layout and a PNG preview.
- **Edit / validate** existing `.bpm` / `.bpmn`: `check.py` (validate, preview, `--dump-spec`, `--against ORIGINAL`) and `bpm_edit.py`
  (layout-preserving edits that compare geometry with the input after every edit).
- **Convert** `.bpm` <-> `.bpmn` with no layout change (bounds, waypoints and labels are copied). Bizagi-only data is embedded in
  `<bpmn:extensionElements>`, so `.bpm -> .bpmn -> .bpm` returns an identical `Diagram.xml`. Asks the user how a sub-process is represented
  (collapsed drill-down or expanded). A built-in `VERIFY` runs after every conversion.
- Batch conversion (files, folders, `.zip`, per-file sub-process choice, optional result `.zip`).
- Shared zlib dictionary for embedded data (about 35% smaller `.bpmn` on the samples).
- `bpm_repair.py`: repairs `.bpm` files written by pre-release builds (Bizagi error `There is an error in XML document (2, 2)`).
- Experimental, off by default: `--keep-source` / `--use-source` sidecar (unverified in Bizagi).
- `scripts/selftest.py`: regression suite across create, convert, edit, batch, sidecar and file-format checks.
- Repository files: bilingual README and CHANGELOG (EN/ID), MIT `LICENSE`, `.gitignore`, `requirements.txt`, example preview image.

### Fixed (found by opening generated files in Bizagi Modeler and comparing them with a `.bpm` Bizagi exported itself)
- `.bpm` opens in Bizagi: `ExtendedAttributeValues.xml` uses `DiagramAttributeValues` / `ElementAttributeValues` for the visible pool,
  top-level activities and top-level transitions; `BPSimData.xml` is Bizagi's bpsim scenario shell.
- GUID ids: both writers (`create`, `convert`) replace every non-GUID id with a GUID everywhere it is referenced; a sub-process keeps
  `ActivitySet/@Id == Activity/@Id`. `verify.py` and the sidecar pair elements by kind/name/bounds when ids differ.
- Routing without arrows on top of each other: port-based route candidates, only valid routes scored, overlap penalised also between arrows
  that share a node, crossings between such arrows cost more, branch-and-bound keeps layout time low. On the examples: overlaps 3 -> 0 (clinic),
  1 -> 0 (KRS case); crossings 1 -> 0 (IT request); clinic crossings unchanged (2).
- Labels of arrows leaving a gateway no longer collide with the gateway name.
- `validate.py`: `overlap-flows` also reports arrows that share a node.

### Known gaps
- Not run systematically inside Bizagi / bpmn.io (structural and round-trip tests only).
- Data objects/stores and several event kinds are not written to `.bpm` (no verified Bizagi form).
- The `.bpm` package layout is checked against one Bizagi-exported file; no Bizagi-made sample is stored in `tests/samples`.
