"""Penulis dan pembaca XML BPMN 2.0 standar (.bpmn). Bekerja dengan bpmn.io, Camunda Modeler, dan
ekspor BPMN milik Bizagi sendiri (elemen ekstensi diabaikan saat membaca)."""
import re
from xml.sax.saxutils import escape, quoteattr

from lxml import etree

from .model import Model, TASKS, GATEWAYS, node_size, uid

NS_BPMN = 'http://www.omg.org/spec/BPMN/20100524/MODEL'
NS_DI = 'http://www.omg.org/spec/BPMN/20100524/DI'
NS_DC = 'http://www.omg.org/spec/DD/20100524/DC'
NS_DD = 'http://www.omg.org/spec/DD/20100524/DI'

TASK_TAG = {v: k for k, v in TASKS.items()}
GW_TAG = {v: k for k, v in GATEWAYS.items()}
EVENT_DEF = {'timer': 'timerEventDefinition', 'message': 'messageEventDefinition',
             'error': 'errorEventDefinition', 'link': 'linkEventDefinition',
             'terminate': 'terminateEventDefinition', 'signal': 'signalEventDefinition'}


def xid(i):
    i = re.sub(r'[^A-Za-z0-9_.\-]', '_', str(i))
    return i if re.match(r'[A-Za-z_]', i) else 'Id_' + i


def _q(s):
    return quoteattr(s or '')


# ===================================================================== PENULIS
def write_bpmn(m, path):
    pools_white = [p for p in m.pools if not p['blackbox']]
    proc_id = {p['id']: 'Process_' + xid(p['id']) for p in pools_white}
    part_id = {p['id']: 'Participant_' + xid(p['id']) for p in m.pools}
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<bpmn:definitions xmlns:bpmn="%s" xmlns:bpmndi="%s" xmlns:dc="%s" xmlns:di="%s" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" id="Definitions_1" '
           'targetNamespace="http://bpmn.io/schema/bpmn">' % (NS_BPMN, NS_DI, NS_DC, NS_DD)]
    ref = lambda i: part_id[i] if i in part_id else xid(i)  # noqa: E731
    out.append('  <bpmn:collaboration id="Collaboration_1">')
    for p in m.pools:
        pr = (' processRef="%s"' % proc_id[p['id']]) if not p['blackbox'] else ''
        out.append('    <bpmn:participant id="%s" name=%s%s />' % (part_id[p['id']], _q(p['name']), pr))
    for f in m.mflows:
        out.append('    <bpmn:messageFlow id="%s" name=%s sourceRef="%s" targetRef="%s" />' %
                   ('MessageFlow_' + xid(f['id']), _q(f.get('name', '')), ref(f['from']), ref(f['to'])))
    out.append('  </bpmn:collaboration>')

    dobj = []
    for p in pools_white:
        out.append('  <bpmn:process id="%s" name=%s isExecutable="false">' % (proc_id[p['id']], _q(p['name'])))
        if p['lanes']:
            out.append('    <bpmn:laneSet id="LaneSet_%s">' % xid(p['id']))
            for l in p['lanes']:
                out.append('      <bpmn:lane id="Lane_%s" name=%s>' % (xid(l['id']), _q(l['name'])))
                for n in m.nodes.values():
                    if n.get('lane') == l['id'] and n['kind'] != 'artifact':
                        out.append('        <bpmn:flowNodeRef>%s</bpmn:flowNodeRef>' % xid(n['id']))
                out.append('      </bpmn:lane>')
            out.append('    </bpmn:laneSet>')
        _write_nodes(out, m, [n for n in m.nodes.values() if n.get('pool') == p['id'] or
                              (n['kind'] == 'artifact' and _art_pool(m, n) == p['id'])], '    ', dobj)
        for f in m.flows:
            if m.nodes[f['from']].get('pool') == p['id'] or _host_pool(m, f['from']) == p['id']:
                out.append('    <bpmn:sequenceFlow id="Flow_%s" name=%s sourceRef="%s" targetRef="%s" />' %
                           (xid(f['id']), _q(f.get('label', '')), xid(f['from']), xid(f['to'])))
        for a in m.assocs:
            out.append('    <bpmn:association id="Association_%s" sourceRef="%s" targetRef="%s" />' %
                       (xid(a['id']), xid(a['from']), xid(a['to'])))
        out.append('  </bpmn:process>')

    out.append('  <bpmndi:BPMNDiagram id="BPMNDiagram_1">')
    out.append('    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="Collaboration_1">')
    for p in m.pools:
        out.append(_shape(part_id[p['id']], p['x'], p['y'], p['w'], p['h'], horizontal=True))
        for l in p['lanes']:
            out.append(_shape('Lane_' + xid(l['id']), p['x'] + 30, l['y'], p['w'] - 30, l['h'], horizontal=True))
    _di_nodes(out, m, list(m.nodes.values()), 0, 0)
    for f in m.flows:
        out.append(_edge('Flow_' + xid(f['id']), f['points'], f.get('lpos') if f.get('label') else None))
    for f in m.mflows:
        out.append(_edge('MessageFlow_' + xid(f['id']), f['points']))
    for a in m.assocs:
        if a.get('points'):
            out.append(_edge('Association_' + xid(a['id']), a['points']))
    out.append('    </bpmndi:BPMNPlane>')
    out.append('  </bpmndi:BPMNDiagram>')
    out.append('</bpmn:definitions>')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out))


