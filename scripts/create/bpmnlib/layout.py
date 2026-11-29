"""Layout otomatis untuk BPMN berbasis lane: layer dari kiri ke kanan, satu tumpukan baris (slot) per lane,
rute panah ortogonal yang dipilih dari sekumpulan kandidat kecil dengan fungsi biaya.

Geometri yang ditulis kembali ke model:
  pool:  x y w h   (+ lane: x y w h)
  node:  x y w h   (+ label box 'lb' = (x,y,w,h))
  flow / mflow / assoc: 'points' = [(x,y),...]   flow: 'lpos' label box
  node subprocess: 'children' di-layout relatif terhadap titik asalnya sendiri, 'exp' = (w,h) ukuran saat diperluas

Panggil layout(model, expand_subprocess=True|False). Subprocess yang diciutkan berukuran 120x80 (bawaan Bizagi .bpm).
"""
import copy
from collections import defaultdict

from .model import node_size

POOL_X = 30
LANE_LEFT = 50          # lane dimulai di POOL_X + 50 (Bizagi); penulis .bpmn menggesernya sendiri
COL = 170
SLOT = 100
GAP_POOLS = 60
BLACKBOX_H = 60


class Box:
    __slots__ = ('l', 't', 'r', 'b')

    def __init__(self, x, y, w, h):
        self.l, self.t, self.r, self.b = x, y, x + w, y + h

    @property
    def cx(self):
        return (self.l + self.r) / 2

    @property
    def cy(self):
        return (self.t + self.b) / 2


def nbox(n):
    return Box(n['x'], n['y'], n['w'], n['h'])


# ------------------------------------------------------------------ fungsi bantu geometri
def seg_hits_box(p, q, b, pad=2):
    x1, y1 = p
    x2, y2 = q
    return (max(x1, x2) > b.l - pad and min(x1, x2) < b.r + pad and
            max(y1, y2) > b.t - pad and min(y1, y2) < b.b + pad)


def seg_cross(s1, s2):
    (a, b), (c, d) = s1
    (e, f), (g, h) = s2
    h1 = abs(b - d) < 1e-6
    h2 = abs(f - h) < 1e-6
    if h1 == h2:
        return False
    if h2:
        (a, b), (c, d), (e, f), (g, h) = (e, f), (g, h), (a, b), (c, d)
    return min(a, c) < e < max(a, c) and min(f, h) < b < max(f, h)


def seg_overlap(s1, s2):
    """panjang tumpang tindih segaris antara dua segmen sejajar sumbu"""
    (a, b), (c, d) = s1
    (e, f), (g, h) = s2
    if abs(b - d) < 1e-6 and abs(f - h) < 1e-6 and abs(b - f) < 1.5:
        return max(0, min(max(a, c), max(e, g)) - max(min(a, c), min(e, g)))
    if abs(a - c) < 1e-6 and abs(e - g) < 1e-6 and abs(a - e) < 1.5:
        return max(0, min(max(b, d), max(f, h)) - max(min(b, d), min(f, h)))
    return 0


def segs(pts):
    return list(zip(pts, pts[1:]))


def simplify(pts):
    out = []
    for p in pts:
        p = (round(p[0], 1), round(p[1], 1))
        if out and out[-1] == p:
            continue
        out.append(p)
    changed = True
    while changed and len(out) > 2:
        changed = False
        for i in range(1, len(out) - 1):
            a, b, c = out[i - 1], out[i], out[i + 1]
            if (abs(a[0] - b[0]) < 0.5 and abs(b[0] - c[0]) < 0.5) or (abs(a[1] - b[1]) < 0.5 and abs(b[1] - c[1]) < 0.5):
                del out[i]
                changed = True
                break
    return out


