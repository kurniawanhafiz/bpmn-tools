#!/usr/bin/env python3
"""Convert Bizagi .bpm <-> standard .bpmn without touching the diagram.

  python convert.py in.bpm  out.bpmn --subprocess collapsed|expanded   (flag only needed if a sub-process exists)
  python convert.py in.bpmn out.bpm
  python convert.py --inspect file.bpm|file.bpmn
  python convert.py --outdir OUT  a.bpm b.bpmn folder/ archive.zip  [--subprocess M] [--subprocess-for NAME=M ...] [--zip out.zip]

Options
  --no-embed        .bpm -> .bpmn: do not embed the Bizagi-only data (plain .bpmn; converting back cannot restore it)
  --no-verify       skip the re-read comparison after writing
  --keep-source     EXPERIMENTAL, .bpmn -> .bpm: store the original .bpmn inside the .bpm (zip member BpmnSource/original.bpmn)
  --use-source      EXPERIMENTAL, .bpm -> .bpmn: restore timer durations, flow conditions, documentation, data objects/stores
                    from that stored source (unverified in Bizagi, see bpmnlib/sidecar.py)
  --outdir DIR      batch mode: every source is converted to the other format into DIR (sources: files, folders, .zip)
  --subprocess-for  batch: per-file sub-process choice, NAME = file name or stem, e.g. klinik.bpm=collapsed
  --zip FILE        batch: also bundle the results in FILE

Exit codes: 0 ok | 1 converted but VERIFY found differences | 2 bad input | 3 a decision is needed (sub-process)
No layout is ever computed: bounds and waypoints are copied from the source file.
"""
import argparse
import os
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bpmnlib import bpm_io, bpmn_io, sidecar  # noqa: E402
from verify import compare, load, normalize_ids  # noqa: E402


def subprocesses(m, prefix=''):
    out = []
    for n in m.nodes.values():
        if n['kind'] == 'subprocess':
            out.append(prefix + (n.get('name') or n['id']))
            if n.get('children') is not None:
                out += subprocesses(n['children'], prefix + (n.get('name') or n['id']) + ' > ')
    return out


def inspect(path):
    m = load(path)
    kinds = {}
    for n in m.nodes.values():
        key = n['kind'] + (':' + n['sub'] if n.get('sub') else '') + (':' + n['role'] if n.get('role') else '')
        kinds[key] = kinds.get(key, 0) + 1
    print('file        :', os.path.basename(path))
    print('pools       :', [p['name'] + (' (black-box)' if p['blackbox'] else '') + ' lanes=%d' % len(p['lanes'])
                          for p in m.pools])
    print('elements    : %d  %s' % (len(m.nodes), dict(sorted(kinds.items()))))
    print('flows       : %d sequence, %d message, %d association' % (len(m.flows), len(m.mflows), len(m.assocs)))
    subs = subprocesses(m)
    print('sub-process :', subs if subs else 'none')
    print('Bizagi data :', 'embedded / present (round-trip capable)' if m.bz else 'none (plain BPMN)')
    if (m.bz or {}).get('files', {}).get(sidecar.MEMBER):
        print('source      : original .bpmn is stored inside (use --use-source to restore BPMN-only data)')
    missing = sum(1 for n in m.nodes.values() if n.get('x') is None) + sum(1 for f in m.flows if not f.get('points'))
    print('geometry    :', 'complete' if not missing else '%d element(s)/flow(s) WITHOUT coordinates' % missing)
    for note in m.notes:
        print('NOTE:', note)
    if subs and path.lower().endswith('.bpm'):
        print('DECISION: sub-process present -> ask the user collapsed vs expanded before converting .bpm -> .bpmn')
    return 0


