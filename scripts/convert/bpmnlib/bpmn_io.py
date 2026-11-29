"""Pembaca dan penulis BPMN 2.0 XML standar (.bpmn) (bpmn.io, Camunda Modeler, ekspor BPMN Bizagi).

Aturan fidelitas
  * Batas bentuk, waypoint panah, dan batas label disalin persis, tidak ada layout ulang.
  * Data khusus Bizagi (XML tersimpan tiap elemen + berkas paket) disisipkan di <bpmn:extensionElements>
    standar sebagai <bizagi:original> (JSON base64+zlib). bpmn.io / Camunda mempertahankan extension element
    yang tidak dikenal, sehingga konversi .bpmn kembali ke .bpm memulihkan warna, font, properti runtime, id, ...
  * Sub-process: `collapsed` mempertahankan tampilan Bizagi (bentuk diciutkan, anak di BPMNPlane sendiri = "drill-down"
    bpmn.io); `expanded` menggambar anak di dalam bentuk (ukuran bentuk host berubah).
"""
import base64
import json
import re
import zlib
from xml.sax.saxutils import escape, quoteattr

from lxml import etree

from .model import GATEWAYS, Model, PAGE_OFFSET, SUB_DEFAULT, TASKS
from .zdict import ZDICT

NS_BPMN = 'http://www.omg.org/spec/BPMN/20100524/MODEL'
NS_DI = 'http://www.omg.org/spec/BPMN/20100524/DI'
NS_DC = 'http://www.omg.org/spec/DD/20100524/DC'
NS_DD = 'http://www.omg.org/spec/DD/20100524/DI'
NS_BZ = 'urn:bpm-bpmn-convert:bizagi:1'

TASK_TAG = {v: k for k, v in TASKS.items()}
GW_TAG = {v: k for k, v in GATEWAYS.items()}
EVENT_DEF = {'timer': 'timerEventDefinition', 'message': 'messageEventDefinition', 'error': 'errorEventDefinition',
             'link': 'linkEventDefinition', 'terminate': 'terminateEventDefinition', 'signal': 'signalEventDefinition'}
NODE_KEYS = ('bz', 'bz_sig', 'bz_geo', 'bz_lb', 'bz_set')
FLOW_KEYS = ('bz', 'bz_pts')
POOL_KEYS = ('bz', 'bz_geo', 'bz_proc', 'proc_id')
LANE_KEYS = ('bz', 'bz_geo')


def xid(i):
    i = re.sub(r'[^A-Za-z0-9_.\-]', '_', str(i))
    return i if re.match(r'[A-Za-z_]', i) else 'Id_' + i


def _q(s):
    return quoteattr(s or '')


def _n(v):
    v = round(float(v), 1)
    return str(int(v)) if v == int(v) else str(v)


def _ln(e):
    return etree.QName(e).localname


def _zc(data):
    c = zlib.compressobj(9, zlib.DEFLATED, 15, 9, zlib.Z_DEFAULT_STRATEGY, ZDICT)
    return c.compress(data) + c.flush()


def _zd(data):
    d = zlib.decompressobj(15, ZDICT)       # juga menerima aliran yang ditulis tanpa kamus
    return d.decompress(data) + d.flush()


def _pack(d, keys):
    payload = {k: d[k] for k in keys if d.get(k) is not None}
    payload['id'] = d['id']
    return base64.b64encode(_zc(json.dumps(payload, ensure_ascii=False).encode('utf-8'))).decode('ascii')


def _unpack(text):
    d = json.loads(_zd(base64.b64decode(text)).decode('utf-8'))
    for k in ('bz_geo', 'bz_lb', 'bz_sig'):
        if d.get(k) is not None:
            d[k] = tuple(d[k])
    if d.get('bz_pts') is not None:
        d['bz_pts'] = [tuple(p) for p in d['bz_pts']]
    return d


def _ext(ind, d, keys, embed):
    if not embed or not d.get('bz'):
        return []
    return ['%s<bpmn:extensionElements>' % ind, '%s  <bizagi:original>%s</bizagi:original>' % (ind, _pack(d, keys)),
            '%s</bpmn:extensionElements>' % ind]