# ------------------------------------------------------------------ fungsi bantu urutan lane
def auto_lane_order(m, pool, iters=4000):
    """Mengurutkan ulang pool['lanes'] agar panah antar-lane lebih pendek (hill climbing, deterministik)."""
    import random
    lanes = [l['id'] for l in pool['lanes']]
    if len(lanes) < 3:
        return
    lane_of = {n['id']: n.get('lane') for n in m.nodes.values() if n.get('pool') == pool['id']}
    for n in m.nodes.values():
        if n['role'] == 'boundary':
            lane_of[n['id']] = lane_of.get(n['attached_to'])
    pairs = defaultdict(int)
    for f in m.flows:
        a, b = lane_of.get(f['from']), lane_of.get(f['to'])
        if a and b and a != b:
            pairs[(a, b)] += 1

    def cost(order):
        pos = {l: i for i, l in enumerate(order)}
        return sum(c * abs(pos[a] - pos[b]) for (a, b), c in pairs.items())
    rnd = random.Random(7)
    best = lanes[:]
    best_c = cost(best)
    for _ in range(iters):
        cand = best[:]
        i, j = rnd.sample(range(len(cand)), 2)
        if rnd.random() < 0.5:
            cand[i], cand[j] = cand[j], cand[i]
        else:
            x = cand.pop(i)
            cand.insert(j, x)
        c = cost(cand)
        if c < best_c:
            best, best_c = cand, c
    byid = {l['id']: l for l in pool['lanes']}
    pool['lanes'] = [byid[i] for i in best]


# ------------------------------------------------------------------ layout pool
def _link_name(n):
    return (n.get('link') or n.get('name') or '').strip()


