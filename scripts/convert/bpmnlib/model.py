"""Model netral di memori yang dipakai bersama oleh pembaca/penulis .bpm dan .bpmn.

Geometri SELALU disalin dari berkas sumber dan tidak pernah dihitung ulang.

Model
  pools   list of dict(id, name, blackbox, lanes=[dict(id,name,y,h)], x, y, w, h, [bz, bz_proc, bz_geo])
  nodes   id -> dict(id, name, kind, sub, role, trigger, pool, lane, x, y, w, h, lb, ...)
  flows   list of dict(id, from, to, label, points, lpos, [bz, bz_pts])
  mflows  message flow, assocs  association (bentuk sama, memakai `name` sebagai ganti `label`)
  bz      dict berisi data tingkat paket Bizagi (hanya bila model berasal dari .bpm / .bpmn yang dibuat darinya)

Anak sub-process disimpan di node['children'] (sebuah Model dengan satu pool semu 'sub').
Koordinatnya disimpan dalam "page space" Bizagi (persis seperti yang disimpan ActivitySet).
"""
import uuid

PAGE_OFFSET = 40          # selisih page-space (ActivitySet) <-> inline-expanded yang dipakai saat sub-process ditampilkan terbuka
SUB_DEFAULT = (120, 80)   # ukuran bawaan sub-process collapsed bila tidak ada informasi yang lebih baik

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
    """Tanda pengenal yang menentukan *jenis* elemen sebuah node (dipakai untuk memutuskan apakah XML Bizagi
    yang tersimpan masih valid atau elemen harus dibuat ulang)."""
    return (n['kind'], n.get('sub'), n.get('role'), n.get('trigger'), n.get('attached_to'),
            bool(n.get('interrupting', True)), n.get('link') or '', n.get('script') or '')


def close(a, b, tol=0.06):
    return abs(float(a) - float(b)) <= tol


def same_pts(p, q, tol=0.06):
    p, q = p or [], q or []
    return len(p) == len(q) and all(close(a[0], b[0], tol) and close(a[1], b[1], tol) for a, b in zip(p, q))
