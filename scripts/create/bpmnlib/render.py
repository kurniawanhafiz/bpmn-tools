"""Pratinjau PNG dari model yang sudah di-layout (perkiraan tampilan di Bizagi / bpmn.io)."""
import textwrap

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

TASK_FILL = {'task': '#f2f2f2', 'user': '#dfeeff', 'manual': '#e6ffe0', 'service': '#fff0d8', 'script': '#ece6ff',
             'businessRule': '#ffe6f2', 'send': '#f3e0ff', 'receive': '#e0f7fa'}
TASK_ABBR = {'task': '', 'user': 'User', 'manual': 'Manual', 'service': 'Service', 'script': 'Script',
             'businessRule': 'Rule', 'send': 'Send', 'receive': 'Receive'}
GW_SYMBOL = {'exclusive': 'X', 'parallel': '+', 'inclusive': 'O', 'eventBased': '*'}
TRIG = {'timer': 'T', 'message': 'M', 'link': 'L', 'error': '!', 'terminate': '■', 'signal': 'S', 'none': ''}


def _wrap(s, n):
    return '\n'.join(textwrap.wrap((s or '').replace('\n', ' '), n)) if s else ''


def draw(m, ax, ox=0, oy=0, sub=False):
    if not sub:
        for p in m.pools:
            ax.add_patch(Rectangle((p['x'], p['y']), p['w'], p['h'], fill=False, ec='k', lw=1.6))
            ax.text(p['x'] + 12, p['y'] + p['h'] / 2, p['name'], rotation=90, ha='center', va='center',
                    fontsize=8, weight='bold')
            for l in p['lanes']:
                ax.add_patch(Rectangle((l['x'], l['y']), l['w'], l['h'], fill=False, ec='#888', lw=0.8))
                ax.text(l['x'] + 4, l['y'] + 4, l['name'], fontsize=7, va='top', color='#666')
    for n in m.nodes.values():
        if n.get('x') is None:
            continue
        x, y, w, h = n['x'] + ox, n['y'] + oy, n['w'], n['h']
        k = n['kind']
        if k == 'task':
            ax.add_patch(Rectangle((x, y), w, h, fc=TASK_FILL[n['sub']], ec='k', lw=1.1, joinstyle='round'))
            ax.text(x + w / 2, y + h / 2 - 3, _wrap(n['name'], 16), ha='center', va='center', fontsize=5.6)
            ax.text(x + 3, y + 2, TASK_ABBR[n['sub']], fontsize=4.6, va='top', color='#555')
        elif k == 'subprocess':
            ax.add_patch(Rectangle((x, y), w, h, fc='#fafafa', ec='k', lw=1.3, ls='-'))
            ax.text(x + 6, y + 4, n['name'], fontsize=6, va='top', weight='bold')
            ch = n.get('children')
            if ch is not None and w > 130:
                draw(ch, ax, x, y, sub=True)
            else:
                ax.text(x + w / 2, y + h - 6, '[+]', ha='center', va='bottom', fontsize=6)
        elif k == 'gateway':
            ax.add_patch(Polygon([(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)],
                                 fc='#fff7c2', ec='k', lw=1.1))
            ax.text(x + w / 2, y + h / 2, GW_SYMBOL[n['sub']], ha='center', va='center', fontsize=9, weight='bold')
        elif k == 'artifact':
            ax.add_patch(Rectangle((x, y), w, h, fc='white', ec='#555', lw=0.8, ls='--'))
            ax.text(x + w / 2, y + h / 2, _wrap(n.get('name', ''), 24), ha='center', va='center', fontsize=5.4)
        else:
            r = n['role']
            fc = '#c8f7c5' if r == 'start' else '#f7c5c5' if r == 'end' else 'white'
            ls = '--' if r == 'boundary' and not n.get('interrupting', True) else '-'
            ax.add_patch(Circle((x + w / 2, y + h / 2), w / 2, fc=fc, ec='k', lw=2.6 if r == 'end' else 1.2, ls=ls))
            if r == 'catch' or r == 'throw' or r == 'boundary' or n['trigger'] not in (None, 'none'):
                ax.text(x + w / 2, y + h / 2, TRIG.get(n['trigger'], ''), ha='center', va='center', fontsize=6)
            if n.get('name') and r != 'boundary':
                lb = n.get('lb') or (x - 30, y + h + 4, 90, 30)
                ax.text(lb[0] + ox + lb[2] / 2 if n.get('lb') else lb[0] + lb[2] / 2, lb[1] + oy + 2 if n.get('lb') else lb[1] + 2,
                        _wrap(n['name'], 18), ha='center', va='top', fontsize=5.4, color='#036')
            elif n.get('name'):
                ax.text(x + w + 3, y + h + 2, _wrap(n['name'], 14), ha='left', va='top', fontsize=5, color='#036')
        if k == 'gateway' and n.get('name') and n.get('lb'):
            lb = n['lb']
            ax.text(lb[0] + ox + 4, lb[1] + oy + lb[3] - 2, _wrap(n['name'], 18), ha='left', va='bottom', fontsize=5.6, color='#a50')
    for f in m.flows:
        pts = f.get('points')
        if not pts:
            continue
        P = [(a + ox, b + oy) for a, b in pts]
        ax.plot([p[0] for p in P], [p[1] for p in P], 'k-', lw=0.9, solid_capstyle='butt')
        ax.annotate('', xy=P[-1], xytext=P[-2], arrowprops=dict(arrowstyle='-|>', lw=0.9, color='k', shrinkA=0, shrinkB=0))
        if f.get('label') and f.get('lpos'):
            lp = f['lpos']
            ax.text(lp[0] + ox + 2, lp[1] + oy + lp[3] / 2, f['label'], fontsize=6, color='#c00', va='center')
    if sub:
        return
    for f in m.mflows:
        pts = f.get('points')
        if pts:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], '--', color='#1565c0', lw=0.9)
            ax.annotate('', xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle='->', lw=0.9, color='#1565c0'))
    for a in m.assocs:
        pts = a.get('points')
        if pts:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], ':', color='#555', lw=0.9)


def bounds(m):
    xs, ys = [], []
    for p in m.pools:
        if p.get('x') is not None:
            xs += [p['x'], p['x'] + p['w']]
            ys += [p['y'], p['y'] + p['h']]
    for n in m.nodes.values():
        if n.get('x') is not None:
            xs += [n['x'], n['x'] + n['w']]
            ys += [n['y'], n['y'] + n['h']]
    return (min(xs) - 20, min(ys) - 20, max(xs) + 20, max(ys) + 20)


def render(m, out_png, tiles=1, dpi=80, scale=0.011):
    x0, y0, x1, y1 = bounds(m)
    w = x1 - x0
    for t in range(tiles):
        a = x0 + w * t / tiles - (30 if t else 0)
        b = x0 + w * (t + 1) / tiles + (30 if t < tiles - 1 else 0)
        fig, ax = plt.subplots(figsize=((b - a) * scale, (y1 - y0) * scale))
        draw(m, ax)
        ax.set_xlim(a, b)
        ax.set_ylim(y1, y0)
        ax.set_aspect('equal')
        ax.axis('off')
        fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
        path = out_png if tiles == 1 else out_png.replace('.png', '_%d.png' % (t + 1))
        fig.savefig(path, dpi=dpi)
        plt.close(fig)
    return out_png