def layout_pool(m, pool, y0, expand=True, x0=POOL_X):
    """Menata satu pool white-box mulai dari y0. Mengembalikan tinggi pool."""
    nodes = [n for n in m.nodes.values()
             if n.get('pool') == pool['id'] and n['kind'] != 'artifact' and n['role'] != 'boundary']
    ids = [n['id'] for n in nodes]
    idset = set(ids)
    order_ix = {nid: i for i, nid in enumerate(ids)}
    lanes = pool['lanes'] or [{'id': None, 'name': ''}]
    lane_ix = {l['id']: i for i, l in enumerate(lanes)}

    def lane_of(n):
        return lane_ix.get(n.get('lane'), 0)

    for n in nodes:
        w, h = node_size(n)
        if n['kind'] == 'subprocess':
            if n.get('children') is not None and n['children'].nodes:
                n['exp'] = layout_flat(n['children'])
            else:
                n['exp'] = (270, 180)
            if expand:
                w, h = n['exp']
        n['w'], n['h'] = w, h
    for n in m.nodes.values():
        if n['role'] == 'boundary':
            n['w'], n['h'] = node_size(n)

    # ---- edge untuk layering (flow boundary event dianggap milik host-nya)
    E = []
    for f in m.flows:
        s = m.nodes[f['from']]
        u = s['attached_to'] if s['role'] == 'boundary' else s['id']
        v = f['to']
        if u in idset and v in idset and u != v:
            E.append((u, v, f))
    throws = defaultdict(list)
    catches = defaultdict(list)
    for n in nodes:
        if n['kind'] == 'event' and n['trigger'] == 'link':
            (throws if n['role'] == 'throw' else catches)[_link_name(n)].append(n['id'])
    virtual = []
    for name, ts in throws.items():
        for t in ts:
            for c in catches.get(name, []):
                virtual.append((t, c))
    succ = defaultdict(list)
    for u, v, f in E:
        succ[u].append(v)
    for u, v in virtual:
        succ[u].append(v)

    # ---- back edge lewat DFS iteratif
    back = set()
    state = {}
    starts = [n['id'] for n in nodes if n['role'] == 'start'] + \
             [n['id'] for n in nodes if n['role'] != 'start']
    for s in starts:
        if s in state:
            continue
        stack = [(s, iter(succ[s]))]
        state[s] = 1
        while stack:
            u, it = stack[-1]
            adv = False
            for v in it:
                if state.get(v) == 1:
                    back.add((u, v))
                elif v not in state:
                    state[v] = 1
                    stack.append((v, iter(succ[v])))
                    adv = True
                    break
            if not adv:
                state[u] = 2
                stack.pop()

    # ---- layering jalur terpanjang
    preds = defaultdict(list)
    for u in succ:
        for v in succ[u]:
            if (u, v) not in back:
                preds[v].append(u)
    layer = {}

    def lay(v, seen=()):
        if v in layer:
            return layer[v]
        layer[v] = 0 if not preds[v] else 1 + max(lay(u) for u in preds[v])
        return layer[v]
    import sys
    sys.setrecursionlimit(10000)
    for v in ids:
        lay(v)
    for n in nodes:
        if n.get('layer') is not None:
            layer[n['id']] = int(n['layer'])

    # ---- slot per lane
    slot = {}
    occupied = defaultdict(set)          # (lane, layer) -> slot
    row_layers = defaultdict(set)        # (lane, slot) -> layer yang berisi node
    exc_pred = {}                        # node -> host (tujuan flow boundary event)
    for f in m.flows:
        s = m.nodes[f['from']]
        if s['role'] == 'boundary':
            exc_pred[f['to']] = s['attached_to']
    for nid in sorted(ids, key=lambda i: (layer[i], order_ix[i])):
        n = m.nodes[nid]
        li = lane_of(n)
        ps = [u for u in preds[nid] if (u, nid) not in back]
        main = next((u for u in ps if lane_of(m.nodes[u]) == li and u in slot), None)
        if n.get('slot') is not None:
            pref = int(n['slot'])
        elif nid in exc_pred and exc_pred[nid] in slot and lane_of(m.nodes[exc_pred[nid]]) == li:
            pref = slot[exc_pred[nid]] + 1
        elif main is not None:
            pref = slot[main]
        else:
            pref = 0
        cands = [pref]
        for d in range(1, 8):
            cands += [pref + d, pref - d]
        chosen = None
        for s in cands:
            if s in occupied[(li, layer[nid])]:
                continue
            bad = False
            if main is not None and s == slot[main]:
                lo, hi = layer[main], layer[nid]
                bad = any(lo < L < hi for L in row_layers[(li, s)])
            if not bad:
                chosen = s
                break
        if chosen is None:
            chosen = next(s for s in cands if s not in occupied[(li, layer[nid])])
        slot[nid] = chosen
        occupied[(li, layer[nid])].add(chosen)
        row_layers[(li, chosen)].add(layer[nid])
    lane_min = {}
    for nid in ids:
        li = lane_of(m.nodes[nid])
        lane_min[li] = min(lane_min.get(li, 0), slot[nid])
    for nid in ids:
        slot[nid] -= lane_min[lane_of(m.nodes[nid])]

    # ---- tinggi baris dan geometri lane
    row_h = defaultdict(lambda: SLOT)
    for nid in ids:
        n = m.nodes[nid]
        key = (lane_of(n), slot[nid])
        row_h[key] = max(row_h[key], n['h'] + 40)
    lane_top = {}
    lane_height = {}
    slot_top = {}
    cur = y0
    for li, l in enumerate(lanes):
        n_slots = max([slot[i] for i in ids if lane_of(m.nodes[i]) == li] + [0]) + 1
        lane_top[li] = cur
        yy = cur + 25
        for s in range(n_slots):
            slot_top[(li, s)] = yy
            yy += row_h[(li, s)]
        h = max(150, yy + 25 - cur)
        lane_height[li] = h
        cur += h
    total_h = cur - y0

    # ---- kolom
    col_w = defaultdict(lambda: 80)
    for nid in ids:
        col_w[layer[nid]] = max(col_w[layer[nid]], m.nodes[nid]['w'] + 56)
    max_layer = max(layer.values()) if layer else 0
    col_x = {}
    acc = 0
    for L in range(max_layer + 1):
        col_x[L] = acc
        acc += col_w[L]
    lane_left = x0 + (LANE_LEFT if pool['lanes'] or True else 0)
    base = lane_left + 40
    pool_w = (lane_left - x0) + 40 + acc + 40
    pool_w = max(pool_w, 700)

    for nid in ids:
        n = m.nodes[nid]
        li = lane_of(n)
        cx = base + col_x[layer[nid]] + col_w[layer[nid]] / 2
        cy = slot_top[(li, slot[nid])] + row_h[(li, slot[nid])] / 2
        n['x'], n['y'] = round(cx - n['w'] / 2), round(cy - n['h'] / 2)
        n['layer'], n['slot_used'] = layer[nid], slot[nid]
        n['lane_index'] = li

    # boundary event berada di tepi bawah host
    for host in ids:
        bs = m.boundaries(host)
        h = m.nodes[host]
        for i, b in enumerate(bs):
            b['x'] = round(h['x'] + 18 + i * 32)
            b['y'] = round(h['y'] + h['h'] - b['h'] / 2)
            b['layer'], b['lane_index'] = layer[host], lane_of(h)

    pool.update(x=x0, y=y0, w=pool_w, h=total_h)
    for li, l in enumerate(lanes):
        l.update(x=lane_left, y=lane_top[li], w=pool_w - (lane_left - x0), h=lane_height[li])
    pool['_tracks'] = _tracks(lanes, lane_top, lane_height, slot_top, row_h, ids, slot, lane_of, m)
    pool['_back'] = back
    return total_h