def band_check(m):
    """Bizagi's pool header band is 50 px wide (bpmn.io: 30). Warn if an element would sit inside it."""
    w = []
    for n in m.nodes.values():
        if n['kind'] == 'artifact':
            continue
        p = m.pool(n.get('pool'))
        if p and p['lanes'] and n.get('x') is not None and n['x'] < p['x'] + 50:
            w.append('%r starts inside the pool header band (x < pool.x+50); Bizagi draws that band wider than bpmn.io'
                     % (n.get('name') or n['id']))
        if p and p['lanes'] and n.get('x') is not None and n.get('lane') is None:
            w.append('%r is not inside any lane band; Bizagi decides lane membership by geometry' % (n.get('name') or n['id']))
    return w


def convert_one(src, dst, subprocess=None, embed=True, verify=True, keep_source=False, use_source=False):
    """Returns (status, lines); status in ok | diff | error | ask."""
    L = []
    se, de = os.path.splitext(src)[1].lower(), os.path.splitext(dst)[1].lower()
    if (se, de) not in (('.bpm', '.bpmn'), ('.bpmn', '.bpm')):
        return 'error', ['ERROR: supported directions are .bpm -> .bpmn and .bpmn -> .bpm (got %s -> %s)' % (se, de)]
    try:
        m = load(src)
    except Exception as ex:
        return 'error', ['ERROR: cannot read %s: %s' % (src, ex)]
    missing = [n.get('name') or n['id'] for n in m.nodes.values() if n.get('x') is None] + \
              ['flow %s' % f['id'] for f in m.flows if not f.get('points')]
    if missing:
        return 'error', ['ERROR: the source has no coordinates for: %s' % ', '.join(missing[:10]),
                         '       This tool never re-lays-out a diagram. Open the file in the source editor, save it, and retry.']
    subs = subprocesses(m)
    if se == '.bpm' and subs and not subprocess:
        return 'ask', ['ASK_USER: sub-process found: %s' % '; '.join(subs),
                       '  collapsed = keep the Bizagi look: collapsed shape, children in a drill-down plane (diagram unchanged)',
                       '  expanded  = children drawn inside the shape; the sub-process shape grows to its expanded size',
                       'Re-run with --subprocess collapsed|expanded after the user has chosen.']
    extra_notes = []
    if use_source:
        if se != '.bpm':
            extra_notes.append('--use-source only applies to .bpm -> .bpmn (ignored)')
        else:
            sidecar.restore(m, extra_notes)
    if keep_source and se != '.bpmn':
        extra_notes.append('--keep-source only applies to .bpmn -> .bpm (ignored)')
    try:
        if se == '.bpm':
            notes = bpmn_io.write_bpmn(m, dst, subprocess=subprocess or 'collapsed', embed=embed)
        else:
            extra = None
            if keep_source:
                with open(src, 'rb') as fh:
                    extra = {sidecar.MEMBER: fh.read()}
                extra_notes.append('EXPERIMENTAL: original .bpmn stored in the .bpm as %s (unverified in Bizagi; '
                                   'Bizagi drops it when the file is saved again)' % sidecar.MEMBER)
            notes = bpm_io.write_bpm(m, dst, extra_files=extra)
    except Exception as ex:
        return 'error', ['ERROR: writing %s failed: %s' % (dst, ex)]
    for n in sorted(set(notes) | set(extra_notes)):
        L.append('NOTE: ' + n)
    if de == '.bpm':
        L += ['WARN: ' + n for n in band_check(m)]
    L.append('written: ' + dst)
    if not verify:
        return 'ok', L
    try:
        out = load(dst)
    except Exception as ex:
        return 'diff', L + ['VERIFY FAILED: cannot re-read %s: %s' % (dst, ex)]
    skip = ('dataObject', 'dataStore') if de == '.bpm' else ()
    ref = normalize_ids(m) if (de == '.bpmn' and not embed) else m
    diffs = compare(ref, out, skip_artifacts=skip)
    if diffs:
        L.append('VERIFY: %d difference(s) between source and result:' % len(diffs))
        L += [' - ' + x for x in diffs[:40]]
        return 'diff', L
    L.append('VERIFY: OK - same elements, names, types, bounds and arrow waypoints as the source')
    return 'ok', L