def _host_pool(m, nid):
    n = m.nodes[nid]
    if n['role'] == 'boundary':
        return m.nodes[n['attached_to']].get('pool')
    return n.get('pool')


def _art_pool(m, art):
    for a in m.assocs:
        o = a['to'] if a['from'] == art['id'] else a['from'] if a['to'] == art['id'] else None
        if o in m.nodes:
            return m.nodes[o].get('pool')
    return m.pools[0]['id']


def _event_def(n, indent):
    t = n.get('trigger') or 'none'
    if t == 'none':
        return []
    tag = EVENT_DEF.get(t)
    if not tag:
        return []
    if t == 'timer' and n.get('duration'):
        return ['%s<bpmn:timerEventDefinition><bpmn:timeDuration xsi:type="bpmn:tFormalExpression">%s'
                '</bpmn:timeDuration></bpmn:timerEventDefinition>' % (indent, escape(n['duration']))]
    if t == 'link':
        return ['%s<bpmn:linkEventDefinition name=%s />' % (indent, _q((n.get('link') or n.get('name') or '').strip()))]
    return ['%s<bpmn:%s />' % (indent, tag)]


def _write_nodes(out, m, nodes, ind, dobj):
    for n in nodes:
        i = xid(n['id'])
        nm = _q(n.get('name'))
        doc = ('%s  <bpmn:documentation>%s</bpmn:documentation>\n' % (ind, escape(n['doc']))) if n.get('doc') else ''
        k = n['kind']
        if k == 'task':
            tag = TASK_TAG[n['sub']]
            body = ''
            if n['sub'] == 'script' and n.get('script'):
                body = '%s  <bpmn:script>%s</bpmn:script>\n' % (ind, escape(n['script']))
            if doc or body:
                out.append('%s<bpmn:%s id="%s" name=%s>\n%s%s%s</bpmn:%s>' % (ind, tag, i, nm, doc, body, ind, tag))
            else:
                out.append('%s<bpmn:%s id="%s" name=%s />' % (ind, tag, i, nm))
        elif k == 'gateway':
            tag = GW_TAG[n['sub']]
            extra = ' instantiate="false"' if n['sub'] == 'eventBased' else ''
            out.append('%s<bpmn:%s id="%s" name=%s%s />' % (ind, tag, i, nm, extra))
        elif k == 'event':
            tag = {'start': 'startEvent', 'end': 'endEvent', 'catch': 'intermediateCatchEvent',
                   'throw': 'intermediateThrowEvent', 'boundary': 'boundaryEvent'}[n['role']]
            extra = ''
            if n['role'] == 'boundary':
                extra = ' attachedToRef="%s"' % xid(n['attached_to'])
                if not n.get('interrupting', True):
                    extra += ' cancelActivity="false"'
            defs = _event_def(n, ind + '  ')
            if defs or doc:
                out.append('%s<bpmn:%s id="%s" name=%s%s>' % (ind, tag, i, nm, extra))
                if doc:
                    out.append(doc.rstrip('\n'))
                out.extend(defs)
                out.append('%s</bpmn:%s>' % (ind, tag))
            else:
                out.append('%s<bpmn:%s id="%s" name=%s%s />' % (ind, tag, i, nm, extra))
        elif k == 'subprocess':
            ch = n.get('children')
            out.append('%s<bpmn:subProcess id="%s" name=%s>' % (ind, i, nm))
            if doc:
                out.append(doc.rstrip('\n'))
            if ch is not None:
                _write_nodes(out, ch, list(ch.nodes.values()), ind + '  ', dobj)
                for f in ch.flows:
                    out.append('%s  <bpmn:sequenceFlow id="Flow_%s" name=%s sourceRef="%s" targetRef="%s" />' %
                               (ind, xid(f['id']), _q(f.get('label', '')), xid(f['from']), xid(f['to'])))
            out.append('%s</bpmn:subProcess>' % ind)
        elif k == 'artifact':
            if n['sub'] == 'annotation':
                out.append('%s<bpmn:textAnnotation id="%s"><bpmn:text>%s</bpmn:text></bpmn:textAnnotation>' %
                           (ind, i, escape(n.get('name', ''))))
            elif n['sub'] == 'dataObject':
                out.append('%s<bpmn:dataObjectReference id="%s" name=%s dataObjectRef="DataObject_%s" />' % (ind, i, nm, i))
                out.append('%s<bpmn:dataObject id="DataObject_%s" />' % (ind, i))
            else:
                out.append('%s<bpmn:dataStoreReference id="%s" name=%s />' % (ind, i, nm))