def _tracks(lanes, lane_top, lane_height, slot_top, row_h, ids, slot, lane_of, m):
    t = []
    for li in range(len(lanes)):
        t.append(lane_top[li] + 10)
        t.append(lane_top[li] + lane_height[li] - 10)
        n_slots = max([slot[i] for i in ids if lane_of(m.nodes[i]) == li] + [0]) + 1
        for s in range(n_slots + 1):
            if s < n_slots:
                t.append(slot_top[(li, s)] - 0)
            else:
                t.append(slot_top[(li, n_slots - 1)] + row_h[(li, n_slots - 1)])
    return sorted(set(round(y) for y in t))


# ------------------------------------------------------------------ anak subprocess (datar)
def layout_flat(sub):
    sub.pools[0].setdefault('lanes', [])
    layout_pool(sub, sub.pools[0], 0, expand=True, x0=0)
    route_flows(sub, sub.pools[0])
    xs = [n['x'] for n in sub.nodes.values()] + [n['x'] + n['w'] for n in sub.nodes.values()]
    ys = [n['y'] for n in sub.nodes.values()] + [n['y'] + n['h'] for n in sub.nodes.values()]
    ox, oy = min(xs) - 30, min(ys) - 40
    for n in sub.nodes.values():
        n['x'] -= ox
        n['y'] -= oy
    for f in sub.flows:
        f['points'] = [(x - ox, y - oy) for x, y in f['points']]
    return (max(xs) - ox + 30, max(ys) - oy + 30)


# ------------------------------------------------------------------ routing
def route_flows(m, pool):
    nodes = {nid: n for nid, n in m.nodes.items() if n.get('x') is not None}
    obstacles = [(nid, nbox(n)) for nid, n in nodes.items()]
    tracks = pool.get('_tracks', [])
    back = pool.get('_back', set())
    flows = [f for f in m.flows if f['from'] in nodes and f['to'] in nodes
             and (nodes[f['from']].get('pool') == pool['id'] or nodes[f['from']]['role'] == 'boundary'
                  and nodes[nodes[f['from']]['attached_to']].get('pool') == pool['id'])]
    for n in nodes.values():
        n.setdefault('_host', n.get('attached_to'))
    # edge pendek lebih dulu
    def span(f):
        a, b = nodes[f['from']], nodes[f['to']]
        return abs(a.get('layer', 0) - b.get('layer', 0)) * 1000 + abs(a['y'] - b['y'])
    flows = sorted(flows, key=span)
    placed = []   # (segments, from, to)
    for f in flows:
        u, v = nodes[f['from']], nodes[f['to']]
        best = _pick_route(u, v, tracks, obstacles, placed, f['from'], f['to'], nodes)
        pts = best[1]
        f['points'] = pts
        f['cost'] = round(best[0], 1)
        placed.append((segs(pts), f['from'], f['to']))
        _place_label(f, pts, u['kind'] == 'gateway')


# ------------------------------------------------------------------ rute kandidat berbasis port
_DIR = {'E': (1, 0), 'W': (-1, 0), 'S': (0, 1), 'N': (0, -1)}
STUB = 20


def _ports(n, kind, extra=False):
    """Titik sambung sebuah node berupa (sisi, titik, biaya tambahan). Titik tengah lebih dulu; dengan extra=True, task / sub-process juga
    menawarkan titik yang digeser di sepanjang sisinya, sehingga beberapa panah bisa masuk (atau keluar) di sisi yang sama tanpa saling bertumpuk."""
    b = nbox(n)
    if kind == 'exit':
        if n['role'] == 'boundary':
            return [('S', (b.cx, b.b), 0)]
        prim = [('E', (b.r, b.cy), 0), ('S', (b.cx, b.b), 3), ('N', (b.cx, b.t), 3), ('W', (b.l, b.cy), 16)]
    else:
        prim = [('W', (b.l, b.cy), 0), ('N', (b.cx, b.t), 3), ('S', (b.cx, b.b), 3), ('E', (b.r, b.cy), 16)]
    out = list(prim)
    if extra and n['kind'] in ('task', 'subprocess'):
        dy, dx = max(0, min(14, (b.b - b.t) / 2 - 10)), max(0, min(22, (b.r - b.l) / 2 - 12))
        for side, pt, c in prim:
            if side in ('E', 'W') and dy:
                out += [(side, (pt[0], pt[1] - dy), c + 8), (side, (pt[0], pt[1] + dy), c + 8)]
            elif side in ('N', 'S') and dx:
                out += [(side, (pt[0] - dx, pt[1]), c + 8), (side, (pt[0] + dx, pt[1]), c + 8)]
    return out


