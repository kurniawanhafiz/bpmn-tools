"""Model netral di memori yang dipakai bersama oleh semua pembaca/penulis/layout/validator.

Sebuah Model berisi: pools, nodes, flows, mflows (message flow), assocs (asosiasi).
Spec JSON (lihat references/spec-format.md) diubah menjadi model ini oleh `from_spec`.
Pembaca (.bpm / .bpmn) juga menghasilkan model ini, dengan geometri yang sudah terisi.
"""
import json
import uuid

# ---- "type" spec kanonik -> (kind, sub) ---------------------------------
TASKS = {
    'task': 'task', 'userTask': 'user', 'manualTask': 'manual', 'serviceTask': 'service',
    'scriptTask': 'script', 'businessRuleTask': 'businessRule', 'sendTask': 'send',
    'receiveTask': 'receive',
}
GATEWAYS = {
    'exclusiveGateway': 'exclusive', 'parallelGateway': 'parallel',
    'inclusiveGateway': 'inclusive', 'eventBasedGateway': 'eventBased',
}
ARTIFACTS = {'dataObject': 'dataObject', 'dataStore': 'dataStore', 'textAnnotation': 'annotation'}

# alias singkat yang diterima di spec
ALIASES = {
    'start': 'startEvent', 'end': 'endEvent', 'xor': 'exclusiveGateway', 'and': 'parallelGateway',
    'or': 'inclusiveGateway', 'exclusive': 'exclusiveGateway', 'parallel': 'parallelGateway',
    'inclusive': 'inclusiveGateway', 'eventBased': 'eventBasedGateway',
    'timerCatch': ('intermediateCatchEvent', 'timer'), 'timerEvent': ('intermediateCatchEvent', 'timer'),
    'messageCatch': ('intermediateCatchEvent', 'message'), 'messageThrow': ('intermediateThrowEvent', 'message'),
    'linkCatch': ('intermediateCatchEvent', 'link'), 'linkThrow': ('intermediateThrowEvent', 'link'),
    'boundaryTimer': ('boundaryEvent', 'timer'), 'boundaryError': ('boundaryEvent', 'error'),
    'boundaryMessage': ('boundaryEvent', 'message'), 'subprocess': 'subProcess',
    'annotation': 'textAnnotation',
}

SIZES = {  # (w, h)
    'task': (100, 70), 'gateway': (40, 40), 'event': (30, 30), 'boundary': (22, 22),
    'subprocess': (120, 80), 'dataObject': (36, 50), 'dataStore': (50, 50), 'annotation': (170, 50),
}


def uid():
    return str(uuid.uuid4())


class Model:
    def __init__(self, name='Diagram'):
        self.name = name
        self.pools = []      # dict(id,name,blackbox,lanes=[dict(id,name)],position,x,y,w,h)
        self.nodes = {}      # id -> node dict (insertion ordered)
        self.flows = []      # dict(id,from,to,label,points)
        self.mflows = []     # dict(id,from,to,name,points)
        self.assocs = []     # dict(id,from,to,points)
        self.options = {'single_start_end': True, 'lane_order': 'best'}
        self.notes = []      # peringatan yang muncul saat membaca/menulis (fitur yang tidak didukung, dll.)

    # ----- helpers -----
    def pool(self, pid):
        return next((p for p in self.pools if p['id'] == pid), None)

    def lane_pool(self, lane_id):
        for p in self.pools:
            for l in p['lanes']:
                if l['id'] == lane_id:
                    return p
        return None

    def out_flows(self, nid):
        return [f for f in self.flows if f['from'] == nid]

    def in_flows(self, nid):
        return [f for f in self.flows if f['to'] == nid]

    def boundaries(self, host):
        return [n for n in self.nodes.values() if n.get('attached_to') == host]

    def label(self, nid):
        n = self.nodes.get(nid)
        if n is None:
            p = self.pool(nid)
            return p['name'] if p else nid
        return (n.get('name') or n['id']).replace('\n', ' ')