def _shape(eid, x, y, w, h, horizontal=False, expanded=None, label=None):
    attrs = ''
    if horizontal:
        attrs += ' isHorizontal="true"'
    if expanded is not None:
        attrs += ' isExpanded="%s"' % ('true' if expanded else 'false')
    s = '      <bpmndi:BPMNShape id="%s_di" bpmnElement="%s"%s>\n' % (eid, eid, attrs)
    s += '        <dc:Bounds x="%s" y="%s" width="%s" height="%s" />\n' % (_n(x), _n(y), _n(w), _n(h))
    if label:
        s += ('        <bpmndi:BPMNLabel><dc:Bounds x="%s" y="%s" width="%s" height="%s" /></bpmndi:BPMNLabel>\n'
              % tuple(_n(v) for v in label))
    return s + '      </bpmndi:BPMNShape>'


def _edge(eid, pts, label=None):
    s = '      <bpmndi:BPMNEdge id="%s_di" bpmnElement="%s">\n' % (eid, eid)
    for x, y in pts:
        s += '        <di:waypoint x="%s" y="%s" />\n' % (_n(x), _n(y))
    if label:
        s += ('        <bpmndi:BPMNLabel><dc:Bounds x="%s" y="%s" width="%s" height="%s" /></bpmndi:BPMNLabel>\n'
              % tuple(_n(v) for v in label))
    return s + '      </bpmndi:BPMNEdge>'


def _n(v):
    v = round(float(v), 1)
    return str(int(v)) if v == int(v) else str(v)


def _di_nodes(out, m, nodes, ox, oy):
    for n in nodes:
        if n.get('x') is None:
            continue
        i = xid(n['id'])
        x, y = n['x'] + ox, n['y'] + oy
        lab = None
        if n['kind'] in ('event', 'gateway') and n.get('name') and n.get('lb'):
            lab = (n['lb'][0] + ox, n['lb'][1] + oy, n['lb'][2], n['lb'][3])
        if n['kind'] == 'subprocess':
            expanded = n.get('children') is not None and bool(n['children'].nodes) and n['w'] > 130
            out.append(_shape(i, x, y, n['w'], n['h'], expanded=expanded))
            if expanded:
                ch = n['children']
                _di_nodes(out, ch, list(ch.nodes.values()), x, y)
                for f in ch.flows:
                    out.append(_edge('Flow_' + xid(f['id']), [(px + x, py + y) for px, py in f['points']],
                                     None))
        else:
            out.append(_shape(i, x, y, n['w'], n['h'], label=lab))


# ===================================================================== PEMBACA
def _ln(e):
    return etree.QName(e).localname