def _route_variants(p, q, d, e, ub, vb, tracks, complex_):
    p1 = (p[0] + d[0] * STUB, p[1] + d[1] * STUB)
    q1 = (q[0] + e[0] * STUB, q[1] + e[1] * STUB)
    xs = sorted({round(x) for x in (p1[0], q1[0], (p1[0] + q1[0]) / 2, ub.r + 30, vb.l - 30, ub.l - 30, vb.r + 30)})
    near = sorted(tracks, key=lambda y: min(abs(y - p1[1]), abs(y - q1[1])))[:8]
    ys = sorted({round(y) for y in list(near) + [ub.t - 25, ub.b + 25, vb.t - 25, vb.b + 25]})
    mids = [[]]
    mids += [[(q1[0], p1[1])], [(p1[0], q1[1])]]
    mids += [[(x, p1[1]), (x, q1[1])] for x in xs]
    mids += [[(p1[0], y), (q1[0], y)] for y in ys]
    if complex_:
        for x in xs:
            for y in ys:
                mids.append([(x, p1[1]), (x, y), (q1[0], y)])
                mids.append([(p1[0], y), (x, y), (x, q1[1])])
    for mid in mids:
        yield [p, p1] + mid + [q1, q]


def _valid_route(pts, d, e, ub, vb):
    if len(pts) < 2:
        return False
    a, b = pts[0], pts[1]
    if (b[0] - a[0]) * d[0] + (b[1] - a[1]) * d[1] <= 0:
        return False
    a, b = pts[-2], pts[-1]
    if (b[0] - a[0]) * e[0] + (b[1] - a[1]) * e[1] >= 0:
        return False
    sg = segs(pts)
    for k, sgm in enumerate(sg):
        if abs(sgm[0][0] - sgm[1][0]) > 0.5 and abs(sgm[0][1] - sgm[1][1]) > 0.5:
            return False
        if k > 0 and seg_hits_box(sgm[0], sgm[1], ub, -1.5):
            return False
        if k < len(sg) - 1 and seg_hits_box(sgm[0], sgm[1], vb, -1.5):
            return False
    return True


def _port_candidates(u, v, tracks, extra, complex_):
    ub, vb = nbox(u), nbox(v)
    seen, out = set(), []
    for sx, p, c1 in _ports(u, 'exit', extra):
        d = _DIR[sx]
        for sy, q, c2 in _ports(v, 'entry', extra):
            e = _DIR[sy]
            for raw in _route_variants(p, q, d, e, ub, vb, tracks, complex_):
                pts = simplify(raw)
                key = tuple(pts)
                if key in seen or not _valid_route(pts, d, e, ub, vb):
                    continue
                seen.add(key)
                out.append((pts, c1 + c2))
    return out


def _pick_route(u, v, tracks, obstacles, placed, fu, fv, nodes):
    """Rute valid termurah: port tengah dan bentuk sederhana lebih dulu; bentuk lebih rumit / port yang digeser hanya dipakai bila rute
    terbaik sejauh ini masih menabrak node, memotong panah, atau menumpuk di atas panah lain."""
    own = _own_set(u, v, fu, fv, nodes)
    obs = [(b.l - 2, b.t - 2, b.r + 2, b.b + 2) for nid, b in obstacles if nid not in own]
    best = None
    for extra, complex_ in ((False, False), (True, True)):
        cands = _port_candidates(u, v, tracks, extra, complex_)
        seen = {tuple(c[0]) for c in cands}
        for lc in _candidates_legacy(u, v, tracks):
            pts = simplify(lc)
            if tuple(pts) not in seen and len(pts) >= 2:
                seen.add(tuple(pts))
                cands.append((pts, 0))
        # biaya statis (rintangan, panjang, tikungan, preferensi port) adalah batas bawah dari biaya penuh: hitung biaya penuh
        # sesuai urutan itu dan berhenti begitu biaya statis mencapai biaya penuh terbaik yang ditemukan
        stat = sorted(((_cost(pts, u, v, obstacles, [], fu, fv, nodes, own, obs) + bonus, pts, bonus) for pts, bonus in cands),
                      key=lambda t: t[0])
        for k, (st, pts, bonus) in enumerate(stat):
            if (best is not None and st >= best[0]) or k >= 500:
                break
            c = _cost(pts, u, v, obstacles, placed, fu, fv, nodes, own, obs) + bonus
            if best is None or c < best[0]:
                best = (c, pts, st >= 500 or c - st >= 20)
        if best is not None and not best[2]:
            break
    return best