def _tag(out, ind, tag, attrs, inner):
    if inner:
        out.append('%s<bpmn:%s %s>' % (ind, tag, attrs))
        out.extend(inner)
        out.append('%s</bpmn:%s>' % (ind, tag))
    else:
        out.append('%s<bpmn:%s %s />' % (ind, tag, attrs))


# ===================================================================== WRITER
def write_bpmn(m, path, subprocess='collapsed', embed=True):
    pools_white = [p for p in m.pools if not p['blackbox']]
    proc_id = {p['id']: 'Process_' + xid(p['id']) for p in pools_white}
    part_id = {p['id']: xid(p['id']) for p in m.pools}
    ref = lambda i: part_id[i] if i in part_id else xid(i)  # noqa: E731
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<bpmn:definitions xmlns:bpmn="%s" xmlns:bpmndi="%s" xmlns:dc="%s" xmlns:di="%s" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:bizagi="%s" id="Definitions_1" '
           'targetNamespace="http://bpmn.io/schema/bpmn">' % (NS_BPMN, NS_DI, NS_DC, NS_DD, NS_BZ)]
    out.append('  <bpmn:collaboration id="Collaboration_1">')
    if embed and m.bz:
        bz = m.bz
        pk = {'pkg': bz.get('pkg'), 'hidden_pool': bz.get('hidden_pool'), 'hidden_proc': bz.get('hidden_proc'),
              'diag_name': bz.get('diag_name'),
              'files': {k: base64.b64encode(v).decode() for k, v in (bz.get('files') or {}).items()},
              'dfiles': {k: base64.b64encode(v).decode() for k, v in (bz.get('dfiles') or {}).items()}}
        blob = base64.b64encode(zlib.compress(json.dumps(pk).encode('utf-8'), 9)).decode('ascii')
        out += ['    <bpmn:extensionElements>', '      <bizagi:package>%s</bizagi:package>' % blob,
                '    </bpmn:extensionElements>']
    for p in m.pools:
        pr = (' processRef="%s"' % proc_id[p['id']]) if not p['blackbox'] else ''
        _tag(out, '    ', 'participant', 'id="%s" name=%s%s' % (part_id[p['id']], _q(p['name']), pr),
             _ext('      ', p, POOL_KEYS, embed))
    for f in m.mflows:
        _tag(out, '    ', 'messageFlow', 'id="%s" name=%s sourceRef="%s" targetRef="%s"' %
             (xid(f['id']), _q(f.get('name', '')), ref(f['from']), ref(f['to'])), _ext('      ', f, FLOW_KEYS, embed))
    out.append('  </bpmn:collaboration>')

    for p in pools_white:
        out.append('  <bpmn:process id="%s" name=%s isExecutable="false">' % (proc_id[p['id']], _q(p['name'])))
        if p['lanes']:
            out.append('    <bpmn:laneSet id="LaneSet_%s">' % xid(p['id']))
            for l in p['lanes']:
                inner = _ext('        ', l, LANE_KEYS, embed)
                inner += ['        <bpmn:flowNodeRef>%s</bpmn:flowNodeRef>' % xid(n['id'])
                          for n in m.nodes.values() if n.get('lane') == l['id'] and n['kind'] != 'artifact']
                _tag(out, '      ', 'lane', 'id="%s" name=%s' % (xid(l['id']), _q(l['name'])), inner)
            out.append('    </bpmn:laneSet>')
        _write_nodes(out, m, [n for n in m.nodes.values() if n.get('pool') == p['id'] or
                              (n['kind'] == 'artifact' and _art_pool(m, n) == p['id'])], '    ', embed)
        for f in m.flows:
            if _host_pool(m, f['from']) == p['id']:
                _flow_tag(out, '    ', f, embed)
        for a in m.assocs:
            if _assoc_pool(m, a) == p['id']:
                _tag(out, '    ', 'association', 'id="%s" sourceRef="%s" targetRef="%s"' %
                     (xid(a['id']), xid(a['from']), xid(a['to'])), _ext('      ', a, FLOW_KEYS, embed))
        out.append('  </bpmn:process>')

    out.append('  <bpmndi:BPMNDiagram id="BPMNDiagram_1">')
    out.append('    <bpmndi:BPMNPlane id="BPMNPlane_1" bpmnElement="Collaboration_1">')
    for p in m.pools:
        out.append(_shape(part_id[p['id']], p['x'], p['y'], p['w'], p['h'], horizontal=True))
        for l in p['lanes']:
            lx, lw = (l['bx'], l['bw']) if l.get('bx') is not None else (p['x'] + 30, p['w'] - 30)
            out.append(_shape(xid(l['id']), lx, l['y'], lw, l['h'], horizontal=True))
    extra = []
    _di_nodes(out, m, 0, 0, subprocess, extra)
    for f in m.flows:
        out.append(_edge(xid(f['id']), f['points'], f.get('lpos') if f.get('label') else None))
    for f in m.mflows:
        out.append(_edge(xid(f['id']), f['points']))
    for a in m.assocs:
        if a.get('points'):
            out.append(_edge(xid(a['id']), a['points']))
    out.append('    </bpmndi:BPMNPlane>')
    out.append('  </bpmndi:BPMNDiagram>')
    out.extend(extra)
    out.append('</bpmn:definitions>')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out))
    return list(m.notes)