def read_bpmn(path):
    root = etree.parse(path).getroot()
    m = Model(root.get('name') or 'Diagram')
    m.options['single_start_end'] = False
    # ---- geometri DI
    shapes, edges = {}, {}
    for e in root.iter():
        if not isinstance(e.tag, str):
            continue
        t = _ln(e)
        if t == 'BPMNShape':
            b = next((c for c in e if _ln(c) == 'Bounds'), None)
            lbl = next((c for c in e if _ln(c) == 'BPMNLabel'), None)
            lb = None
            if lbl is not None:
                bb = next((c for c in lbl if _ln(c) == 'Bounds'), None)
                if bb is not None:
                    lb = tuple(float(bb.get(k)) for k in ('x', 'y', 'width', 'height'))
            if b is not None:
                shapes[e.get('bpmnElement')] = (tuple(float(b.get(k)) for k in ('x', 'y', 'width', 'height')),
                                                e.get('isExpanded'), lb)
        elif t == 'BPMNEdge':
            pts = [(float(w.get('x')), float(w.get('y'))) for w in e if _ln(w) == 'waypoint']
            lbl = next((c for c in e if _ln(c) == 'BPMNLabel'), None)
            lp = None
            if lbl is not None:
                bb = next((c for c in lbl if _ln(c) == 'Bounds'), None)
                if bb is not None:
                    lp = tuple(float(bb.get(k)) for k in ('x', 'y', 'width', 'height'))
            edges[e.get('bpmnElement')] = (pts, lp)
    # ---- participant / process
    procs = {p.get('id'): p for p in root if _ln(p) == 'process'}
    collab = next((c for c in root if _ln(c) == 'collaboration'), None)
    parts = [p for p in collab if _ln(p) == 'participant'] if collab is not None else []
    if not parts:   # tanpa <collaboration>: buat satu participant per process
        class _P:
            def __init__(self, pr):
                self.d = {'id': pr.get('id'), 'name': pr.get('name'), 'processRef': pr.get('id')}

            def get(self, k, default=None):
                return self.d.get(k, default)
        parts = [_P(pr) for pr in procs.values()]
    pool_of_proc = {}
    for part in parts:
        pid = part.get('id')
        pr = procs.get(part.get('processRef'))
        has_nodes = pr is not None and any(_ln(c) not in ('laneSet', 'documentation', 'extensionElements')
                                           for c in pr)
        has_lanes = pr is not None and any(_ln(c) == 'laneSet' and len(c) for c in pr)
        if pr is not None and not has_nodes and not has_lanes and part.get('name') == 'Main Process':
            continue   # pool bawaan tersembunyi milik Bizagi
        blackbox = pr is None or (not has_nodes and not has_lanes)
        pool = {'id': pid, 'name': part.get('name') or (pr.get('name') if pr is not None else pid),
                'blackbox': blackbox, 'lanes': [], 'position': 'top'}
        if pid in shapes:
            (x, y, w, h), _, _ = shapes[pid]
            pool.update(x=x, y=y, w=w, h=h)
        m.pools.append(pool)
        if pr is not None:
            pool_of_proc[pr.get('id')] = pool
    # ---- process
    lane_geo = {}
    for pr_id, pool in pool_of_proc.items():
        pr = procs[pr_id]
        for ls in (c for c in pr if _ln(c) == 'laneSet'):
            for ln in (c for c in ls.iter() if _ln(c) == 'lane'):
                lid = ln.get('id')
                pool['lanes'].append({'id': lid, 'name': ln.get('name') or lid,
                                      'refs': [r.text for r in ln if _ln(r) == 'flowNodeRef']})
                if lid in shapes:
                    (x, y, w, h), _, _ = shapes[lid]
                    pool['lanes'][-1].update(x=x, y=y, w=w, h=h)
        _read_scope(m, pr, pool, shapes, edges, None)
    # penentuan lane (flowNodeRef, jika tidak ada berdasarkan geometri)
    for pool in m.pools:
        for l in pool['lanes']:
            for r in l.pop('refs', []):
                if r in m.nodes:
                    m.nodes[r]['lane'] = l['id']
        for n in m.nodes.values():
            if n.get('pool') == pool['id'] and pool['lanes'] and not n.get('lane') and n.get('x') is not None:
                cy = n['y'] + n['h'] / 2
                for l in pool['lanes']:
                    if 'y' in l and l['y'] <= cy < l['y'] + l['h']:
                        n['lane'] = l['id']
    pool_ids = {p['id'] for p in m.pools}
    if collab is not None:
        for mf in (c for c in collab if _ln(c) == 'messageFlow'):
            pts, lp = edges.get(mf.get('id'), (None, None))
            m.mflows.append({'id': mf.get('id'), 'from': mf.get('sourceRef'), 'to': mf.get('targetRef'),
                             'name': mf.get('name') or '', 'points': pts})
    for mf in m.mflows:       # message flow bisa menunjuk id participant
        for k in ('from', 'to'):
            if mf[k] not in m.nodes and mf[k] not in pool_ids:
                m.notes.append('message flow %s merujuk %s yang tidak dikenal' % (mf['id'], mf[k]))
    return m