def _candidates_legacy(u, v, tracks):
    ub, vb = nbox(u), nbox(v)
    out = []
    if u['role'] == 'boundary':
        exits = [('S', (ub.cx, ub.b))]
    else:
        exits = [('E', (ub.r, ub.cy)), ('S', (ub.cx, ub.b)), ('N', (ub.cx, ub.t))]
    near = sorted(tracks, key=lambda y: min(abs(y - ub.cy), abs(y - vb.cy)))[:14]
    for ex, p in exits:
        if ex == 'E':
            tW = (vb.l, vb.cy)
            if abs(p[1] - tW[1]) < 1 and vb.l > ub.r:
                out.append([p, tW])
            xs = [vb.l - 25, vb.l - 40, ub.r + 25, ub.r + 40, (ub.r + vb.l) / 2]
            for xm in xs:
                if ub.r + 10 <= xm <= vb.l - 10:
                    out.append([p, (xm, p[1]), (xm, tW[1]), tW])
            for yt in near:
                out.append([p, (ub.r + 20, p[1]), (ub.r + 20, yt), (vb.l - 20, yt), (vb.l - 20, tW[1]), tW])
            if vb.cx > ub.r + 10:
                if vb.t > p[1] + 10:
                    out.append([p, (vb.cx, p[1]), (vb.cx, vb.t)])
                if vb.b < p[1] - 10:
                    out.append([p, (vb.cx, p[1]), (vb.cx, vb.b)])
        elif ex in ('S', 'N'):
            dirn = 1 if ex == 'S' else -1
            tW = (vb.l, vb.cy)
            if vb.l > p[0] + 10 and (tW[1] - p[1]) * dirn > 10:
                out.append([p, (p[0], tW[1]), tW])
            for yt in near:
                if (yt - p[1]) * dirn > 5:
                    out.append([p, (p[0], yt), (vb.l - 20, yt), (vb.l - 20, tW[1]), tW])
            # kembali ke atas (loop) / tetangga vertikal
            if abs(p[0] - vb.cx) < 1:
                tgt = (vb.cx, vb.t if dirn == 1 else vb.b)
                if (tgt[1] - p[1]) * dirn > 5:
                    out.append([p, tgt])
            for yt in near:
                if (yt - p[1]) * dirn > 5:
                    vt = vb.b if yt > vb.cy else vb.t
                    out.append([p, (p[0], yt), (vb.cx, yt), (vb.cx, vt)])
    return [c for c in out if len(c) >= 2]


def _own_set(u, v, fu, fv, nodes):
    own = {fu, fv}
    for nid in list(own):
        for b in nodes.values():
            if b.get('attached_to') == nid:
                own.add(b['id'])
    if u.get('role') == 'boundary':
        own.add(u['attached_to'])
    return own


def _cost(cand, u, v, obstacles, placed, fu, fv, nodes, own=None, obs=None):
    cost = 0.0
    if obs is None:
        if own is None:
            own = _own_set(u, v, fu, fv, nodes)
        obs = [(b.l - 2, b.t - 2, b.r + 2, b.b + 2) for nid, b in obstacles if nid not in own]
    sg = segs(cand)
    for s in sg:
        (x1, y1), (x2, y2) = s
        cost += 0.02 * (abs(x1 - x2) + abs(y1 - y2))
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        for l, t, r, b in obs:
            if x2 > l and x1 < r and y2 > t and y1 < b:
                cost += 500
    cost += 6 * (len(sg) - 1)
    for ps, pu, pv in placed:
        share = (pu == fu or pv == fv)
        for s in sg:
            for t in ps:
                if seg_cross(s, t):
                    cost += 25 if share else 40
                o = seg_overlap(s, t)
                if o > 8:
                    cost += (60 if share else 120)
    return cost


