"""Neutral in-memory model shared by the .bpm and .bpmn readers/writers.

Geometry is ALWAYS carried over from the source file and never recomputed.

Model
  pools   list of dict(id, name, blackbox, lanes=[dict(id,name,y,h)], x, y, w, h, [bz, bz_proc, bz_geo])
  nodes   id -> dict(id, name, kind, sub, role, trigger, pool, lane, x, y, w, h, lb, ...)
  flows   list of dict(id, from, to, label, points, lpos, [bz, bz_pts])
  mflows  message flows, assocs  associations (same shape, `name` instead of `label`)
  bz      dict with Bizagi package-level data (only when the model came from a .bpm / a .bpmn made from one)

Sub-process children live in node['children'] (a Model with one pseudo pool 'sub').
Their coordinates are kept in Bizagi "page space" (exactly what an ActivitySet stores).
"""
import uuid

PAGE_OFFSET = 40          # page-space (ActivitySet) <-> inline-expanded offset used when a sub-process is shown expanded
SUB_DEFAULT = (120, 80)   # default collapsed sub-process size when nothing better is known

TASKS = {
    'task': 'task', 'userTask': 'user', 'manualTask': 'manual', 'serviceTask': 'service',
    'scriptTask': 'script', 'businessRuleTask': 'businessRule', 'sendTask': 'send',
    'receiveTask': 'receive',
}
GATEWAYS = {
    'exclusiveGateway': 'exclusive', 'parallelGateway': 'parallel',
    'inclusiveGateway': 'inclusive', 'eventBasedGateway': 'eventBased',
}


def uid():
    return str(uuid.uuid4())


class Model:
    def __init__(self, name='Diagram'):
        self.name = name
        self.pools = []
        self.nodes = {}
        self.flows = []
        self.mflows = []
        self.assocs = []
        self.notes = []
        self.bz = {}

    def pool(self, pid):
        return next((p for p in self.pools if p['id'] == pid), None)

    def in_flows(self, nid):
        return [f for f in self.flows if f['to'] == nid]

    def out_flows(self, nid):
        return [f for f in self.flows if f['from'] == nid]

    def note(self, msg):
        if msg not in self.notes:
            self.notes.append(msg)


def sig(n):
    """Signature of what makes a node the *kind* of element it is (used to decide whether the stored
    Bizagi XML of the element is still valid or the element has to be regenerated)."""
    return (n['kind'], n.get('sub'), n.get('role'), n.get('trigger'), n.get('attached_to'),
            bool(n.get('interrupting', True)), n.get('link') or '', n.get('script') or '')


def close(a, b, tol=0.06):
    return abs(float(a) - float(b)) <= tol


def same_pts(p, q, tol=0.06):
    p, q = p or [], q or []
    return len(p) == len(q) and all(close(a[0], b[0], tol) and close(a[1], b[1], tol) for a, b in zip(p, q))
