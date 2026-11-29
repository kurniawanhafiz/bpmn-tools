#!/usr/bin/env python3
"""Bandingkan dua berkas diagram (.bpm / .bpmn) pada struktur DAN geometri.

  python verify.py a.bpm b.bpmn [--tol 0.1] [--geometry-only]

Exit 0 = identik (elemen, nama/tipe, bounds bentuk, dan waypoints panah sama), 1 = ada selisih.
Dipakai convert.py untuk membuktikan bahwa konversi tidak mengubah diagram.
"""
import argparse
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bpmnlib import bpm_io, bpmn_io  # noqa: E402


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.bpm':
        return bpm_io.read_bpm(path)
    if ext == '.bpmn':
        return bpmn_io.read_bpmn(path)
    raise SystemExit('ekstensi tidak didukung: ' + ext)


def normalize_ids(m):
    """Salinan model dengan setiap id dilewatkan pada aturan id BPMN (dipakai saat .bpmn tidak membawa data Bizagi,
    karena id BPMN harus berupa nama XML yang valid, mis. GUID yang diawali angka diberi awalan 'Id_')."""
    x = bpmn_io.xid
    c = copy.deepcopy(m)
    c.nodes = {x(k): v for k, v in c.nodes.items()}
    for k, n in c.nodes.items():
        n['id'] = k
        if n.get('attached_to'):
            n['attached_to'] = x(n['attached_to'])
        if n.get('lane'):
            n['lane'] = x(n['lane'])
        if n.get('pool') and n['pool'] != 'sub':
            n['pool'] = x(n['pool'])
        if n.get('children') is not None:
            n['children'] = normalize_ids(n['children'])
    for p in c.pools:
        if p['id'] != 'sub':
            p['id'] = x(p['id'])
        for l in p['lanes']:
            l['id'] = x(l['id'])
    for f in c.flows + c.mflows + c.assocs:
        f['id'], f['from'], f['to'] = x(f['id']), x(f['from']), x(f['to'])
    return c


def _geo_diff(a, b, keys, tol):
    return any(abs(float(a[k]) - float(b[k])) > tol for k in keys if a.get(k) is not None and b.get(k) is not None) \
        or ((a.get('x') is None) != (b.get('x') is None))


def _pts_diff(p, q, tol):
    p, q = p or [], q or []
    return len(p) != len(q) or any(abs(a[0] - b[0]) > tol or abs(a[1] - b[1]) > tol for a, b in zip(p, q))


def _id_map(a, b):
    """Penulis .bpm mengganti id yang bukan GUID (mis. id dari .bpmn polos) dengan GUID baru, karena Bizagi hanya menerima
    id berbentuk GUID. Pasangkan lagi elemen-elemen itu (kind + nama + bounds, lalu kind + nama) agar dibandingkan, bukan dilaporkan hilang."""
    mp = {}
    for x, y in zip(a.pools, b.pools):
        if x['id'] != y['id']:
            mp[y['id']] = x['id']
        for l1, l2 in zip(x['lanes'], y['lanes']):
            if l1['id'] != l2['id']:
                mp[l2['id']] = l1['id']
    ua = [k for k in a.nodes if k not in b.nodes]
    ub = [k for k in b.nodes if k not in a.nodes]
    if ua and ub:
        for key in (lambda n: (n['kind'], n.get('sub'), n.get('name') or '', round(n.get('x') or 0), round(n.get('y') or 0),
                               round(n.get('w') or 0), round(n.get('h') or 0)),
                    lambda n: (n['kind'], n.get('sub'), n.get('name') or '')):
            pool = {}
            for k in ua:
                pool.setdefault(key(a.nodes[k]), []).append(k)
            for k in list(ub):
                cand = pool.get(key(b.nodes[k]))
                if cand:
                    mp[k] = cand.pop(0)
                    ua.remove(mp[k])
                    ub.remove(k)
    return mp