def _flow_tag(out, ind, f, embed):
    inner = _ext(ind + '  ', f, FLOW_KEYS, embed)
    if f.get('cond'):
        inner.append('%s  <bpmn:conditionExpression xsi:type="bpmn:tFormalExpression">%s</bpmn:conditionExpression>'
                     % (ind, escape(f['cond'])))
    _tag(out, ind, 'sequenceFlow', 'id="%s" name=%s sourceRef="%s" targetRef="%s"' %
         (xid(f['id']), _q(f.get('label', '')), xid(f['from']), xid(f['to'])), inner)


def _host_pool(m, nid):
    n = m.nodes[nid]
    return m.nodes[n['attached_to']].get('pool') if n['role'] == 'boundary' else n.get('pool')


def _assoc_pool(m, a):
    for k in ('from', 'to'):
        n = m.nodes.get(a[k])
        if n is not None and n['kind'] != 'artifact':
            return _host_pool(m, n['id'])
    return m.pools[0]['id']


def _art_pool(m, art):
    if art.get('pool') and m.pool(art['pool']):
        return art['pool']
    for a in m.assocs:
        if art['id'] in (a['from'], a['to']):
            return _assoc_pool(m, a)
    return next((p['id'] for p in m.pools if not p['blackbox']), m.pools[0]['id'])


def _event_def(n, indent):
    t = n.get('trigger') or 'none'
    tag = EVENT_DEF.get(t)
    if not tag:
        return []
    if t == 'timer' and n.get('duration'):
        return ['%s<bpmn:timerEventDefinition><bpmn:timeDuration xsi:type="bpmn:tFormalExpression">%s'
                '</bpmn:timeDuration></bpmn:timerEventDefinition>' % (indent, escape(n['duration']))]
    if t == 'link':
        return ['%s<bpmn:linkEventDefinition name=%s />' % (indent, _q((n.get('link') or n.get('name') or '').strip()))]
    return ['%s<bpmn:%s />' % (indent, tag)]


def _write_nodes(out, m, nodes, ind, embed):
    i2 = ind + '  '
    for n in nodes:
        i = xid(n['id'])
        nm = _q(n.get('name'))
        inner = []
        if n.get('doc'):
            inner.append('%s<bpmn:documentation>%s</bpmn:documentation>' % (i2, escape(n['doc'])))
        inner += _ext(i2, n, NODE_KEYS, embed)
        k = n['kind']
        if k == 'task':
            if n['sub'] == 'script' and n.get('script'):
                inner.append('%s<bpmn:script>%s</bpmn:script>' % (i2, escape(n['script'])))
            _tag(out, ind, TASK_TAG[n['sub']], 'id="%s" name=%s' % (i, nm), inner)
        elif k == 'gateway':
            _tag(out, ind, GW_TAG[n['sub']], 'id="%s" name=%s%s' % (i, nm, ' instantiate="false"' if n['sub'] == 'eventBased' else ''), inner)
        elif k == 'event':
            tag = {'start': 'startEvent', 'end': 'endEvent', 'catch': 'intermediateCatchEvent',
                   'throw': 'intermediateThrowEvent', 'boundary': 'boundaryEvent'}[n['role']]
            extra = ''
            if n['role'] == 'boundary':
                extra = ' attachedToRef="%s"' % xid(n['attached_to'])
                if not n.get('interrupting', True):
                    extra += ' cancelActivity="false"'
            _tag(out, ind, tag, 'id="%s" name=%s%s' % (i, nm, extra), inner + _event_def(n, i2))
        elif k == 'subprocess':
            ch = n.get('children')
            if ch is not None:
                body = []
                _write_nodes(body, ch, list(ch.nodes.values()), i2, embed)
                for f in ch.flows:
                    _flow_tag(body, i2, f, embed)
                inner += body
            _tag(out, ind, 'subProcess', 'id="%s" name=%s' % (i, nm), inner)
        elif k == 'artifact':
            if n['sub'] == 'annotation':
                _tag(out, ind, 'textAnnotation', 'id="%s"' % i,
                     inner + ['%s<bpmn:text>%s</bpmn:text>' % (i2, escape(n.get('name', '')))])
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