def expand_sources(paths, tmp):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for root, _, names in os.walk(p):
                files += [os.path.join(root, n) for n in sorted(names) if n.lower().endswith(('.bpm', '.bpmn'))]
        elif p.lower().endswith('.zip'):
            with zipfile.ZipFile(p) as z:
                for info in z.infolist():
                    name = info.filename
                    if info.is_dir() or not name.lower().endswith(('.bpm', '.bpmn')) or '..' in name.split('/') \
                            or name.startswith('/'):
                        continue
                    target = os.path.join(tmp, os.path.basename(name))
                    with z.open(info) as fi, open(target, 'wb') as fo:
                        shutil.copyfileobj(fi, fo)
                    files.append(target)
        else:
            files.append(p)
    return files


def run_batch(a):
    os.makedirs(a.outdir, exist_ok=True)
    per_file = {}
    for item in a.subprocess_for or []:
        if '=' not in item or item.rsplit('=', 1)[1] not in ('collapsed', 'expanded'):
            print('ERROR: --subprocess-for expects NAME=collapsed|expanded (got %r)' % item)
            return 2
        k, v = item.rsplit('=', 1)
        per_file[k] = v
    rows, used = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        for src in expand_sources(a.paths, tmp):
            base = os.path.basename(src)
            stem, ext = os.path.splitext(base)
            dst_ext = '.bpmn' if ext.lower() == '.bpm' else '.bpm'
            name, k = stem + dst_ext, 2
            while name in used or os.path.exists(os.path.join(a.outdir, name)) and os.path.abspath(
                    os.path.join(a.outdir, name)) == os.path.abspath(src):
                name = '%s_%d%s' % (stem, k, dst_ext)
                k += 1
            used.add(name)
            dst = os.path.join(a.outdir, name)
            mode = per_file.get(base) or per_file.get(stem) or a.subprocess
            status, lines = convert_one(src, dst, mode, not a.no_embed, not a.no_verify, a.keep_source, a.use_source)
            print('== %s -> %s [%s]' % (base, name, status.upper()))
            for l in lines:
                print('  ' + l)
            rows.append((base, name, status))
    if not rows:
        print('ERROR: no .bpm/.bpmn files found in the given sources')
        return 2
    print('\nSUMMARY (%d file(s))' % len(rows))
    for base, name, status in rows:
        print('  %-6s %s%s' % (status.upper(), base, ' -> ' + name if status in ('ok', 'diff') else ''))
    ok_files = [os.path.join(a.outdir, n) for _, n, s in rows if s in ('ok', 'diff')]
    if a.zip and ok_files:
        with zipfile.ZipFile(a.zip, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in ok_files:
                z.write(f, os.path.basename(f))
        print('zip written:', a.zip)
    sts = {s for _, _, s in rows}
    return 3 if 'ask' in sts else 1 if 'diff' in sts else 2 if 'error' in sts else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*')
    ap.add_argument('--subprocess', choices=['collapsed', 'expanded'])
    ap.add_argument('--subprocess-for', action='append', metavar='NAME=MODE')
    ap.add_argument('--no-embed', action='store_true')
    ap.add_argument('--no-verify', action='store_true')
    ap.add_argument('--keep-source', action='store_true')
    ap.add_argument('--use-source', action='store_true')
    ap.add_argument('--outdir')
    ap.add_argument('--zip')
    ap.add_argument('--inspect', metavar='FILE')
    a = ap.parse_args()
    if a.inspect:
        return inspect(a.inspect)
    if a.outdir:
        return run_batch(a)
    if len(a.paths) != 2:
        ap.error('need SRC and DST (or --outdir DIR with sources, or --inspect FILE)')
    status, lines = convert_one(a.paths[0], a.paths[1], a.subprocess, not a.no_embed, not a.no_verify,
                                a.keep_source, a.use_source)
    print('\n'.join(lines))
    return {'ok': 0, 'diff': 1, 'error': 2, 'ask': 3}[status]


if __name__ == '__main__':
    sys.exit(main())