def _norm_type(t, node):
    """Mengembalikan (kind, sub, role, trigger) untuk string type pada spec."""
    a = ALIASES.get(t, t)
    if isinstance(a, tuple):
        t = a[0]
        node.setdefault('trigger', a[1])
    else:
        t = a
    if t in TASKS:
        return 'task', TASKS[t], None, None
    if t in GATEWAYS:
        return 'gateway', GATEWAYS[t], None, None
    if t == 'subProcess':
        return 'subprocess', None, None, None
    if t in ARTIFACTS:
        return 'artifact', ARTIFACTS[t], None, None
    role = {'startEvent': 'start', 'endEvent': 'end', 'intermediateCatchEvent': 'catch',
            'intermediateThrowEvent': 'throw', 'boundaryEvent': 'boundary'}.get(t)
    if role:
        return 'event', None, role, node.get('trigger') or node.get('result') or 'none'
    raise ValueError('Tipe node tidak dikenal: %r (node %r)' % (t, node.get('id')))


def _flow(f):
    return {'id': f.get('id') or uid(), 'from': f['from'], 'to': f['to'],
            'label': f.get('label', ''), 'points': f.get('points')}


def _add_nodes(m, items, default_pool=None, lane_pool=None):
    for raw in items:
        n = dict(raw)
        nid = n.get('id') or uid()
        n['id'] = nid
        kind, sub, role, trig = _norm_type(n.pop('type'), n)
        n['kind'], n['sub'], n['role'], n['trigger'] = kind, sub, role, trig
        n.setdefault('name', '')
        if role == 'boundary':
            n['attached_to'] = n.get('attached_to') or n.get('attachedTo')
            n['interrupting'] = bool(n.get('interrupting', True))
        if n.get('lane') and lane_pool is not None:
            p = lane_pool(n['lane'])
            if p is None:
                raise ValueError('Node %r memakai lane yang tidak dikenal %r' % (nid, n['lane']))
            n['pool'] = p['id']
        elif default_pool is not None and not n.get('pool'):
            n['pool'] = default_pool
        if kind == 'subprocess':
            ch = n.pop('children', {}) or {}
            sub_m = Model(n['name'])
            sub_m.options = {'single_start_end': False, 'lane_order': 'given'}
            sub_m.pools.append({'id': 'sub', 'name': n['name'], 'blackbox': False, 'lanes': [], 'position': 'top'})
            _add_nodes(sub_m, ch.get('nodes', []), default_pool='sub')
            for f in ch.get('flows', []):
                sub_m.flows.append(_flow(f))
            n['children'] = sub_m
        if nid in m.nodes:
            raise ValueError('Id ganda %r' % nid)
        m.nodes[nid] = n


def from_spec(spec):
    m = Model(spec.get('name', 'Diagram'))
    m.options.update(spec.get('options', {}))
    for p in spec.get('pools', []):
        m.pools.append({'id': p['id'], 'name': p.get('name', p['id']), 'blackbox': bool(p.get('blackbox')),
                        'lanes': [{'id': l['id'], 'name': l.get('name', l['id'])} for l in p.get('lanes', [])],
                        'position': p.get('position', 'top')})
    if not m.pools:
        m.pools.append({'id': 'pool1', 'name': m.name, 'blackbox': False, 'lanes': [], 'position': 'top'})
    first_white = next((p for p in m.pools if not p['blackbox']), m.pools[0])
    _add_nodes(m, spec.get('nodes', []), default_pool=first_white['id'], lane_pool=m.lane_pool)
    for f in spec.get('flows', []):
        m.flows.append(_flow(f))
    for f in spec.get('messageFlows', []):
        m.mflows.append({'id': f.get('id') or uid(), 'from': f['from'], 'to': f['to'],
                         'name': f.get('name', ''), 'points': f.get('points')})
    for a in spec.get('associations', []):
        m.assocs.append({'id': a.get('id') or uid(), 'from': a['from'], 'to': a['to'], 'points': None})
    check_refs(m)
    return m


