#!/usr/bin/env python3
"""Memvalidasi (dan opsional membuat pratinjau) .bpm / .bpmn / spec .json yang sudah ada.

  python check.py file.bpm [--preview out.png] [--tiles 2] [--relayout] [--no-single-start-end] [--dump-spec spec.json] [--verbose]
                   [--against original.bpm]   (sekaligus memeriksa bahwa tidak ada yang bergeser dari berkas asli)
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
        raise SystemExit('ekstensi tidak didukung: ' + ext)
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
    ap.add_argument('--against', metavar='ORIGINAL', help='bandingkan juga geometri dengan ORIGINAL (tidak boleh ada yang bergeser)')
    ap.add_argument('--verbose', action='store_true', help='rinci semua butir INFO')
    ap.add_argument('--dump-spec', help='tulis spec .json yang dapat diedit (tanpa geometri) untuk build.py')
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
        print('spec ditulis:', a.dump_spec)
    issues = validate.validate(m)
    print(validate.format_report(issues, verbose=a.verbose))
    print('pool: %s | node: %d | flow: %d | message flow: %d' % (
        [p['name'] + (' (black-box)' if p['blackbox'] else '') for p in m.pools], len(m.nodes), len(m.flows), len(m.mflows)))
    if a.preview:
        render.render(m, a.preview, tiles=a.tiles)
        print('pratinjau:', a.preview)
    return 1 if any(i['level'] == validate.ERR for i in issues) else 0


if __name__ == '__main__':
    sys.exit(main())