def _edge(eid, pts, label=None, ox=0, oy=0):
    s = '      <bpmndi:BPMNEdge id="%s_di" bpmnElement="%s">\n' % (eid, eid)
    for x, y in pts or []:
        s += '        <di:waypoint x="%s" y="%s" />\n' % (_n(x + ox), _n(y + oy))
    if label:
        s += ('        <bpmndi:BPMNLabel><dc:Bounds x="%s" y="%s" width="%s" height="%s" /></bpmndi:BPMNLabel>\n'
              % (_n(label[0] + ox), _n(label[1] + oy), _n(label[2]), _n(label[3])))
    return s + '      </bpmndi:BPMNEdge>'


def _di_nodes(out, m, ox, oy, mode, extra):
    """Bentuk untuk setiap node di `m`. (ox, oy) menggeser anak berkoordinat page-space dari sub-process yang diperluas inline."""
    for n in m.nodes.values():
        if n.get('x') is None:
            continue
        i = xid(n['id'])
        x, y = n['x'] + ox, n['y'] + oy
        lab = None
        if n['kind'] in ('event', 'gateway') and n.get('name') and n.get('lb'):
            lab = (n['lb'][0] + ox, n['lb'][1] + oy, n['lb'][2], n['lb'][3])
        if n['kind'] != 'subprocess':
            out.append(_shape(i, x, y, n['w'], n['h'], label=lab))
            continue
        ch = n.get('children')
        has_children = ch is not None and bool(ch.nodes)
        if mode == 'expanded' and has_children:
            ew, eh = n.get('exp') or (270, 180)
            out.append(_shape(i, x, y, ew, eh, expanded=True))
            _di_nodes(out, ch, x - PAGE_OFFSET, y - PAGE_OFFSET, mode, extra)
            for f in ch.flows:
                out.append(_edge(xid(f['id']), f['points'], f.get('lpos') if f.get('label') else None,
                                 x - PAGE_OFFSET, y - PAGE_OFFSET))
        else:
            out.append(_shape(i, x, y, n['w'], n['h'], expanded=False))
            if has_children:     # plane drill-down: koordinat page-space anak dibiarkan apa adanya
                body = []
                sub_extra = []
                _di_nodes(body, ch, 0, 0, mode, sub_extra)
                for f in ch.flows:
                    body.append(_edge(xid(f['id']), f['points'], f.get('lpos') if f.get('label') else None))
                extra.append('  <bpmndi:BPMNDiagram id="BPMNDiagram_%s">\n    <bpmndi:BPMNPlane id="BPMNPlane_%s" '
                             'bpmnElement="%s">\n%s\n    </bpmndi:BPMNPlane>\n  </bpmndi:BPMNDiagram>'
                             % (i, i, i, '\n'.join(body)))
                extra.extend(sub_extra)


# ===================================================================== READER
def _bounds(e):
    b = next((c for c in e if _ln(c) == 'Bounds'), None)
    return tuple(float(b.get(k)) for k in ('x', 'y', 'width', 'height')) if b is not None else None


def _label(e):
    lbl = next((c for c in e if _ln(c) == 'BPMNLabel'), None)
    return _bounds(lbl) if lbl is not None else None


