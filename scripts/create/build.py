#!/usr/bin/env python3
"""Membuat .bpm dan/atau .bpmn dari spec JSON, memvalidasi, dan merender pratinjau.

  python build.py spec.json --out outdir [--formats bpm,bpmn] [--name FileBase] [--tiles 2] [--no-preview]
                 [--lane-order best|auto|given] [--no-single-start-end] [--verbose]

Nama berkas hasil (judul = --name atau nama di spec):
  BPM (Bizagi) - [judul].bpm | BPMN (all) - [judul].bpmn | Pratinjau - [judul].png

Kode keluar: 0 = tanpa error, 1 = masih ada error validasi, 2 = spec/model tidak dapat dibuat.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bpmnlib import bpm_io, bpmn_io, layout, model, render, validate  # noqa: E402

PREFIX = {'bpm': 'BPM (Bizagi)', 'bpmn': 'BPMN (all)'}


def judul_berkas(teks):
    """Judul aman untuk nama berkas: karakter terlarang di Windows/macOS diganti '-', spasi berulang dipadatkan."""
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '-', str(teks or '')).strip()
    t = re.sub(r'\s+', ' ', t).strip(' .')
    return t or 'diagram'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('--out', default='.')
    ap.add_argument('--formats', default='bpm,bpmn')
    ap.add_argument('--name')
    ap.add_argument('--tiles', type=int, default=1)
    ap.add_argument('--no-preview', action='store_true')
    ap.add_argument('--lane-order', choices=['best', 'auto', 'given'])
    ap.add_argument('--no-single-start-end', action='store_true')
    ap.add_argument('--verbose', action='store_true', help='rinci semua butir INFO dan ulangi laporan per format')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    try:
        with open(a.spec, encoding='utf-8') as fh:
            spec = json.load(fh)
        m = model.from_spec(spec)
    except Exception as e:  # noqa: BLE001
        print('SPEC ERROR:', e)
        return 2
    if a.lane_order:
        m.options['lane_order'] = a.lane_order
    if a.no_single_start_end:
        m.options['single_start_end'] = False
    judul = judul_berkas(a.name or spec.get('name') or 'diagram')
    pre = validate.validate(m, geometry=False)
    hard = [i for i in pre if i['level'] == validate.ERR]
    seen = None if a.verbose else set()
    print('== pemeriksaan struktur ==')
    print(validate.format_report(pre, verbose=a.verbose, seen=seen))
    if hard:
        print('\nPerbaiki dulu butir ERROR pada spec (tidak ada berkas yang ditulis).')
        return 1
    rc = 0
    for fmt in [f.strip() for f in a.formats.split(',') if f.strip()]:
        mm = layout.layout_copy(m, expand_subprocess=(fmt == 'bpmn'))
        issues = validate.validate(mm)
        print('\n== %s ==' % fmt)
        print(validate.format_report([i for i in issues if i['level'] != validate.INFO or i['code'] == 'crossing'],
                                     verbose=a.verbose, seen=seen))
        path = os.path.join(a.out, '%s - %s.%s' % (PREFIX.get(fmt, fmt.upper()), judul, fmt))
        if fmt == 'bpm':
            notes = bpm_io.write_bpm(mm, path)
            for n in notes:
                print('NOTE:', n)
        else:
            bpmn_io.write_bpmn(mm, path)
        print('ditulis:', path)
        if any(i['level'] == validate.ERR for i in issues):
            rc = 1
        if not a.no_preview and fmt == a.formats.split(',')[0].strip():
            png = os.path.join(a.out, 'Pratinjau - %s.png' % judul)
            render.render(mm, png, tiles=a.tiles)
            print('pratinjau:', png if a.tiles == 1 else png.replace('.png', '_N.png'))
    return rc


if __name__ == '__main__':
    sys.exit(main())
