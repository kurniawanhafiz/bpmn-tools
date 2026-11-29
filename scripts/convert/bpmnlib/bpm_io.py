"""Pembaca Bizagi Modeler .bpm (zip di dalam zip, XPDL 2.2) ke model internal.

Geometri (batas pool/lane/bentuk, waypoint panah, persegi label) disalin, tidak pernah dihitung ulang.
"""
import io
import re
import zipfile

from lxml import etree

from .model import Model

NS = 'http://www.wfmc.org/2009/XPDL2.2'
ns = {'x': NS}


def dec_name(s):
    return re.sub(r'_x([0-9A-Fa-f]{4})_', lambda mo: chr(int(mo.group(1), 16)), s or '')


def _ln(e):
    return etree.QName(e).localname


def parse(s):
    return etree.fromstring(s.encode('utf-8') if isinstance(s, str) else s)


def _pts(e):
    return [(float(c.get('XCoordinate')), float(c.get('YCoordinate'))) for c in e.iter('{%s}Coordinates' % NS)
            if _ln(c.getparent()) == 'ConnectorGraphicsInfo']


# ===================================================================== READER
def _read_diagram(path):
    """Ambil Diagram.xml dari .bpm (zip di dalam zip: paket luar berisi satu .diag)."""
    with zipfile.ZipFile(path) as z:
        for nme in z.namelist():
            if nme.endswith('.diag'):
                with zipfile.ZipFile(io.BytesIO(z.read(nme))) as d:
                    if 'Diagram.xml' in d.namelist():
                        return d.read('Diagram.xml')
    raise ValueError('bukan .bpm Bizagi: tidak ada Diagram.xml di dalam .diag')