def read_bpmn(path):
    root = etree.parse(path).getroot()
    m = Model(root.get('name') or 'Diagram')
    # ---- data Bizagi tertanam (payload per elemen) dan peta id  id bpmn -> id Bizagi asli
    payload, idmap = {}, {}
    for e in root.iter():
        if not isinstance(e.tag, str):
            continue
        if _ln(e) == 'package' and e.tag == '{%s}package' % NS_BZ:
            try:
                pk = json.loads(zlib.decompress(base64.b64decode(e.text or '')).decode('utf-8'))
                m.bz = {'pkg': pk.get('pkg'), 'hidden_pool': pk.get('hidden_pool'), 'hidden_proc': pk.get('hidden_proc'),
                        'diag_name': pk.get('diag_name'),
                        'files': {k: base64.b64decode(v) for k, v in (pk.get('files') or {}).items()},
                        'dfiles': {k: base64.b64decode(v) for k, v in (pk.get('dfiles') or {}).items()}}
            except Exception as ex:   # blob rusak: lanjut tanpa data tambahan Bizagi
                m.note('data paket Bizagi yang tertanam tidak terbaca (%s); data tambahan Bizagi direset' % ex)
        elif e.tag == '{%s}original' % NS_BZ:
            host = e.getparent().getparent()
            try:
                d = _unpack(e.text or '')
            except Exception as ex:
                m.note('data Bizagi yang tertanam pada %s tidak terbaca (%s)' % (host.get('id'), ex))
                continue
            payload[host.get('id')] = d
            idmap[host.get('id')] = d['id']
    canon = lambda i: idmap.get(i, i)  # noqa: E731
    # ---- DI: shape / edge beserta plane tempatnya
    shapes, edges = {}, {}
    planes = [e for e in root.iter() if isinstance(e.tag, str) and _ln(e) == 'BPMNPlane']
    sub_plane = set()
    procs_ids = {p.get('id') for p in root if isinstance(p.tag, str) and _ln(p) in ('process', 'collaboration')}
    for pl in planes:
        if pl.get('bpmnElement') not in procs_ids:
            sub_plane.add(pl.get('bpmnElement'))
        for e in pl:
            if not isinstance(e.tag, str):
                continue
            if _ln(e) == 'BPMNShape':
                b = _bounds(e)
                if b is not None:
                    shapes[e.get('bpmnElement')] = (b, e.get('isExpanded'), _label(e), pl.get('bpmnElement'))
            elif _ln(e) == 'BPMNEdge':
                pts = [(float(w.get('x')), float(w.get('y'))) for w in e if isinstance(w.tag, str) and _ln(w) == 'waypoint']
                edges[e.get('bpmnElement')] = (pts, _label(e), pl.get('bpmnElement'))
    # ---- participant / process
    procs = {p.get('id'): p for p in root if _ln(p) == 'process'}
    collab = next((c for c in root if _ln(c) == 'collaboration'), None)
    parts = [p for p in collab if _ln(p) == 'participant'] if collab is not None else []
    if not parts:
        class _P:
            def __init__(self, pr):
                self.d = {'id': pr.get('id'), 'name': pr.get('name'), 'processRef': pr.get('id')}

            def get(self, k, default=None):
                return self.d.get(k, default)
        parts = [_P(pr) for pr in procs.values()]
    pool_of_proc = {}
    for part in parts:
        raw = part.get('id')
        pr = procs.get(part.get('processRef'))
        has_nodes = pr is not None and any(_ln(c) not in ('laneSet', 'documentation', 'extensionElements') for c in pr)
        has_lanes = pr is not None and any(_ln(c) == 'laneSet' and len(c) for c in pr)
        if pr is not None and not has_nodes and not has_lanes and part.get('name') == 'Main Process':
            continue                                  # pool bawaan tersembunyi Bizagi pada .bpmn buatan Bizagi
        pool = {'id': canon(raw), 'name': part.get('name') or (pr.get('name') if pr is not None else raw),
                'blackbox': pr is None or (not has_nodes and not has_lanes), 'lanes': []}
        pool.update({k: v for k, v in payload.get(raw, {}).items() if k in POOL_KEYS})
        if raw in shapes:
            pool.update(zip(('x', 'y', 'w', 'h'), shapes[raw][0]))
        else:
            m.note('participant %r tidak punya shape di diagram; geometri tidak diketahui' % pool['name'])
            pool.update(x=0, y=0, w=600, h=200)
        m.pools.append(pool)
        if pr is not None:
            pool_of_proc[pr.get('id')] = pool
    for pr_id, pool in pool_of_proc.items():
        pr = procs[pr_id]
        for ls in (c for c in pr if _ln(c) == 'laneSet'):
            for ln in (c for c in ls.iter() if isinstance(c.tag, str) and _ln(c) == 'lane'):
                raw = ln.get('id')
                lane = {'id': canon(raw), 'name': ln.get('name') or raw,
                        'refs': [canon(r.text) for r in ln if _ln(r) == 'flowNodeRef']}
                lane.update({k: v for k, v in payload.get(raw, {}).items() if k in LANE_KEYS})
                if raw in shapes:
                    (x, y, w, h) = shapes[raw][0]
                    lane.update(x=x, y=y, w=w, h=h, bx=x, bw=w)
                pool['lanes'].append(lane)
        _read_scope(m, pr, pool, shapes, edges, payload, canon, sub_plane, None)
    for pool in m.pools:
        for lane in pool['lanes']:
            for r in lane.pop('refs', []):
                if r in m.nodes:
                    m.nodes[r]['lane'] = lane['id']
        for n in m.nodes.values():
            if n.get('pool') == pool['id'] and pool['lanes'] and not n.get('lane') and n.get('x') is not None:
                cy = n['y'] + n['h'] / 2
                for lane in pool['lanes']:
                    if 'y' in lane and lane['y'] <= cy < lane['y'] + lane['h']:
                        n['lane'] = lane['id']
    pool_ids = {p['id'] for p in m.pools}
    if collab is not None:
        for mf in (c for c in collab if _ln(c) == 'messageFlow'):
            raw = mf.get('id')
            pts, lp, _ = edges.get(raw, (None, None, None))
            f = {'id': canon(raw), 'from': canon(mf.get('sourceRef')), 'to': canon(mf.get('targetRef')),
                 'name': mf.get('name') or '', 'points': pts}
            f.update({k: v for k, v in payload.get(raw, {}).items() if k in FLOW_KEYS})
            if not pts:
                m.note('message flow %s tidak punya waypoint di diagram' % raw)
            m.mflows.append(f)
    for f in m.mflows:
        for k in ('from', 'to'):
            if f[k] not in m.nodes and f[k] not in pool_ids:
                m.note('message flow %s merujuk %s yang tidak dikenal' % (f['id'], f[k]))
    return m