def compare(a, b, tol=0.1, where='', skip_artifacts=(), geometry_only=False):
    """geometry_only: abaikan nama/tipe/label/lane; hanya keberadaan elemen, bounds, dan waypoints yang dibandingkan."""
    d = []
    w = where + ': ' if where else ''
    pa, pb = a.pools, b.pools
    if not geometry_only and [p['name'] for p in pa] != [p['name'] for p in pb]:
        d.append('%spool berbeda: %s vs %s' % (w, [p['name'] for p in pa], [p['name'] for p in pb]))
    for x, y in zip(pa, pb):
        if x['blackbox'] != y['blackbox']:
            d.append('%spool %r: penanda black-box berbeda' % (w, x['name']))
        if x.get('x') is not None and _geo_diff(x, y, 'xywh', tol):
            d.append('%spool %r: bounds (%s,%s,%s,%s) vs (%s,%s,%s,%s)' % (w, x['name'], x['x'], x['y'], x['w'], x['h'],
                                                                         y['x'], y['y'], y['w'], y['h']))
        if not geometry_only and [l['name'] for l in x['lanes']] != [l['name'] for l in y['lanes']]:
            d.append('%spool %r: lane berbeda' % (w, x['name']))
        for l1, l2 in zip(x['lanes'], y['lanes']):
            if l1.get('y') is not None and l2.get('y') is not None and _geo_diff(l1, l2, 'yh', tol):
                d.append('%slane %r: y/tinggi berbeda' % (w, l1['name']))
    idm = _id_map(a, b)
    r = lambda i: idm.get(i, i)  # noqa: E731
    na = {k: v for k, v in a.nodes.items() if not (v['kind'] == 'artifact' and v['sub'] in skip_artifacts)}
    nb = {r(k): dict(v, attached_to=r(v.get('attached_to')) if v.get('attached_to') else v.get('attached_to'),
                     lane=r(v.get('lane')) if v.get('lane') else v.get('lane'))
          for k, v in b.nodes.items() if not (v['kind'] == 'artifact' and v['sub'] in skip_artifacts)}
    b_flows = [dict(f, **{'from': r(f['from']), 'to': r(f['to'])}) for f in b.flows]
    b_mflows = [dict(f, **{'from': r(f['from']), 'to': r(f['to'])}) for f in b.mflows]
    b_assocs = [dict(f, **{'from': r(f['from']), 'to': r(f['to'])}) for f in b.assocs]
    for k in na.keys() - nb.keys():
        d.append('%selemen tidak ada di berkas ke-2: %r (%s)' % (w, na[k].get('name') or k, k))
    for k in nb.keys() - na.keys():
        d.append('%selemen tidak ada di berkas ke-1: %r (%s)' % (w, nb[k].get('name') or k, k))
    for k in na.keys() & nb.keys():
        x, y = na[k], nb[k]
        label = x.get('name') or k
        for f in (() if geometry_only else ('name', 'kind', 'sub', 'role', 'trigger', 'attached_to', 'link')):
            if (x.get(f) or None) != (y.get(f) or None):
                d.append('%s%r: %s %r vs %r' % (w, label, f, x.get(f), y.get(f)))
        if not geometry_only and x['role'] == 'boundary' and bool(x.get('interrupting', True)) != bool(y.get('interrupting', True)):
            d.append('%s%r: penanda interrupting berbeda' % (w, label))
        if not geometry_only and x['kind'] != 'artifact' and (x.get('lane') or None) != (y.get('lane') or None) and \
                (a.pool(x.get('pool')) or {}).get('lanes'):
            d.append('%s%r: lane berbeda (%s vs %s)' % (w, label, x.get('lane'), y.get('lane')))
        if _geo_diff(x, y, 'xywh', tol):
            d.append('%s%r: bounds (%s,%s,%s,%s) vs (%s,%s,%s,%s)' % (w, label, x.get('x'), x.get('y'), x.get('w'),
                                                                     x.get('h'), y.get('x'), y.get('y'), y.get('w'), y.get('h')))
        if x['kind'] == 'subprocess':
            ca, cb = x.get('children'), y.get('children')
            if (ca is not None and ca.nodes) or (cb is not None and cb.nodes):
                d += compare(ca, cb, tol, '%ssub-process %r' % (w, label), geometry_only=geometry_only)
    for title, la, lb_, kf in (('flow', a.flows, b_flows, (lambda f: (f['from'], f['to'])) if geometry_only else
                                (lambda f: (f['from'], f['to'], f.get('label') or ''))),
                               ('message flow', a.mflows, b_mflows, lambda f: (f['from'], f['to'])),
                               ('association', a.assocs, b_assocs, lambda f: (f['from'], f['to']))):
        da, db = {}, {}
        for f in la:
            da.setdefault(kf(f), []).append(f)
        for f in lb_:
            db.setdefault(kf(f), []).append(f)
        for k in da.keys() - db.keys():
            if not (title == 'association' and any(n in skip_artifacts for n in ())):
                d.append('%s%s tidak ada di berkas ke-2: %s' % (w, title, k))
        for k in db.keys() - da.keys():
            d.append('%s%s tidak ada di berkas ke-1: %s' % (w, title, k))
        for k in da.keys() & db.keys():
            if len(da[k]) != len(db[k]):
                d.append('%s%s %s: jumlah berbeda' % (w, title, k))
            for f1, f2 in zip(da[k], db[k]):
                if _pts_diff(f1.get('points'), f2.get('points'), tol):
                    d.append('%s%s %s: waypoints berbeda' % (w, title, k))
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('a')
    ap.add_argument('b')
    ap.add_argument('--tol', type=float, default=0.1)
    ap.add_argument('--geometry-only', action='store_true',
                    help='abaikan nama/tipe/label; bandingkan hanya keberadaan elemen, bounds, dan waypoints')
    ar = ap.parse_args()
    d = compare(load(ar.a), load(ar.b), ar.tol, geometry_only=ar.geometry_only)
    if d:
        print('DIFFERENT (%d):' % len(d))
        for x in d[:60]:
            print(' -', x)
        return 1
    print('IDENTICAL: elemen, bounds, dan waypoints sama' if ar.geometry_only else
          'IDENTICAL: elemen, nama, tipe, bounds, dan waypoints sama')
    return 0


if __name__ == '__main__':
    sys.exit(main())