def _place_label(f, pts, from_gateway=False):
    """Kotak label di samping segmen pertama. Nama gateway berada di kanan atas belah ketupat, jadi label panah yang
    keluar dari gateway diletakkan di bawah panah horizontal dan di kiri panah yang mengarah ke atas."""
    if not f.get('label'):
        return
    w = max(30, 6 * len(f['label']) + 10)
    (x1, y1), (x2, y2) = pts[0], pts[1]
    if abs(y1 - y2) < 1:     # segmen pertama horizontal
        lx = (x1 + 6) if x2 > x1 else (x1 - w - 6)
        f['lpos'] = (round(lx), round(y1 + 3 if from_gateway else y1 - 20), w, 18)
    elif from_gateway and y2 < y1:      # keluar dari gateway ke atas: di kiri panah (nama gateway ada di kanan)
        f['lpos'] = (round(x1 - w - 6), round((y1 + y2) / 2 - 9), w, 18)
    else:                    # vertikal: di sampingnya
        f['lpos'] = (round(x1 + 6), round((y1 + y2) / 2 - 9), w, 18)


# ------------------------------------------------------------------ label / artifact / message flow
def place_labels(m):
    for n in m.nodes.values():
        if n.get('x') is None or n['kind'] in ('task', 'subprocess', 'artifact'):
            continue
        if n['kind'] == 'gateway':
            n['lb'] = (n['x'] + n['w'] + 2, n['y'] - 30, 100, 30)
        elif n['role'] == 'boundary':
            n['lb'] = (n['x'] + n['w'] + 2, n['y'] + n['h'] - 6, 100, 30)
        else:
            n['lb'] = (n['x'] + n['w'] / 2 - 50, n['y'] + n['h'] + 4, 100, 34)


def place_artifacts(m):
    boxes = [nbox(n) for n in m.nodes.values() if n.get('x') is not None and n['kind'] != 'artifact']
    for n in m.nodes.values():
        if n['kind'] != 'artifact':
            continue
        n['w'], n['h'] = node_size(n)
        att = next((m.nodes.get(a['to']) if a['from'] == n['id'] else m.nodes.get(a['from'])
                    for a in m.assocs if n['id'] in (a['from'], a['to'])), None)
        if att is None or att.get('x') is None:
            n['x'], n['y'] = 40, 40
            continue
        cands = []
        for dx, dy in [(att['w'] / 2 - n['w'] / 2 + 60, att['h'] + 25), (att['w'] / 2 - n['w'] / 2 + 60, -n['h'] - 25),
                       (att['w'] + 25, att['h'] + 25), (att['w'] + 25, -n['h'] - 25),
                       (-n['w'] - 25, att['h'] + 25), (-n['w'] - 25, -n['h'] - 25)]:
            cands.append((att['x'] + dx, att['y'] + dy))
        placed = None
        for x, y in cands:
            bx = Box(x, y, n['w'], n['h'])
            if not any(seg_hits_box((bx.l, bx.t), (bx.r, bx.b), b, 4) for b in boxes):
                placed = (x, y)
                break
        n['x'], n['y'] = [round(c) for c in (placed or cands[0])]
        boxes.append(nbox(n))
    for a in m.assocs:
        s = m.nodes.get(a['from'])
        t = m.nodes.get(a['to'])
        if not s or not t or s.get('x') is None or t.get('x') is None:
            continue
        sb, tb = nbox(s), nbox(t)
        if abs(sb.cx - tb.cx) < abs(sb.cy - tb.cy):
            a['points'] = [(sb.cx, sb.b if tb.cy > sb.cy else sb.t), (tb.cx, tb.t if tb.cy > sb.cy else tb.b)]
        else:
            a['points'] = [(sb.r if tb.cx > sb.cx else sb.l, sb.cy), (tb.l if tb.cx > sb.cx else tb.r, tb.cy)]
        a['points'] = simplify(a['points'])


