#!/usr/bin/env python3
"""Konversi Bizagi .bpm <-> .bpmn standar tanpa mengubah diagram.

  python convert.py in.bpm  out.bpmn --subprocess collapsed|expanded   (flag hanya perlu bila ada sub-process)
  python convert.py in.bpmn out.bpm
  python convert.py --inspect file.bpm|file.bpmn
  python convert.py --outdir OUT  a.bpm b.bpmn folder/ archive.zip  [--subprocess M] [--subprocess-for NAME=M ...] [--zip out.zip]

Options
  --no-embed        .bpm -> .bpmn: jangan sematkan data khusus Bizagi (.bpmn polos; konversi balik tidak bisa memulihkannya)
  --no-verify       lewati perbandingan baca ulang setelah penulisan
  --keep-source     EKSPERIMENTAL, .bpmn -> .bpm: simpan .bpmn asli di dalam .bpm (anggota zip BpmnSource/original.bpmn)
  --use-source      EKSPERIMENTAL, .bpm -> .bpmn: pulihkan durasi timer, kondisi flow, dokumentasi, data object/store
                    dari sumber yang tersimpan itu (belum diverifikasi di Bizagi, lihat bpmnlib/sidecar.py)
  --outdir DIR      mode batch: setiap sumber dikonversi ke format lainnya ke dalam DIR (sumber: berkas, folder, .zip)
  --subprocess-for  batch: pilihan sub-process per berkas, NAME = nama berkas atau stem, mis. klinik.bpm=collapsed
  --zip FILE        batch: kemas juga hasilnya dalam FILE

Kode exit: 0 ok | 1 terkonversi tetapi VERIFY menemukan selisih | 2 input salah | 3 perlu keputusan (sub-process)
Layout tidak pernah dihitung: bounds dan waypoints disalin dari berkas sumber.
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
    print('berkas      :', os.path.basename(path))
    print('pool        :', [p['name'] + (' (black-box)' if p['blackbox'] else '') + ' lanes=%d' % len(p['lanes'])
                          for p in m.pools])
    print('elemen      : %d  %s' % (len(m.nodes), dict(sorted(kinds.items()))))
    print('flow        : %d sequence, %d message, %d association' % (len(m.flows), len(m.mflows), len(m.assocs)))
    subs = subprocesses(m)
    print('sub-process :', subs if subs else 'tidak ada')
    print('data Bizagi:', 'tersemat / ada (bisa bolak-balik)' if m.bz else 'tidak ada (BPMN polos)')
    if (m.bz or {}).get('files', {}).get(sidecar.MEMBER):
        print('sumber      : .bpmn asli tersimpan di dalamnya (pakai --use-source untuk memulihkan data khusus BPMN)')
    missing = sum(1 for n in m.nodes.values() if n.get('x') is None) + sum(1 for f in m.flows if not f.get('points'))
    print('geometri    :', 'lengkap' if not missing else '%d elemen/flow TANPA koordinat' % missing)
    for note in m.notes:
        print('NOTE:', note)
    if subs and path.lower().endswith('.bpm'):
        print('DECISION: ada sub-process -> tanya pengguna collapsed atau expanded sebelum konversi .bpm -> .bpmn')
    return 0


def band_check(m):
    """Pita header pool di Bizagi selebar 50 px (bpmn.io: 30). Beri peringatan bila ada elemen yang berada di dalamnya."""
    w = []
    for n in m.nodes.values():
        if n['kind'] == 'artifact':
            continue
        p = m.pool(n.get('pool'))
        if p and p['lanes'] and n.get('x') is not None and n['x'] < p['x'] + 50:
            w.append('%r dimulai di dalam pita header pool (x < pool.x+50); Bizagi menggambar pita itu lebih lebar daripada bpmn.io'
                     % (n.get('name') or n['id']))
        if p and p['lanes'] and n.get('x') is not None and n.get('lane') is None:
            w.append('%r tidak berada di dalam pita lane mana pun; Bizagi menentukan keanggotaan lane berdasarkan geometri' % (n.get('name') or n['id']))
    return w


def convert_one(src, dst, subprocess=None, embed=True, verify=True, keep_source=False, use_source=False):
    """Mengembalikan (status, lines); status salah satu dari ok | diff | error | ask."""
    L = []
    se, de = os.path.splitext(src)[1].lower(), os.path.splitext(dst)[1].lower()
    if (se, de) not in (('.bpm', '.bpmn'), ('.bpmn', '.bpm')):
        return 'error', ['ERROR: arah yang didukung hanya .bpm -> .bpmn dan .bpmn -> .bpm (diterima %s -> %s)' % (se, de)]
    try:
        m = load(src)
    except Exception as ex:
        return 'error', ['ERROR: tidak bisa membaca %s: %s' % (src, ex)]
    missing = [n.get('name') or n['id'] for n in m.nodes.values() if n.get('x') is None] + \
              ['flow %s' % f['id'] for f in m.flows if not f.get('points')]
    if missing:
        return 'error', ['ERROR: sumber tidak punya koordinat untuk: %s' % ', '.join(missing[:10]),
                         '       Alat ini tidak pernah menata ulang diagram. Buka berkas di editor asalnya, simpan, lalu coba lagi.']
    subs = subprocesses(m)
    if se == '.bpm' and subs and not subprocess:
        return 'ask', ['ASK_USER: ditemukan sub-process: %s' % '; '.join(subs),
                       '  collapsed = pertahankan tampilan Bizagi: bentuk diciutkan, anak elemen di bidang drill-down (diagram tidak berubah)',
                       '  expanded  = anak elemen digambar di dalam bentuk; bentuk sub-process membesar ke ukuran terbukanya',
                       'Jalankan ulang dengan --subprocess collapsed|expanded setelah pengguna memilih.']
    extra_notes = []
    if use_source:
        if se != '.bpm':
            extra_notes.append('--use-source hanya berlaku untuk .bpm -> .bpmn (diabaikan)')
        else:
            sidecar.restore(m, extra_notes)
    if keep_source and se != '.bpmn':
        extra_notes.append('--keep-source hanya berlaku untuk .bpmn -> .bpm (diabaikan)')
    try:
        if se == '.bpm':
            notes = bpmn_io.write_bpmn(m, dst, subprocess=subprocess or 'collapsed', embed=embed)
        else:
            extra = None
            if keep_source:
                with open(src, 'rb') as fh:
                    extra = {sidecar.MEMBER: fh.read()}
                extra_notes.append('EXPERIMENTAL: .bpmn asli disimpan di dalam .bpm sebagai %s (belum diverifikasi di Bizagi; '
                                   'Bizagi membuangnya saat berkas disimpan ulang)' % sidecar.MEMBER)
            notes = bpm_io.write_bpm(m, dst, extra_files=extra)
    except Exception as ex:
        return 'error', ['ERROR: gagal menulis %s: %s' % (dst, ex)]
    for n in sorted(set(notes) | set(extra_notes)):
        L.append('NOTE: ' + n)
    if de == '.bpm':
        L += ['WARN: ' + n for n in band_check(m)]
    L.append('ditulis: ' + dst)
    if not verify:
        return 'ok', L
    try:
        out = load(dst)
    except Exception as ex:
        return 'diff', L + ['VERIFY FAILED: tidak bisa membaca ulang %s: %s' % (dst, ex)]
    skip = ('dataObject', 'dataStore') if de == '.bpm' else ()
    ref = normalize_ids(m) if (de == '.bpmn' and not embed) else m
    diffs = compare(ref, out, skip_artifacts=skip)
    if diffs:
        L.append('VERIFY: %d selisih antara sumber dan hasil:' % len(diffs))
        L += [' - ' + x for x in diffs[:40]]
        return 'diff', L
    L.append('VERIFY: OK - elemen, nama, tipe, bounds, dan waypoints panah sama dengan sumber')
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
            print('ERROR: --subprocess-for membutuhkan NAME=collapsed|expanded (diterima %r)' % item)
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
        print('ERROR: tidak ada berkas .bpm/.bpmn pada sumber yang diberikan')
        return 2
    print('\nRINGKASAN (%d berkas)' % len(rows))
    for base, name, status in rows:
        print('  %-6s %s%s' % (status.upper(), base, ' -> ' + name if status in ('ok', 'diff') else ''))
    ok_files = [os.path.join(a.outdir, n) for _, n, s in rows if s in ('ok', 'diff')]
    if a.zip and ok_files:
        with zipfile.ZipFile(a.zip, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in ok_files:
                z.write(f, os.path.basename(f))
        print('zip ditulis:', a.zip)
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
        ap.error('butuh SRC dan DST (atau --outdir DIR beserta sumber, atau --inspect FILE)')
    status, lines = convert_one(a.paths[0], a.paths[1], a.subprocess, not a.no_embed, not a.no_verify,
                                a.keep_source, a.use_source)
    print('\n'.join(lines))
    return {'ok': 0, 'diff': 1, 'error': 2, 'ask': 3}[status]


if __name__ == '__main__':
    sys.exit(main())