def check_refs(m):
    ids = set(m.nodes) | {p['id'] for p in m.pools}
    for f in m.flows:
        for k in ('from', 'to'):
            if f[k] not in m.nodes:
                raise ValueError('Flow merujuk ke node yang tidak dikenal %r' % f[k])
    for f in m.mflows + m.assocs:
        for k in ('from', 'to'):
            if f[k] not in ids:
                raise ValueError('Message flow/asosiasi merujuk ke id yang tidak dikenal %r' % f[k])
    for n in m.nodes.values():
        if n['role'] == 'boundary' and n.get('attached_to') not in m.nodes:
            raise ValueError('Boundary event %r membutuhkan attached_to berisi id task/subprocess yang ada' % n['id'])
        if n['kind'] != 'artifact' and n['role'] != 'boundary':
            if n.get('pool') is None:
                raise ValueError('Node %r tidak punya pool/lane' % n['id'])
            if m.pool(n['pool']) is None and n['pool'] != 'sub':
                raise ValueError('Node %r merujuk ke pool yang tidak dikenal %r' % (n['id'], n['pool']))
            if m.pool(n['pool']) and m.pool(n['pool'])['blackbox']:
                raise ValueError('Node %r ditempatkan di pool black-box %r (black box tidak boleh berisi node)'
                                 % (n['id'], n['pool']))


def load_spec(path):
    with open(path, encoding='utf-8') as fh:
        return from_spec(json.load(fh))


def node_size(n):
    if n['kind'] == 'task':
        return SIZES['task']
    if n['kind'] == 'gateway':
        return SIZES['gateway']
    if n['kind'] == 'subprocess':
        return SIZES['subprocess']
    if n['kind'] == 'artifact':
        return SIZES[n['sub']]
    return SIZES['boundary'] if n['role'] == 'boundary' else SIZES['event']


def to_spec(m):
    """Kebalikan dari from_spec (geometri dibuang). Berguna untuk mengubah berkas yang ada menjadi spec yang bisa diedit."""
    spec = {'name': m.name, 'options': dict(m.options), 'pools': [], 'nodes': [], 'flows': []}
    for p in m.pools:
        d = {'id': p['id'], 'name': p['name']}
        if p['blackbox']:
            d['blackbox'] = True
            d['position'] = p.get('position', 'top')
        if p['lanes']:
            d['lanes'] = [{'id': l['id'], 'name': l['name']} for l in p['lanes']]
        spec['pools'].append(d)
    rev = {}
    for k, v in TASKS.items():
        rev[('task', v)] = k
    for k, v in GATEWAYS.items():
        rev[('gateway', v)] = k
    for n in m.nodes.values():
        d = {'id': n['id']}
        if n['kind'] == 'task':
            d['type'] = rev[('task', n['sub'])]
        elif n['kind'] == 'gateway':
            d['type'] = rev[('gateway', n['sub'])]
        elif n['kind'] == 'subprocess':
            d['type'] = 'subProcess'
        elif n['kind'] == 'artifact':
            d['type'] = {'dataObject': 'dataObject', 'dataStore': 'dataStore', 'annotation': 'textAnnotation'}[n['sub']]
        else:
            d['type'] = {'start': 'startEvent', 'end': 'endEvent', 'catch': 'intermediateCatchEvent',
                         'throw': 'intermediateThrowEvent', 'boundary': 'boundaryEvent'}[n['role']]
            if n['trigger'] not in (None, 'none'):
                d['trigger'] = n['trigger']
        if n.get('name'):
            d['name'] = n['name']
        if n.get('lane'):
            d['lane'] = n['lane']
        elif n.get('pool') and not m.pool(n['pool'])['lanes']:
            d['pool'] = n['pool']
        for k in ('attached_to', 'interrupting', 'link', 'duration', 'script', 'doc'):
            if n.get(k) not in (None, ''):
                d['attachedTo' if k == 'attached_to' else k] = n[k]
        if n['kind'] == 'subprocess' and n.get('children'):
            d['children'] = {'nodes': to_spec(n['children'])['nodes'], 'flows': to_spec(n['children'])['flows']}
        spec['nodes'].append(d)
    for f in m.flows:
        d = {'from': f['from'], 'to': f['to']}
        if f.get('label'):
            d['label'] = f['label']
        spec['flows'].append(d)
    if m.mflows:
        spec['messageFlows'] = [{'from': f['from'], 'to': f['to'], **({'name': f['name']} if f.get('name') else {})}
                                for f in m.mflows]
    if m.assocs:
        spec['associations'] = [{'from': a['from'], 'to': a['to']} for a in m.assocs]
    return spec