def route_message_flows(m):
    all_boxes = [(nid, nbox(n)) for nid, n in m.nodes.items() if n.get('x') is not None]
    placed = []
    for f in m.mflows:
        a = m.nodes.get(f['from']) or m.pool(f['from'])
        b = m.nodes.get(f['to']) or m.pool(f['to'])
        if a is None or b is None or a.get('x') is None or b.get('x') is None:
            continue
        ba, bb = Box(a['x'], a['y'], a['w'], a['h']), Box(b['x'], b['y'], b['w'], b['h'])
        a_is_node, b_is_node = 'kind' in a, 'kind' in b
        best = None
        # posisi x kandidat di sepanjang tepi node
        if a_is_node and not b_is_node:
            xs = [ba.cx] + [ba.l + d for d in (12, 25, 38, 50, 62, 75, 88) if ba.l + d < ba.r]
            for x in xs:
                if bb.b <= ba.t:
                    pts = [(x, ba.t), (x, bb.b)]
                else:
                    pts = [(x, ba.b), (x, bb.t)]
                c = _cost(pts, a, a, all_boxes, placed, f['from'], f['to'], m.nodes)
                if best is None or c < best[0]:
                    best = (c, pts)
        elif b_is_node and not a_is_node:
            xs = [bb.cx] + [bb.l + d for d in (12, 25, 38, 50, 62, 75, 88) if bb.l + d < bb.r]
            for x in xs:
                if ba.b <= bb.t:
                    pts = [(x, ba.b), (x, bb.t)]
                else:
                    pts = [(x, ba.t), (x, bb.b)]
                c = _cost(pts, b, b, all_boxes, placed, f['from'], f['to'], m.nodes)
                if best is None or c < best[0]:
                    best = (c, pts)
        else:  # node -> node di pool yang berbeda
            down = bb.t > ba.b
            y1, y2 = (ba.b, bb.t) if down else (ba.t, bb.b)
            ym = (y1 + y2) / 2
            pts = [(ba.cx, y1), (ba.cx, ym), (bb.cx, ym), (bb.cx, y2)]
            best = (0, pts)
        f['points'] = simplify(best[1])
        placed.append((segs(f['points']), f['from'], f['to']))


# ------------------------------------------------------------------ tingkat atas
def _score(m):
    """Makin kecil makin rapi: perpotongan panah paling dominan, lalu biaya routing (menabrak node, tikungan, panjang)."""
    fl = [segs(f['points']) for f in m.flows if f.get('points')]
    crossings = 0
    for i in range(len(fl)):
        for j in range(i + 1, len(fl)):
            crossings += sum(1 for a in fl[i] for b in fl[j] if seg_cross(a, b))
    return crossings * 1000 + sum(f.get('cost', 0) for f in m.flows)


def layout(m, expand_subprocess=True):
    """Menghitung seluruh geometri untuk model m (langsung pada objeknya).
    options.lane_order: 'given' pertahankan urutan | 'auto' optimalkan urutan | 'best' (bawaan) coba keduanya, pakai yang lebih rapi."""
    mode = m.options.get('lane_order', 'best')
    if mode == 'best':
        best = None
        for md in ('given', 'auto'):
            c = copy.deepcopy(m)
            c.options['lane_order'] = md
            _layout(c, expand_subprocess)
            sc = _score(c)
            if best is None or sc < best[0] - 1e-9:
                best = (sc, md)
        m.options['lane_order'] = best[1]
    _layout(m, expand_subprocess)
    return m


def _layout(m, expand_subprocess=True):
    for p in m.pools:
        if m.options.get('lane_order') == 'auto' and not p['blackbox']:
            auto_lane_order(m, p)
    tops = [p for p in m.pools if p['blackbox'] and p.get('position', 'top') == 'top']
    whites = [p for p in m.pools if not p['blackbox']]
    bottoms = [p for p in m.pools if p['blackbox'] and p.get('position') == 'bottom']
    y = 30
    top_y = {}
    for p in tops:
        top_y[p['id']] = y
        y += BLACKBOX_H + GAP_POOLS
    max_w = 700
    for p in whites:
        h = layout_pool(m, p, y, expand=expand_subprocess)
        route_flows(m, p)
        max_w = max(max_w, p['w'])
        y += h + GAP_POOLS
    for p in bottoms:
        top_y[p['id']] = y
        y += BLACKBOX_H + GAP_POOLS
    for p in tops + bottoms:
        p.update(x=POOL_X, y=top_y[p['id']], w=max_w, h=BLACKBOX_H)
    for p in whites:       # lebar yang sama terlihat lebih rapi
        p['w'] = max_w
        for l in p['lanes']:
            l['w'] = max_w - LANE_LEFT
    place_labels(m)
    place_artifacts(m)
    route_message_flows(m)
    return m


def layout_copy(m, expand_subprocess=True):
    c = copy.deepcopy(m)
    return layout(c, expand_subprocess)
