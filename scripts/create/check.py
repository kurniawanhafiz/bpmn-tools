#!/usr/bin/env python3
"""Validate (and optionally preview) an existing .bpm / .bpmn / spec .json.

  python check.py file.bpm [--preview out.png] [--tiles 2] [--relayout] [--no-single-start-end] [--dump-spec spec.json]
                   [--against original.bpm]   (also checks that nothing moved compared with the original)
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bpmnlib import bpm_io, bpmn_io, layout, model, render, validate  # noqa: E402


def load(path, relayout=False):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.bpm':
        m = bpm_io.read_bpm(path)
    elif ext == '.bpmn':
        m = bpmn_io.read_bpmn(path)
    elif ext == '.json':
        m = model.load_spec(path)
        relayout = True
    else:
        raise SystemExit('unsupported extension ' + ext)
    if relayout:
        layout.layout(m)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--preview')
    ap.add_argument('--tiles', type=int, default=1)
    ap.add_argument('--relayout', action='store_true')
    ap.add_argument('--no-single-start-end', action='store_true')
    ap.add_argument('--against', metavar='ORIGINAL', help='also compare geometry with ORIGINAL (nothing may have moved)')
    ap.add_argument('--dump-spec', help='write an editable spec .json (no geometry) for build.py')
    a = ap.parse_args()
    m = load(a.file, a.relayout)
    if a.no_single_start_end:
        m.options['single_start_end'] = False
    if a.against:
        from geomcheck import geometry_unchanged
        ok, text = geometry_unchanged(a.against, a.file)
        print(('GEOMETRY vs %s: ' % os.path.basename(a.against)) + ('untouched' if ok else 'CHANGED'))
        if not ok:
            print(text)
    if a.dump_spec:
        with open(a.dump_spec, 'w', encoding='utf-8') as fh:
            json.dump(model.to_spec(m), fh, ensure_ascii=False, indent=1)
        print('spec written:', a.dump_spec)
    issues = validate.validate(m)
    print(validate.format_report(issues))
    print('pools: %s | nodes: %d | flows: %d | message flows: %d' % (
        [p['name'] + (' (black-box)' if p['blackbox'] else '') for p in m.pools], len(m.nodes), len(m.flows), len(m.mflows)))
    if a.preview:
        render.render(m, a.preview, tiles=a.tiles)
        print('preview:', a.preview)
    return 1 if any(i['level'] == validate.ERR for i in issues) else 0


if __name__ == '__main__':
    sys.exit(main())