def read_bpm(path):
    root = parse(_read_diagram(path))
    m = Model(root.get('Name') or 'Diagram')
    procs = {p.get('Id'): p for p in root.iter('{%s}WorkflowProcess' % NS)}
    pool_by_proc = {}
    for pe in root.find('x:Pools', ns):
        g = pe.find('x:NodeGraphicsInfos/x:NodeGraphicsInfo', ns)
        c = g.find('x:Coordinates', ns)
        proc = procs.get(pe.get('Process'))
        acts = proc.find('x:Activities', ns) if proc is not None else None
        has_acts = acts is not None and len(acts) > 0
        has_lanes = len(pe.find('x:Lanes', ns)) > 0
        if pe.get('BoundaryVisible') == 'false' and not has_acts and not has_lanes:
            continue
        pool = {'id': pe.get('Id'), 'name': pe.get('Name') or '', 'blackbox': not has_acts and not has_lanes,
                'lanes': [], 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                'w': float(g.get('Width')), 'h': float(g.get('Height')), 'proc_id': pe.get('Process')}
        for le in pe.find('x:Lanes', ns):
            lg = le.find('x:NodeGraphicsInfos/x:NodeGraphicsInfo', ns)
            ly = pool['y'] + float(lg.find('x:Coordinates', ns).get('YCoordinate'))
            lane = {'id': le.get('Id'), 'name': le.get('Name') or '', 'x': pool['x'] + 50, 'y': ly,
                    'w': float(lg.get('Width')), 'h': float(lg.get('Height'))}
            pool['lanes'].append(lane)
        m.pools.append(pool)
        pool_by_proc[pe.get('Process')] = pool

    def _lpos(t):
        cg = t.find('.//x:ConnectorGraphicsInfo', ns)
        if cg is not None and cg.get('TextX'):
            return (float(cg.get('TextX')), float(cg.get('TextY')), float(cg.get('TextWidth') or 90),
                    float(cg.get('TextHeight') or 30))
        return None

    def _flow(t):
        f = {'id': t.get('Id'), 'from': t.get('From'), 'to': t.get('To'), 'label': t.get('Name') or '',
             'points': _pts(t), 'lpos': _lpos(t)}
        return f

    def read_activities(model, container, pool_id, sets, in_set):
        for a in container.findall('x:Activities/x:Activity', ns):
            g = a.find('.//x:NodeGraphicsInfo', ns)
            c = g.find('x:Coordinates', ns)
            n = {'id': a.get('Id'), 'name': a.get('Name') or '', 'pool': pool_id, 'sub': None, 'role': None,
                 'trigger': None, 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                 'w': float(g.get('Width')), 'h': float(g.get('Height'))}
            if g.get('TextX') is not None and g.get('TextWidth'):
                n['lb'] = (float(g.get('TextX')), float(g.get('TextY')), float(g.get('TextWidth')),
                           float(g.get('TextHeight')))
            ev, route, impl, blk = (a.find('x:Event', ns), a.find('x:Route', ns), a.find('x:Implementation/x:Task', ns),
                                    a.find('x:BlockActivity', ns))
            if route is not None:
                n['kind'] = 'gateway'
                n['sub'] = 'eventBased' if route.get('ExclusiveType') == 'Event' else \
                    {'Parallel': 'parallel', 'Inclusive': 'inclusive'}.get(route.get('GatewayType'), 'exclusive')
            elif ev is not None:
                n['kind'] = 'event'
                e = ev[0]
                t = _ln(e)
                if t == 'StartEvent':
                    n['role'], n['trigger'] = 'start', (e.get('Trigger') or 'None').lower()
                elif t == 'EndEvent':
                    n['role'], n['trigger'] = 'end', (e.get('Result') or 'None').lower()
                else:
                    n['trigger'] = (e.get('Trigger') or 'None').lower()
                    if e.get('IsAttached') == 'true':
                        n['role'] = 'boundary'
                        n['attached_to'] = e.get('Target')
                        n['interrupting'] = e.get('Interrupting') != 'false'
                    else:
                        thr = e.find('.//x:TriggerResultLink', ns)
                        thm = e.find('.//x:TriggerResultMessage', ns)
                        is_throw = (thr is not None and thr.get('CatchThrow') == 'THROW') or \
                                   (thm is not None and thm.get('CatchThrow') == 'THROW')
                        n['role'] = 'throw' if is_throw else 'catch'
                    if n['trigger'] == 'link':
                        thr = e.find('.//x:TriggerResultLink', ns)
                        n['link'] = dec_name(thr.get('Name') if thr is not None else '')
            elif blk is not None:
                n['kind'] = 'subprocess'
                n['exp'] = (float(g.get('ExpandedWidth') or 270), float(g.get('ExpandedHeight') or 180))
                aset = sets.get(blk.get('ActivitySetId'))
                ch = Model(n['name'])
                ch.pools.append({'id': 'sub', 'name': '', 'blackbox': False, 'lanes': []})
                if aset is not None:
                    read_activities(ch, aset, 'sub', {}, True)
                    for t in aset.findall('x:Transitions/x:Transition', ns):
                        ch.flows.append(_flow(t))
                    if len(aset.findall('x:Artifacts/x:Artifact', ns)):
                        m.note('anotasi di dalam sub-process %r hanya dipertahankan untuk .bpm (tidak bisa dinyatakan di .bpmn)'
                               % n['name'])
                n['children'] = ch
            else:
                n['kind'] = 'task'
                n['sub'] = 'task'
                if impl is not None and len(impl):
                    tag = _ln(impl[0])
                    n['sub'] = {'TaskUser': 'user', 'TaskManual': 'manual', 'TaskService': 'service',
                                'TaskSend': 'send', 'TaskReceive': 'receive', 'TaskScript': 'script',
                                'TaskBusinessRule': 'businessRule'}.get(tag, 'task')
                    if tag == 'TaskScript':
                        sc = impl[0].find('x:Script', ns)
                        if sc is not None and sc.text:
                            n['script'] = sc.text
            model.nodes[n['id']] = n

    for proc_id, pool in pool_by_proc.items():
        proc = procs[proc_id]
        sets = {s.get('Id'): s for s in proc.findall('x:ActivitySets/x:ActivitySet', ns)}
        read_activities(m, proc, pool['id'], sets, False)
        for t in proc.findall('x:Transitions/x:Transition', ns):
            m.flows.append(_flow(t))
    for n in m.nodes.values():                        # keanggotaan lane di Bizagi murni berdasarkan geometri
        pool = m.pool(n['pool'])
        if pool and pool['lanes']:
            cy = n['y'] + n['h'] / 2
            for lane in pool['lanes']:
                if lane['y'] <= cy < lane['y'] + lane['h']:
                    n['lane'] = lane['id']
    for mf in root.findall('x:MessageFlows/x:MessageFlow', ns):
        pts = _pts(mf)
        m.mflows.append({'id': mf.get('Id'), 'from': mf.get('Source'), 'to': mf.get('Target'), 'name': '',
                         'points': pts})
    for art in root.findall('x:Artifacts/x:Artifact', ns):
        g = art.find('.//x:NodeGraphicsInfo', ns)
        c = g.find('x:Coordinates', ns)
        n = {'id': art.get('Id'), 'kind': 'artifact', 'sub': 'annotation', 'role': None, 'trigger': None,
             'name': art.get('TextAnnotation') or '', 'x': float(c.get('XCoordinate')),
             'y': float(c.get('YCoordinate')), 'w': float(g.get('Width')), 'h': float(g.get('Height')),
             'pool': None}
        m.nodes[n['id']] = n
    for a in root.findall('x:Associations/x:Association', ns):
        pts = _pts(a)
        m.assocs.append({'id': a.get('Id'), 'from': a.get('Source'), 'to': a.get('Target'), 'points': pts})
    return m
