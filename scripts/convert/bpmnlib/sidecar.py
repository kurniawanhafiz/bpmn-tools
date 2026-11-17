"""EXPERIMENTAL opt-in sidecar: keep the original .bpmn inside the .bpm so BPMN-only data survives a .bpmn -> .bpm -> .bpmn trip.

  convert.py in.bpmn out.bpm --keep-source     adds the zip member  BpmnSource/original.bpmn  to the .bpm
  convert.py in.bpm  out.bpmn --use-source     restores from it: timer durations, flow conditions, documentation,
                                               data objects / data stores (+ their associations)

NOT verified in Bizagi: whether Bizagi opens a .bpm that has an extra zip member, and Bizagi drops the member when the
user saves the file again. Default is OFF; test on a copy first.
"""
import copy
import os
import tempfile

from .bpmn_io import read_bpmn

MEMBER = 'BpmnSource/original.bpmn'


def restore(m, notes):
    data = (m.bz or {}).get('files', {}).get(MEMBER)
    if not data:
        notes.append('--use-source: this .bpm has no embedded .bpmn source (nothing restored)')
        return
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'src.bpmn')
        with open(p, 'wb') as fh:
            fh.write(data)
        s = read_bpmn(p)
    cnt = {'timer': 0, 'cond': 0, 'doc': 0, 'artifact': 0}
    _restore_scope(m, s, cnt)
    notes.append('restored from embedded .bpmn source: %(timer)d timer duration(s), %(cond)d flow condition(s), '
                 '%(doc)d documentation text(s), %(artifact)d data object/store(s)' % cnt)


def _pair(m, s):
    """ids in the .bpm are GUIDs (the writer replaces the ids of a plain .bpmn), so the embedded source is matched by
    kind + name + bounds, then kind + name. Returns {bpm id: source id}."""
    mp = {i: i for i in m.nodes if i in s.nodes}
    ua = [k for k in m.nodes if k not in mp]
    ub = [k for k in s.nodes if k not in mp.values()]
    for key in (lambda n: (n['kind'], n.get('sub'), n.get('name') or '', round(n.get('x') or 0), round(n.get('y') or 0),
                           round(n.get('w') or 0), round(n.get('h') or 0)),
                lambda n: (n['kind'], n.get('sub'), n.get('name') or '')):
        pool = {}
        for k in ub:
            pool.setdefault(key(s.nodes[k]), []).append(k)
        for k in list(ua):
            cand = pool.get(key(m.nodes[k]))
            if cand:
                mp[k] = cand.pop(0)
                ua.remove(k)
                ub.remove(mp[k])
    return mp


def _restore_scope(m, s, cnt):
    idm = _pair(m, s)
    rev = {v: k for k, v in idm.items()}
    pool_rev = {y['id']: x['id'] for x, y in zip(m.pools, s.pools)}
    for i, n in m.nodes.items():
        o = s.nodes.get(idm.get(i))
        if o is None:
            continue
        if o.get('duration') and n.get('trigger') == 'timer' and not n.get('duration'):
            n['duration'] = o['duration']
            cnt['timer'] += 1
        if o.get('doc') and not n.get('doc'):
            n['doc'] = o['doc']
            cnt['doc'] += 1
        if n['kind'] == 'subprocess' and o['kind'] == 'subprocess' and n.get('children') is not None \
                and o.get('children') is not None:
            _restore_scope(n['children'], o['children'], cnt)
    by_key = {}
    for f in s.flows:
        by_key.setdefault((f['from'], f['to'], f.get('label') or ''), f)
    for f in m.flows:
        o = by_key.get((idm.get(f['from']), idm.get(f['to']), f.get('label') or ''))
        if o is not None and o.get('cond') and not f.get('cond'):
            f['cond'] = o['cond']
            cnt['cond'] += 1
    added = set()
    for i, o in s.nodes.items():
        if o['kind'] == 'artifact' and o['sub'] in ('dataObject', 'dataStore') and i not in rev and i not in m.nodes \
                and (not o.get('pool') or m.pool(pool_rev.get(o['pool'], o['pool']))):
            n = copy.deepcopy(o)
            for k in ('bz', 'bz_sig', 'bz_geo', 'bz_lb'):
                n.pop(k, None)
            if n.get('pool'):
                n['pool'] = pool_rev.get(n['pool'], n['pool'])
            m.nodes[i] = n
            added.add(i)
            cnt['artifact'] += 1
    for a in s.assocs:
        fa, ta = rev.get(a['from'], a['from']), rev.get(a['to'], a['to'])
        if (fa in added or ta in added) and fa in m.nodes and ta in m.nodes \
                and not any(x['id'] == a['id'] for x in m.assocs):
            m.assocs.append(dict({k: v for k, v in a.items() if not k.startswith('bz')}, **{'from': fa, 'to': ta}))
