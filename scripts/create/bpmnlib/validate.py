"""Validasi struktur dan geometri. Mengembalikan daftar masalah; lihat summarize()."""
import re
from collections import defaultdict

from .layout import Box, nbox, seg_cross, seg_hits_box, seg_overlap, segs

ERR, WARN, INFO = 'ERROR', 'WARN', 'INFO'


def _issue(level, code, msg):
    return {'level': level, 'code': code, 'msg': msg}


def _link_name(n):
    return (n.get('link') or n.get('name') or '').strip()


def validate(m, single_start_end=None, geometry=True):
    issues = []
    add = lambda *a: issues.append(_issue(*a))  # noqa: E731
    if single_start_end is None:
        single_start_end = m.options.get('single_start_end', True)
    L = m.label
    whites = [p for p in m.pools if not p['blackbox']]
    nodes = m.nodes

    # ---------------- jumlah start / end
    for p in whites:
        ns_ = [n for n in nodes.values() if n.get('pool') == p['id'] and n['role'] == 'start']
        ne_ = [n for n in nodes.values() if n.get('pool') == p['id'] and n['role'] == 'end']
        if single_start_end:
            if len(ns_) != 1:
                add(ERR, 'start-count', 'Pool "%s" punya %d start event (aturan: tepat 1)' % (p['name'], len(ns_)))
            if len(ne_) != 1:
                add(ERR, 'end-count', 'Pool "%s" punya %d end event (aturan: tepat 1)' % (p['name'], len(ne_)))
        else:
            if not ns_:
                add(ERR, 'start-count', 'Pool "%s" tidak punya start event' % p['name'])
            if not ne_:
                add(ERR, 'end-count', 'Pool "%s" tidak punya end event' % p['name'])

    # ---------------- konektivitas
    ins = defaultdict(int)
    outs = defaultdict(int)
    for f in m.flows:
        outs[f['from']] += 1
        ins[f['to']] += 1
    throws = defaultdict(list)
    catches = defaultdict(list)
    for n in nodes.values():
        if n['kind'] == 'event' and n['trigger'] == 'link':
            (throws if n['role'] == 'throw' else catches)[(n.get('pool'), _link_name(n))].append(n)
    for n in nodes.values():
        i, o, k = ins[n['id']], outs[n['id']], n['kind']
        if k == 'artifact':
            continue
        tag = '"%s" (%s)' % (L(n['id']), k if k != 'event' else '%s event' % n['role'])
        if n['role'] == 'start' and (i or not o):
            add(ERR, 'start-flow', '%s harus tanpa flow masuk dan punya minimal satu flow keluar' % tag)
        elif n['role'] == 'end' and (o or not i):
            add(ERR, 'end-flow', '%s harus punya minimal satu flow masuk dan tanpa flow keluar' % tag)
        elif n['role'] == 'boundary':
            if not o:
                add(ERR, 'boundary-flow', 'Boundary event %s tidak punya flow keluar' % tag)
            if i:
                add(ERR, 'boundary-flow', 'Boundary event %s tidak boleh punya flow masuk' % tag)
        elif n['kind'] == 'event' and n['trigger'] == 'link':
            if n['role'] == 'throw' and (not i or o):
                add(ERR, 'link-flow', 'Link throw %s harus punya flow masuk dan tanpa flow keluar' % tag)
            if n['role'] == 'catch' and (i or not o):
                add(ERR, 'link-flow', 'Link catch %s harus punya flow keluar dan tanpa flow masuk' % tag)
        elif n['role'] in (None, 'catch', 'throw'):
            if not i:
                add(ERR, 'dangling', '%s tidak punya flow masuk' % tag)
            if not o:
                add(ERR, 'dangling', '%s tidak punya flow keluar' % tag)
    for key, ts in throws.items():
        if key not in catches:
            add(ERR, 'link-pair', 'Link throw "%s" tidak punya catch bernama sama di pool yang sama '
                                  '(validasi Bizagi: link event harus berpasangan di dalam SATU proses)' % key[1])
    for key, cs in catches.items():
        if key not in throws:
            add(ERR, 'link-pair', 'Link catch "%s" tidak punya throw bernama sama di pool yang sama' % key[1])

    # ---------------- gateways
    for n in nodes.values():
        if n['kind'] != 'gateway':
            continue
        i, o = ins[n['id']], outs[n['id']]
        if i > 1 and o > 1:
            add(WARN, 'gateway-mixed', 'Gateway "%s" menggabung sekaligus memecah; pakai dua gateway' % L(n['id']))
        elif i <= 1 and o <= 1:
            add(WARN, 'gateway-useless', 'Gateway "%s" tidak memecah maupun menggabung' % L(n['id']))
        if o > 1 and n['sub'] in ('exclusive', 'inclusive'):
            for f in m.out_flows(n['id']):
                if not f.get('label'):
                    add(WARN, 'flow-label', 'Flow dari gateway "%s" ke "%s" tidak punya label' % (L(n['id']), L(f['to'])))
            if n.get('name') and not n['name'].strip().endswith('?'):
                add(INFO, 'gateway-name', 'Nama gateway pemecah "%s" sebaiknya berupa pertanyaan (…?)' % n['name'])
            if not n.get('name'):
                add(WARN, 'gateway-name', 'Gateway pemecah sebelum "%s" tidak punya nama (pakai pertanyaan)'
                    % L(m.out_flows(n['id'])[0]['to']))
        if n['sub'] == 'eventBased':
            for f in m.out_flows(n['id']):
                t = nodes[f['to']]
                if not ((t['kind'] == 'event' and t['role'] == 'catch') or (t['kind'] == 'task' and t['sub'] == 'receive')):
                    add(ERR, 'eventbased', 'Event-based gateway "%s" harus mengarah ke catch event / receive task, bukan "%s"'
                        % (L(n['id']), L(t['id'])))

    # ---------------- boundary non-interrupting yang menyatu lagi lewat AND join
    def reach(start_ids, stop=None):
        seen, st = set(), list(start_ids)
        while st:
            x = st.pop()
            if x in seen:
                continue
            seen.add(x)
            for f in m.out_flows(x):
                st.append(f['to'])
        return seen
    for b in nodes.values():
        if b['role'] == 'boundary' and not b.get('interrupting', True):
            host = b['attached_to']
            a = reach([f['to'] for f in m.out_flows(b['id'])])
            h = reach([f['to'] for f in m.out_flows(host)])
            for g in a & h:
                gn = nodes[g]
                if gn['kind'] == 'gateway' and gn['sub'] == 'parallel' and ins[g] > 1:
                    add(WARN, 'non-interrupting-join',
                        'Boundary non-interrupting "%s" menyatu kembali ke jalur utama di join PARALEL: terjadi deadlock bila '
                        'timer tidak pernah aktif. Pakai join inklusif (OR).' % (b.get('name') or L(host)))

    # ---------------- pool
    pool_of = {}
    for n in nodes.values():
        pool_of[n['id']] = _owner_pool(m, n)
    for f in m.flows:
        a, b = pool_of.get(f['from']), pool_of.get(f['to'])
        if a != b:
            add(ERR, 'seq-cross-pool', 'Sequence flow "%s" -> "%s" melintasi batas pool (pakai message flow)'
                % (L(f['from']), L(f['to'])))
    pools_ids = {p['id'] for p in m.pools}
    for f in m.mflows:
        a = pool_of.get(f['from'], f['from'] if f['from'] in pools_ids else None)
        b = pool_of.get(f['to'], f['to'] if f['to'] in pools_ids else None)
        if a is not None and a == b:
            add(ERR, 'msg-same-pool', 'Message flow "%s" -> "%s" berada di dalam satu pool (message flow harus melintasi pool)'
                % (L(f['from']), L(f['to'])))
    for p in m.pools:
        if p['blackbox'] and not any(f['from'] == p['id'] or f['to'] == p['id'] for f in m.mflows):
            add(WARN, 'blackbox-unused', 'Pool black-box "%s" tidak punya message flow' % p['name'])

    # ---------------- petunjuk penamaan / tipe task
    for n in nodes.values():
        if n['kind'] == 'task' and not (n.get('name') or '').strip():
            add(ERR, 'task-name', 'Task %s tidak punya nama' % n['id'])
        elif n['kind'] == 'task' and len(n['name'].split()) < 2:
            add(INFO, 'task-name', 'Nama task "%s" sebaiknya berupa kata kerja + objek' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'manual' and re.search(r'\b(sistem|aplikasi|online|database)\b',
                                                                         n.get('name', ''), re.I):
            add(INFO, 'task-type', 'Manual task "%s" menyebut sistem: apakah seharusnya User task?' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'send' and not any(f['from'] == n['id'] for f in m.mflows):
            add(INFO, 'send-no-msg', 'Send task "%s" tidak punya message flow keluar' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'receive' and not any(f['to'] == n['id'] for f in m.mflows):
            add(INFO, 'recv-no-msg', 'Receive task "%s" tidak punya message flow masuk' % n['name'])
    if geometry and all(n.get('x') is not None for n in nodes.values()):
        issues.extend(_geometry(m))
    return issues


def _owner_pool(m, n):
    if n['role'] == 'boundary':
        return _owner_pool(m, m.nodes[n['attached_to']])
    return n.get('pool')


def _geometry(m):
    out = []
    add = lambda *a: out.append(_issue(*a))  # noqa: E731
    L = m.label
    nodes = {k: v for k, v in m.nodes.items() if v.get('x') is not None}
    boxes = {k: nbox(v) for k, v in nodes.items()}
    # tumpang tindih
    ids = [k for k in nodes if nodes[k]['role'] != 'boundary']
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            A, B = boxes[ids[a]], boxes[ids[b]]
            if A.l < B.r - 1 and B.l < A.r - 1 and A.t < B.b - 1 and B.t < A.b - 1:
                add(ERR, 'overlap', 'Elemen saling tumpang tindih: "%s" dan "%s"' % (L(ids[a]), L(ids[b])))
    # lane
    for n in nodes.values():
        p = m.pool(n.get('pool')) if n.get('pool') else None
        if not p or n['kind'] == 'artifact' or n['role'] == 'boundary':
            continue
        if p.get('x') is not None:
            cy = n['y'] + n['h'] / 2
            if p['lanes']:
                lane = next((l for l in p['lanes'] if l['id'] == n.get('lane')), None)
                if lane and not (lane['y'] <= cy <= lane['y'] + lane['h']):
                    add(ERR, 'lane', '"%s" berada di luar lane-nya "%s"' % (L(n['id']), lane['name']))
            if n['x'] < p['x'] or n['x'] + n['w'] > p['x'] + p['w']:
                add(ERR, 'pool-bounds', '"%s" berada di luar pool "%s"' % (L(n['id']), p['name']))
    # flow
    seq = []
    for f in m.flows:
        pts = f.get('points')
        if not pts or len(pts) < 2:
            add(ERR, 'no-points', 'Flow "%s" -> "%s" tidak punya jalur gambar' % (L(f['from']), L(f['to'])))
            continue
        u, v = nodes.get(f['from']), nodes.get(f['to'])
        if u is None or v is None:
            continue
        for p, bx, who in ((pts[0], boxes[f['from']], f['from']), (pts[-1], boxes[f['to']], f['to'])):
            t = 4
            if not (bx.l - t <= p[0] <= bx.r + t and bx.t - t <= p[1] <= bx.b + t):
                add(ERR, 'endpoint', 'Ujung panah tidak menyentuh "%s" (flow %s -> %s)' % (L(who), L(f['from']), L(f['to'])))
        own = {f['from'], f['to']} | {b['id'] for b in nodes.values() if b.get('attached_to') in (f['from'], f['to'])}
        if u['role'] == 'boundary':
            own.add(u['attached_to'])
        for s in segs(pts):
            if abs(s[0][0] - s[1][0]) > 1 and abs(s[0][1] - s[1][1]) > 1:
                add(WARN, 'diagonal', 'Segmen diagonal pada flow "%s" -> "%s"' % (L(f['from']), L(f['to'])))
                break
        hit = set()
        for s in segs(pts):
            for k, bx in boxes.items():
                if k in own or k in hit:
                    continue
                if seg_hits_box(s[0], s[1], bx, 1):
                    hit.add(k)
        for k in hit:
            add(ERR, 'through-node', 'Panah "%s" -> "%s" menembus "%s"' % (L(f['from']), L(f['to']), L(k)))
        seq.append((f, segs(pts)))
    crossings = []
    for i in range(len(seq)):
        for j in range(i + 1, len(seq)):
            fi, si = seq[i]
            fj, sj = seq[j]
            share = fi['from'] == fj['from'] or fi['to'] == fj['to'] or fi['to'] == fj['from'] or fi['from'] == fj['to']
            for a in si:
                for b in sj:
                    if seg_cross(a, b):
                        crossings.append((fi, fj))
                    elif seg_overlap(a, b) > 8:
                        add(WARN, 'overlap-flows', 'Panah "%s"->"%s" dan "%s"->"%s" saling bertumpuk'
                            % (L(fi['from']), L(fi['to']), L(fj['from']), L(fj['to'])))
                        break
    for fi, fj in crossings:
        add(INFO, 'crossing', 'Panah berpotongan: "%s"->"%s" x "%s"->"%s"'
            % (L(fi['from']), L(fi['to']), L(fj['from']), L(fj['to'])))
    mc = 0
    for mf in m.mflows:
        for a in segs(mf.get('points') or []):
            for fi, si in seq:
                if any(seg_cross(a, b) for b in si):
                    mc += 1
    if mc:
        add(INFO, 'msg-crossings', '%d perpotongan antara message flow dan sequence flow' % mc)
    return out


def summarize(issues):
    c = defaultdict(int)
    for i in issues:
        c[i['level']] += 1
    return {'errors': c[ERR], 'warnings': c[WARN], 'info': c[INFO],
            'crossings': sum(1 for i in issues if i['code'] == 'crossing')}


def format_report(issues, verbose=False, seen=None):
    """Laporan teks. ERROR/WARN selalu lengkap; butir INFO diringkas per kode kecuali verbose
    (perpotongan panah tetap dirinci). `seen` (set) menyimpan butir yang sudah dicetak agar tidak diulang."""
    lines = []
    seen = seen if seen is not None else set()
    ringkas = {}
    for lvl in (ERR, WARN, INFO):
        for i in issues:
            if i['level'] != lvl:
                continue
            key = (lvl, i['code'], i['msg'])
            if key in seen:
                continue
            seen.add(key)
            if lvl == INFO and not verbose and i['code'] != 'crossing':
                ringkas[i['code']] = ringkas.get(i['code'], 0) + 1
                continue
            lines.append('[%s] %s: %s' % (lvl, i['code'], i['msg']))
    if ringkas:
        lines.append('[INFO] %s (rincian: --verbose)' % ', '.join('%s x%d' % kv for kv in sorted(ringkas.items())))
    s = summarize(issues)
    lines.append('RINGKASAN: %(errors)d error, %(warnings)d warning, %(info)d info, %(crossings)d perpotongan panah' % s)
    return '\n'.join(lines)
