"""Structural + geometric validation. Returns a list of issues; see summarize()."""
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

    # ---------------- start / end counts
    for p in whites:
        ns_ = [n for n in nodes.values() if n.get('pool') == p['id'] and n['role'] == 'start']
        ne_ = [n for n in nodes.values() if n.get('pool') == p['id'] and n['role'] == 'end']
        if single_start_end:
            if len(ns_) != 1:
                add(ERR, 'start-count', 'Pool "%s" has %d start events (rule: exactly 1)' % (p['name'], len(ns_)))
            if len(ne_) != 1:
                add(ERR, 'end-count', 'Pool "%s" has %d end events (rule: exactly 1)' % (p['name'], len(ne_)))
        else:
            if not ns_:
                add(ERR, 'start-count', 'Pool "%s" has no start event' % p['name'])
            if not ne_:
                add(ERR, 'end-count', 'Pool "%s" has no end event' % p['name'])

    # ---------------- connectivity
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
            add(ERR, 'start-flow', '%s must have no incoming and at least one outgoing flow' % tag)
        elif n['role'] == 'end' and (o or not i):
            add(ERR, 'end-flow', '%s must have at least one incoming and no outgoing flow' % tag)
        elif n['role'] == 'boundary':
            if not o:
                add(ERR, 'boundary-flow', 'Boundary event %s has no outgoing flow' % tag)
            if i:
                add(ERR, 'boundary-flow', 'Boundary event %s must not have incoming flows' % tag)
        elif n['kind'] == 'event' and n['trigger'] == 'link':
            if n['role'] == 'throw' and (not i or o):
                add(ERR, 'link-flow', 'Link throw %s must have incoming and no outgoing flow' % tag)
            if n['role'] == 'catch' and (i or not o):
                add(ERR, 'link-flow', 'Link catch %s must have outgoing and no incoming flow' % tag)
        elif n['role'] in (None, 'catch', 'throw'):
            if not i:
                add(ERR, 'dangling', '%s has no incoming flow' % tag)
            if not o:
                add(ERR, 'dangling', '%s has no outgoing flow' % tag)
    for key, ts in throws.items():
        if key not in catches:
            add(ERR, 'link-pair', 'Link throw "%s" has no catch with the same name in the same pool '
                                  '(Bizagi validation: link events must pair inside ONE process)' % key[1])
    for key, cs in catches.items():
        if key not in throws:
            add(ERR, 'link-pair', 'Link catch "%s" has no throw with the same name in the same pool' % key[1])

    # ---------------- gateways
    for n in nodes.values():
        if n['kind'] != 'gateway':
            continue
        i, o = ins[n['id']], outs[n['id']]
        if i > 1 and o > 1:
            add(WARN, 'gateway-mixed', 'Gateway "%s" both joins and splits; use two gateways' % L(n['id']))
        elif i <= 1 and o <= 1:
            add(WARN, 'gateway-useless', 'Gateway "%s" neither splits nor joins' % L(n['id']))
        if o > 1 and n['sub'] in ('exclusive', 'inclusive'):
            for f in m.out_flows(n['id']):
                if not f.get('label'):
                    add(WARN, 'flow-label', 'Flow from gateway "%s" to "%s" has no label' % (L(n['id']), L(f['to'])))
            if n.get('name') and not n['name'].strip().endswith('?'):
                add(INFO, 'gateway-name', 'Split gateway name "%s" should be a question (…?)' % n['name'])
            if not n.get('name'):
                add(WARN, 'gateway-name', 'Split gateway before "%s" has no name (use a question)'
                    % L(m.out_flows(n['id'])[0]['to']))
        if n['sub'] == 'eventBased':
            for f in m.out_flows(n['id']):
                t = nodes[f['to']]
                if not ((t['kind'] == 'event' and t['role'] == 'catch') or (t['kind'] == 'task' and t['sub'] == 'receive')):
                    add(ERR, 'eventbased', 'Event-based gateway "%s" must lead to catch events / receive tasks, not "%s"'
                        % (L(n['id']), L(t['id'])))

    # ---------------- non-interrupting boundary rejoining through AND join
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
                        'Non-interrupting boundary "%s" rejoins the main path at a PARALLEL join: it deadlocks when the '
                        'timer never fires. Use an inclusive (OR) join.' % (b.get('name') or L(host)))

    # ---------------- pools
    pool_of = {}
    for n in nodes.values():
        pool_of[n['id']] = _owner_pool(m, n)
    for f in m.flows:
        a, b = pool_of.get(f['from']), pool_of.get(f['to'])
        if a != b:
            add(ERR, 'seq-cross-pool', 'Sequence flow "%s" -> "%s" crosses a pool boundary (use a message flow)'
                % (L(f['from']), L(f['to'])))
    pools_ids = {p['id'] for p in m.pools}
    for f in m.mflows:
        a = pool_of.get(f['from'], f['from'] if f['from'] in pools_ids else None)
        b = pool_of.get(f['to'], f['to'] if f['to'] in pools_ids else None)
        if a is not None and a == b:
            add(ERR, 'msg-same-pool', 'Message flow "%s" -> "%s" stays inside one pool (message flows must cross pools)'
                % (L(f['from']), L(f['to'])))
    for p in m.pools:
        if p['blackbox'] and not any(f['from'] == p['id'] or f['to'] == p['id'] for f in m.mflows):
            add(WARN, 'blackbox-unused', 'Black-box pool "%s" has no message flow' % p['name'])

    # ---------------- naming / task-type hints
    for n in nodes.values():
        if n['kind'] == 'task' and not (n.get('name') or '').strip():
            add(ERR, 'task-name', 'Task %s has no name' % n['id'])
        elif n['kind'] == 'task' and len(n['name'].split()) < 2:
            add(INFO, 'task-name', 'Task name "%s" should be verb + object' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'manual' and re.search(r'\b(sistem|aplikasi|online|database)\b',
                                                                         n.get('name', ''), re.I):
            add(INFO, 'task-type', 'Manual task "%s" mentions a system: should it be a User task?' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'send' and not any(f['from'] == n['id'] for f in m.mflows):
            add(INFO, 'send-no-msg', 'Send task "%s" has no outgoing message flow' % n['name'])
        if n['kind'] == 'task' and n['sub'] == 'receive' and not any(f['to'] == n['id'] for f in m.mflows):
            add(INFO, 'recv-no-msg', 'Receive task "%s" has no incoming message flow' % n['name'])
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
    # overlaps
    ids = [k for k in nodes if nodes[k]['role'] != 'boundary']
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            A, B = boxes[ids[a]], boxes[ids[b]]
            if A.l < B.r - 1 and B.l < A.r - 1 and A.t < B.b - 1 and B.t < A.b - 1:
                add(ERR, 'overlap', 'Elements overlap: "%s" and "%s"' % (L(ids[a]), L(ids[b])))
    # lanes
    for n in nodes.values():
        p = m.pool(n.get('pool')) if n.get('pool') else None
        if not p or n['kind'] == 'artifact' or n['role'] == 'boundary':
            continue
        if p.get('x') is not None:
            cy = n['y'] + n['h'] / 2
            if p['lanes']:
                lane = next((l for l in p['lanes'] if l['id'] == n.get('lane')), None)
                if lane and not (lane['y'] <= cy <= lane['y'] + lane['h']):
                    add(ERR, 'lane', '"%s" lies outside its lane "%s"' % (L(n['id']), lane['name']))
            if n['x'] < p['x'] or n['x'] + n['w'] > p['x'] + p['w']:
                add(ERR, 'pool-bounds', '"%s" lies outside pool "%s"' % (L(n['id']), p['name']))
    # flows
    seq = []
    for f in m.flows:
        pts = f.get('points')
        if not pts or len(pts) < 2:
            add(ERR, 'no-points', 'Flow "%s" -> "%s" has no drawn path' % (L(f['from']), L(f['to'])))
            continue
        u, v = nodes.get(f['from']), nodes.get(f['to'])
        if u is None or v is None:
            continue
        for p, bx, who in ((pts[0], boxes[f['from']], f['from']), (pts[-1], boxes[f['to']], f['to'])):
            t = 4
            if not (bx.l - t <= p[0] <= bx.r + t and bx.t - t <= p[1] <= bx.b + t):
                add(ERR, 'endpoint', 'Arrow end does not touch "%s" (flow %s -> %s)' % (L(who), L(f['from']), L(f['to'])))
        own = {f['from'], f['to']} | {b['id'] for b in nodes.values() if b.get('attached_to') in (f['from'], f['to'])}
        if u['role'] == 'boundary':
            own.add(u['attached_to'])
        for s in segs(pts):
            if abs(s[0][0] - s[1][0]) > 1 and abs(s[0][1] - s[1][1]) > 1:
                add(WARN, 'diagonal', 'Diagonal segment in flow "%s" -> "%s"' % (L(f['from']), L(f['to'])))
                break
        hit = set()
        for s in segs(pts):
            for k, bx in boxes.items():
                if k in own or k in hit:
                    continue
                if seg_hits_box(s[0], s[1], bx, 1):
                    hit.add(k)
        for k in hit:
            add(ERR, 'through-node', 'Arrow "%s" -> "%s" passes through "%s"' % (L(f['from']), L(f['to']), L(k)))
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
                        add(WARN, 'overlap-flows', 'Arrows "%s"->"%s" and "%s"->"%s" run on top of each other'
                            % (L(fi['from']), L(fi['to']), L(fj['from']), L(fj['to'])))
                        break
    for fi, fj in crossings:
        add(INFO, 'crossing', 'Arrows cross: "%s"->"%s" x "%s"->"%s"'
            % (L(fi['from']), L(fi['to']), L(fj['from']), L(fj['to'])))
    mc = 0
    for mf in m.mflows:
        for a in segs(mf.get('points') or []):
            for fi, si in seq:
                if any(seg_cross(a, b) for b in si):
                    mc += 1
    if mc:
        add(INFO, 'msg-crossings', '%d crossing(s) between message flows and sequence flows' % mc)
    return out


def summarize(issues):
    c = defaultdict(int)
    for i in issues:
        c[i['level']] += 1
    return {'errors': c[ERR], 'warnings': c[WARN], 'info': c[INFO],
            'crossings': sum(1 for i in issues if i['code'] == 'crossing')}


def format_report(issues):
    lines = []
    for lvl in (ERR, WARN, INFO):
        for i in issues:
            if i['level'] == lvl:
                lines.append('[%s] %s: %s' % (lvl, i['code'], i['msg']))
    s = summarize(issues)
    lines.append('SUMMARY: %(errors)d error(s), %(warnings)d warning(s), %(info)d info, %(crossings)d arrow crossing(s)' % s)
    return '\n'.join(lines)