def _read_scope(m, scope, pool, shapes, edges, host):
    sub_nodes = []
    for e in scope:
        t = _ln(e)
        i = e.get('id')
        doc = next((c.text for c in e if _ln(c) == 'documentation' and c.text), '')
        n = None
        if t in TASK_TAG.values():
            sub = next(k for k, v in TASK_TAG.items() if v == t)
            n = {'kind': 'task', 'sub': sub, 'role': None, 'trigger': None}
            if sub == 'script':
                sc = next((c.text for c in e if _ln(c) == 'script'), None)
                if sc:
                    n['script'] = sc
        elif t in GW_TAG.values():
            n = {'kind': 'gateway', 'sub': next(k for k, v in GW_TAG.items() if v == t), 'role': None, 'trigger': None}
        elif t in ('startEvent', 'endEvent', 'intermediateCatchEvent', 'intermediateThrowEvent', 'boundaryEvent'):
            role = {'startEvent': 'start', 'endEvent': 'end', 'intermediateCatchEvent': 'catch',
                    'intermediateThrowEvent': 'throw', 'boundaryEvent': 'boundary'}[t]
            trig = 'none'
            n_link, dur = '', None
            for c in e:
                lc = _ln(c)
                for k, v in EVENT_DEF.items():
                    if lc == v:
                        trig = k
                        if k == 'link':
                            n_link = c.get('name') or ''
                        if k == 'timer':
                            d = next((x for x in c.iter() if _ln(x) == 'timeDuration'), None)
                            dur = d.text if d is not None else None
            n = {'kind': 'event', 'sub': None, 'role': role, 'trigger': trig}
            if trig == 'link':
                n['link'] = n_link
            if trig == 'timer' and dur:
                n['duration'] = dur
            if role == 'boundary':
                n['attached_to'] = e.get('attachedToRef')
                n['interrupting'] = e.get('cancelActivity', 'true') != 'false'
        elif t == 'subProcess':
            n = {'kind': 'subprocess', 'sub': None, 'role': None, 'trigger': None}
            ch = Model(e.get('name') or '')
            ch.pools.append({'id': 'sub', 'name': '', 'blackbox': False, 'lanes': [], 'position': 'top'})
            _read_scope(ch, e, {'id': 'sub'}, shapes, edges, i)
            n['children'] = ch
        elif t == 'textAnnotation':
            tx = next((c.text for c in e if _ln(c) == 'text'), '') or ''
            n = {'kind': 'artifact', 'sub': 'annotation', 'role': None, 'trigger': None, 'name': tx.strip()}
        elif t == 'dataObjectReference':
            n = {'kind': 'artifact', 'sub': 'dataObject', 'role': None, 'trigger': None}
        elif t == 'dataStoreReference':
            n = {'kind': 'artifact', 'sub': 'dataStore', 'role': None, 'trigger': None}
        elif t == 'sequenceFlow':
            pts, lp = edges.get(i, (None, None))
            m.flows.append({'id': i, 'from': e.get('sourceRef'), 'to': e.get('targetRef'),
                            'label': e.get('name') or '', 'points': pts, 'lpos': lp})
            continue
        elif t == 'association':
            pts, _ = edges.get(i, (None, None))
            m.assocs.append({'id': i, 'from': e.get('sourceRef'), 'to': e.get('targetRef'), 'points': pts})
            continue
        if n is None:
            continue
        n.setdefault('name', e.get('name') or '')
        if n.get('name') is None:
            n['name'] = e.get('name') or ''
        n['id'] = i
        n['pool'] = pool['id']
        if doc:
            n['doc'] = doc.strip()
        if i in shapes:
            (x, y, w, h), exp, lb = shapes[i]
            n.update(x=x, y=y, w=w, h=h)
            if lb:
                n['lb'] = lb
            if n['kind'] == 'subprocess':
                n['expanded'] = (exp == 'true')
        m.nodes[i] = n
    # koordinat anak subprocess yang diperluas menjadi relatif terhadap induknya
    for n in list(m.nodes.values()):
        if n['kind'] == 'subprocess' and n.get('children') is not None and n.get('x') is not None:
            ch = n['children']
            for c in ch.nodes.values():
                if c.get('x') is not None:
                    c['x'] -= n['x']
                    c['y'] -= n['y']
                if c.get('lb'):
                    c['lb'] = (c['lb'][0] - n['x'], c['lb'][1] - n['y'], c['lb'][2], c['lb'][3])
            for f in ch.flows:
                if f.get('points'):
                    f['points'] = [(px - n['x'], py - n['y']) for px, py in f['points']]
            n['exp'] = (n['w'], n['h'])