def _read_scope(m, scope, pool, shapes, edges, payload, canon, sub_plane, host):
    for e in scope:
        if not isinstance(e.tag, str):
            continue
        t = _ln(e)
        raw = e.get('id')
        i = canon(raw)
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
            trig, link, dur = 'none', '', None
            for c in e:
                if not isinstance(c.tag, str):
                    continue
                for k, v in EVENT_DEF.items():
                    if _ln(c) == v:
                        trig = k
                        if k == 'link':
                            link = c.get('name') or ''
                        if k == 'timer':
                            d = next((x for x in c.iter() if isinstance(x.tag, str) and _ln(x) == 'timeDuration'), None)
                            dur = d.text if d is not None else None
                if _ln(c).endswith('EventDefinition') and _ln(c) not in EVENT_DEF.values():
                    m.note('event %r: %s tidak didukung dan dibaca sebagai event biasa' % (e.get('name') or raw, _ln(c)))
            n = {'kind': 'event', 'sub': None, 'role': role, 'trigger': trig}
            if trig == 'link':
                n['link'] = link
            if trig == 'timer' and dur:
                n['duration'] = dur
            if role == 'boundary':
                n['attached_to'] = canon(e.get('attachedToRef'))
                n['interrupting'] = e.get('cancelActivity', 'true') != 'false'
        elif t == 'subProcess':
            n = {'kind': 'subprocess', 'sub': None, 'role': None, 'trigger': None}
            ch = Model(e.get('name') or '')
            ch.pools.append({'id': 'sub', 'name': '', 'blackbox': False, 'lanes': []})
            _read_scope(ch, e, {'id': 'sub'}, shapes, edges, payload, canon, sub_plane, raw)
            n['children'] = ch
            m.notes.extend(x for x in ch.notes if x not in m.notes)
        elif t == 'textAnnotation':
            n = {'kind': 'artifact', 'sub': 'annotation', 'role': None, 'trigger': None,
                 'name': (next((c.text for c in e if _ln(c) == 'text'), '') or '').strip()}
        elif t == 'dataObjectReference':
            n = {'kind': 'artifact', 'sub': 'dataObject', 'role': None, 'trigger': None}
        elif t == 'dataStoreReference':
            n = {'kind': 'artifact', 'sub': 'dataStore', 'role': None, 'trigger': None}
        elif t == 'sequenceFlow':
            pts, lp, _ = edges.get(raw, (None, None, None))
            f = {'id': i, 'from': canon(e.get('sourceRef')), 'to': canon(e.get('targetRef')),
                 'label': e.get('name') or '', 'points': pts, 'lpos': lp}
            f.update({k: v for k, v in payload.get(raw, {}).items() if k in FLOW_KEYS})
            cx = next((c.text for c in e if _ln(c) == 'conditionExpression' and c.text), None)
            if cx:
                f['cond'] = cx.strip()
            if not pts:
                m.note('sequence flow %s tidak punya waypoint di diagram' % raw)
            m.flows.append(f)
            continue
        elif t == 'association':
            pts, _, _ = edges.get(raw, (None, None, None))
            a = {'id': i, 'from': canon(e.get('sourceRef')), 'to': canon(e.get('targetRef')), 'points': pts}
            a.update({k: v for k, v in payload.get(raw, {}).items() if k in FLOW_KEYS})
            m.assocs.append(a)
            continue
        elif t not in ('documentation', 'extensionElements', 'laneSet', 'dataObject', 'ioSpecification',
                       'property', 'standardLoopCharacteristics', 'multiInstanceLoopCharacteristics'):
            m.note('elemen <%s> %r tidak didukung dan dilewati' % (t, e.get('name') or raw))
        if n is None:
            continue
        n['name'] = e.get('name') or n.get('name') or ''
        n['id'] = i
        n['pool'] = pool['id']
        if doc:
            n['doc'] = doc.strip()
        n.update({k: v for k, v in payload.get(raw, {}).items() if k in NODE_KEYS})
        if raw in shapes:
            (x, y, w, h), exp, lb, _pl = shapes[raw]
            n.update(x=x, y=y, w=w, h=h)
            if lb:
                n['lb'] = lb
            if n['kind'] == 'subprocess':
                if exp == 'true':
                    n['exp'] = (w, h)
        else:
            m.note('elemen %r tidak punya shape di diagram; geometri tidak diketahui' % (n['name'] or raw))
        m.nodes[i] = n
    # ---- anak sub-process: page space (plane sendiri = apa adanya; inline = relatif terhadap host)
    for n in list(m.nodes.values()):
        if n['kind'] != 'subprocess' or n.get('children') is None or n.get('x') is None:
            continue
        ch = n['children']
        raw_host = next((r for r, d in payload.items() if d['id'] == n['id']), n['id'])
        own_plane = raw_host in sub_plane or n['id'] in sub_plane
        if not own_plane and ch.nodes:
            ox, oy = n['x'] - PAGE_OFFSET, n['y'] - PAGE_OFFSET
            for c in ch.nodes.values():
                if c.get('x') is not None:
                    c['x'] -= ox
                    c['y'] -= oy
                if c.get('lb'):
                    c['lb'] = (c['lb'][0] - ox, c['lb'][1] - oy, c['lb'][2], c['lb'][3])
            for f in ch.flows:
                if f.get('points'):
                    f['points'] = [(px - ox, py - oy) for px, py in f['points']]
                if f.get('lpos'):
                    lp = f['lpos']
                    f['lpos'] = (lp[0] - ox, lp[1] - oy, lp[2], lp[3])
            if n.get('exp') is None:
                n['exp'] = (n['w'], n['h'])
            geo = n.get('bz_geo')
            n['w'], n['h'] = (geo[2], geo[3]) if geo else SUB_DEFAULT
            if not geo:
                m.note('sub-process %r diperluas di .bpmn; bentuknya di .bpm diciutkan ke ukuran bawaan' % n['name'])
        elif own_plane:
            for c in ch.nodes.values():
                if c.get('x') is None:
                    m.note('anak %r dari sub-process %r tidak punya shape di plane drill-down-nya' % (c['name'], n['name']))
