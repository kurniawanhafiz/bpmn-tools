"""Pembaca dan penulis Bizagi Modeler .bpm (zip di dalam zip, XPDL 2.2).

Aturan fidelitas
  * Geometri (batas pool/lane/bentuk, waypoint panah, persegi label) disalin, tidak pernah dihitung ulang.
  * Saat membaca, XML asli setiap elemen disimpan (blob "bz": warna, font, properti runtime, performer, ...).
    Saat menulis, XML itu ditambal (nama, geometri, ujung panah), bukan dibuat ulang, sehingga
    round trip .bpm -> .bpmn -> .bpm menghasilkan Diagram.xml yang sama.
  * Elemen tanpa XML tersimpan (berasal dari .bpmn biasa) dibuat dalam bentuk yang disimpan Bizagi sendiri
    (lihat references/format-notes.md); konstruk yang tidak pernah ada di berkas Bizagi asli dilaporkan sebagai NOTE.
"""
import copy
import io
import os
import re
import uuid
import zipfile
from datetime import datetime
from xml.sax.saxutils import quoteattr

from lxml import etree

from .model import Model, PAGE_OFFSET, close, same_pts, sig, uid

NS = 'http://www.wfmc.org/2009/XPDL2.2'
XSI = 'http://www.w3.org/2001/XMLSchema-instance'
XSD = 'http://www.w3.org/2001/XMLSchema'
ns = {'x': NS}
ASSETS = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'assets', 'bpm_boilerplate')
WRAP = '<R xmlns="%s" xmlns:xsi="%s" xmlns:xsd="%s">%%s</R>' % (NS, XSI, XSD)

COL = {  # (BorderColor, FillColor) seperti yang disimpan Bizagi (hanya dipakai untuk elemen tanpa XML tersimpan)
    'task': (-16553830, -1249281), 'start': (-10311914, -1638505), 'end': (-6750208, -1135958),
    'inter': (-6909623, -66833), 'gateway': (-5855715, -52), 'sub': (-16553830, -1249281),
    'note': (-2763307, -2763307),
}
FMT = ('<Formatting><Alignment>Center</Alignment><FontName>Segoe UI</FontName><SizeFont>%s</SizeFont>'
       '<Bold>%s</Bold><Italic>false</Italic><Strikeout>false</Strikeout><Underline>false</Underline>'
       '<ColorFont>-16777216</ColorFont></Formatting>')
TAIL = '<TextDirection xsi:nil="true" /><TextBackgroundColor>16777215</TextBackgroundColor>'
RT_TASK = '{"cost":0,"priority":0,"notifyOnMobile":false,"isSingleton":false,"isConditional":false}'


# ---- Konvensi berkas Bizagi yang sudah dicocokkan dengan .bpm hasil ekspor Bizagi Modeler sendiri ----
GUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
_ID_ATTR = re.compile(r'\b(\w*Id|From|To|Source|Target|Process|ParentPool)="([^"]*)"')
_EAV_HEAD = ('<?xml version="1.0"?>\r\n<DiagramAttributeValues xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\r\n')
_EAV_ITEM = '  <ElementAttributeValues ElementId="%s">\r\n    <Values />\r\n  </ElementAttributeValues>\r\n'
BPSIM_SHELL = ('<?xml version="1.0"?>\r\n<ns1:BPSimData simulationLevel="LevelOne" xmlns:ns1="http://www.bpsim.org/schemas/1.0">\r\n'
               '  <ns1:Scenario id="Scenario_%s" name="Scenario" author="%s" version="1.0">\r\n'
               '    <ns1:ScenarioParameters />\r\n  </ns1:Scenario>\r\n</ns1:BPSimData>')


def guidify(diagram_xml):
    """Bizagi menyimpan setiap Id sebagai GUID. Id yang bukan GUID (slug spec, id dari .bpmn) membuat Bizagi menolak
    berkas, jadi tiap id itu diganti GUID baru di semua tempat yang merujuknya (Id, From, To, Process, ParentPool, ActivitySetId...).
    Sub-process mempertahankan ActivitySet/@Id == Activity/@Id, persis seperti yang ditulis Bizagi."""
    ids = {m.group(1) for m in re.finditer(r'\bId="([^"]*)"', diagram_xml)}
    mp = {i: str(uuid.uuid4()) for i in sorted(ids) if not GUID_RE.match(i)}
    if not mp:
        return diagram_xml
    return _ID_ATTR.sub(lambda m: '%s="%s"' % (m.group(1), mp.get(m.group(2), m.group(2))), diagram_xml)


def eav_xml(diagram_xml, keep=None):
    """ExtendedAttributeValues.xml seperti yang ditulis Bizagi: root DiagramAttributeValues, satu ElementAttributeValues per pool terlihat,
    per activity tingkat atas, dan per transition tingkat atas (anak sub-process yang diciutkan dan pool tersembunyi tidak didaftar).
    Nama root/anak yang salah di sini membuat Bizagi berhenti dengan 'There is an error in XML document (2, 2)'."""
    root = etree.fromstring(diagram_xml.split('\r\n', 1)[1].encode('utf-8'))
    ids = [p.get('Id') for p in root.iterfind('.//x:Pool', ns) if p.get('BoundaryVisible') != 'false']
    for wp in root.iterfind('.//x:WorkflowProcess', ns):
        ids += [a.get('Id') for a in wp.iterfind('x:Activities/x:Activity', ns)]
        ids += [t.get('Id') for t in wp.iterfind('x:Transitions/x:Transition', ns)]
    keep = keep or {}
    return _EAV_HEAD + ''.join(keep.get(i) or _EAV_ITEM % i for i in ids) + '</DiagramAttributeValues>'


# ------------------------------------------------------------------ small helpers
def q(s):
    s = '' if s is None else str(s)
    return quoteattr(s).replace('\n', '&#10;')


def enc_name(s):
    return ''.join(c if re.match(r'[A-Za-z0-9_\-.]', c) else '_x%04X_' % ord(c) for c in s)


def dec_name(s):
    return re.sub(r'_x([0-9A-Fa-f]{4})_', lambda mo: chr(int(mo.group(1), 16)), s or '')


def _n(v):
    v = round(float(v), 1)
    return str(int(v)) if v == int(v) else str(v)


def _ln(e):
    return etree.QName(e).localname


def ser(e):
    return etree.tostring(e, encoding='unicode')


def parse(s):
    return etree.fromstring(s.encode('utf-8') if isinstance(s, str) else s)


def fresh(xml):
    return etree.fromstring((WRAP % xml).encode('utf-8'))[0]


def _strip_decl(s):
    """Buang deklarasi xmlns yang berlebih di mana pun kecuali pada tag pembuka root."""
    mo = re.match(r'<[^>]*>', s)
    rest = re.sub(r' xmlns(:\w+)?="[^"]*"', '', s[mo.end():])
    return s[:mo.end()] + rest


def _blob(e, empty=(), drop=()):
    c = copy.deepcopy(e)
    for ch in list(c):
        if _ln(ch) in drop:
            c.remove(ch)
        elif _ln(ch) in empty:
            for g in list(ch):
                ch.remove(g)
    return ser(c)


def _pts(e):
    return [(float(c.get('XCoordinate')), float(c.get('YCoordinate'))) for c in e.iter('{%s}Coordinates' % NS)
            if _ln(c.getparent()) == 'ConnectorGraphicsInfo']


# ===================================================================== READER
def _read_container(path):
    files, dfiles, diag_name = {}, {}, None
    with zipfile.ZipFile(path) as z:
        for nme in z.namelist():
            if nme.endswith('/'):
                continue
            if nme.endswith('.diag') and diag_name is None:
                diag_name = nme
                with zipfile.ZipFile(io.BytesIO(z.read(nme))) as d:
                    for dn in d.namelist():
                        dfiles[dn] = d.read(dn)
            else:
                files[nme] = z.read(nme)
    if 'Diagram.xml' not in dfiles:
        raise ValueError('bukan .bpm Bizagi: tidak ada Diagram.xml di dalam .diag')
    return files, dfiles, diag_name


def read_bpm(path):
    files, dfiles, diag_name = _read_container(path)
    root = parse(dfiles['Diagram.xml'])
    m = Model(root.get('Name') or 'Diagram')
    m.bz = {'files': files, 'dfiles': {k: v for k, v in dfiles.items() if k != 'Diagram.xml'}, 'diag_name': diag_name,
            'pkg': _blob(root, drop=('Pools', 'MessageFlows', 'Associations', 'Artifacts', 'WorkflowProcesses'))}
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
            m.bz['hidden_pool'] = ser(pe)
            if proc is not None:
                m.bz['hidden_proc'] = ser(proc)
            continue
        pool = {'id': pe.get('Id'), 'name': pe.get('Name') or '', 'blackbox': not has_acts and not has_lanes,
                'lanes': [], 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                'w': float(g.get('Width')), 'h': float(g.get('Height')), 'proc_id': pe.get('Process'),
                'bz': _blob(pe, empty=('Lanes',)),
                'bz_proc': _blob(proc, drop=('ActivitySets', 'Activities', 'Transitions')) if proc is not None else None}
        pool['bz_geo'] = (pool['x'], pool['y'], pool['w'], pool['h'])
        for le in pe.find('x:Lanes', ns):
            lg = le.find('x:NodeGraphicsInfos/x:NodeGraphicsInfo', ns)
            ly = pool['y'] + float(lg.find('x:Coordinates', ns).get('YCoordinate'))
            lane = {'id': le.get('Id'), 'name': le.get('Name') or '', 'x': pool['x'] + 50, 'y': ly,
                    'w': float(lg.get('Width')), 'h': float(lg.get('Height')), 'bz': ser(le)}
            lane['bz_geo'] = (lane['y'], lane['h'])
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
             'points': _pts(t), 'lpos': _lpos(t), 'bz': ser(t)}
        f['bz_pts'] = list(f['points'])
        return f

    def read_activities(model, container, pool_id, sets, in_set):
        for a in container.findall('x:Activities/x:Activity', ns):
            g = a.find('.//x:NodeGraphicsInfo', ns)
            c = g.find('x:Coordinates', ns)
            n = {'id': a.get('Id'), 'name': a.get('Name') or '', 'pool': pool_id, 'sub': None, 'role': None,
                 'trigger': None, 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                 'w': float(g.get('Width')), 'h': float(g.get('Height')), 'bz': ser(a)}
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
                    n['bz_set'] = _blob(aset, drop=('Activities', 'Transitions'))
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
            n['bz_sig'] = sig(n)
            n['bz_geo'] = (n['x'], n['y'], n['w'], n['h'])
            n['bz_lb'] = n.get('lb')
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
                         'points': pts, 'bz_pts': list(pts), 'bz': ser(mf)})
    for art in root.findall('x:Artifacts/x:Artifact', ns):
        g = art.find('.//x:NodeGraphicsInfo', ns)
        c = g.find('x:Coordinates', ns)
        n = {'id': art.get('Id'), 'kind': 'artifact', 'sub': 'annotation', 'role': None, 'trigger': None,
             'name': art.get('TextAnnotation') or '', 'x': float(c.get('XCoordinate')),
             'y': float(c.get('YCoordinate')), 'w': float(g.get('Width')), 'h': float(g.get('Height')),
             'pool': None, 'bz': ser(art)}
        n['bz_geo'] = (n['x'], n['y'], n['w'], n['h'])
        n['bz_sig'] = sig(n)
        m.nodes[n['id']] = n
    for a in root.findall('x:Associations/x:Association', ns):
        pts = _pts(a)
        m.assocs.append({'id': a.get('Id'), 'from': a.get('Source'), 'to': a.get('Target'), 'points': pts,
                         'bz_pts': list(pts), 'bz': ser(a)})
    return m


# ===================================================================== WRITER
def _ngi(x, y, w, h, kind, text=None, extra='', size=8, bold='false'):
    b, f = COL[kind]
    tx, ty, tw, th = text if text else (x, y, w, h)
    return ('<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="%s" Width="%s" '
            'BorderColor="%d" FillColor="%d" BorderVisible="false"%s TextX="%s" TextY="%s" TextWidth="%s" TextHeight="%s">'
            '<Coordinates XCoordinate="%s" YCoordinate="%s" />%s%s</NodeGraphicsInfo></NodeGraphicsInfos>'
            % (_n(h), _n(w), b, f, extra, _n(tx), _n(ty), _n(tw), _n(th), _n(x), _n(y), FMT % (size, bold), TAIL))


def _task_impl(n):
    s = n['sub']
    if s == 'task':
        return '<Implementation><Task /></Implementation>'
    tag = {'user': '<TaskUser Implementation="Unspecified" />', 'manual': '<TaskManual />',
           'service': '<TaskService />', 'send': '<TaskSend />', 'receive': '<TaskReceive Instantiate="false" />',
           'businessRule': '<TaskBusinessRule BusinessRuleTaskImplementation="Unspecified" />',
           'script': '<TaskScript><Script>%s</Script></TaskScript>' %
                     (n.get('script', '') or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}[s]
    return '<Implementation><Task>%s</Task></Implementation>' % tag


def _event_xml(n, notes):
    role, trig = n['role'], n.get('trigger') or 'none'
    msg = '<TriggerResultMessage%s><Message Id="%s" /></TriggerResultMessage>'
    if role == 'start':
        if trig in ('timer', 'message'):
            notes.append('start event dengan trigger %s ditulis berdasarkan analogi (belum terverifikasi di Bizagi)' % trig)
            inner = '<TriggerTimer />' if trig == 'timer' else msg % ('', uid())
            return '<Event><StartEvent Trigger="%s">%s</StartEvent></Event>' % (trig.capitalize(), inner)
        return '<Event><StartEvent Trigger="None" /></Event>'
    if role == 'end':
        if trig in ('message', 'terminate', 'error'):
            notes.append('hasil end event %s ditulis berdasarkan analogi (belum terverifikasi di Bizagi)' % trig)
            return '<Event><EndEvent Result="%s" /></Event>' % trig.capitalize()
        return '<Event><EndEvent Result="None" /></Event>'
    attached = ''
    if role == 'boundary':
        attached = ' Target="%s"%s IsAttached="true"' % (n['attached_to'],
                                                         '' if n.get('interrupting', True) else ' Interrupting="false"')
    if trig == 'timer':
        inner = '<TriggerTimer />'
    elif trig == 'error':
        inner = '<ResultError />'
    elif trig == 'link':
        nm = enc_name((n.get('link') or n.get('name') or '').strip())
        inner = '<TriggerResultLink%s Name="%s" />' % (' CatchThrow="THROW"' if role == 'throw' else '', nm)
    elif trig == 'message':
        if role == 'throw':
            notes.append('message throw event ditulis berdasarkan analogi (belum terverifikasi di Bizagi)')
        inner = msg % (' CatchThrow="THROW"' if role == 'throw' else '', uid())
    else:
        if trig not in ('none', None):
            notes.append('trigger event %s tidak didukung di .bpm; ditulis sebagai intermediate event biasa' % trig)
        return '<Event><IntermediateEvent Trigger="None"%s /></Event>' % attached
    return '<Event><IntermediateEvent Trigger="%s"%s>%s</IntermediateEvent></Event>' % (trig.capitalize(), attached, inner)


def _gateway_xml(m, n):
    s = n['sub']
    ins, outs = len(m.in_flows(n['id'])), len(m.out_flows(n['id']))
    direction = 'Converging' if ins > 1 and outs <= 1 else 'Diverging'
    if s == 'exclusive':
        return '<Route MarkerVisible="true" GatewayDirection="%s" />' % direction
    if s == 'eventBased':
        return '<Route ExclusiveType="Event" GatewayDirection="Diverging" />'
    return '<Route GatewayType="%s" GatewayDirection="%s" />' % (s.capitalize(), direction)


def _fresh_activity(m, n, notes):
    i, nm = n['id'], n.get('name', '')
    x, y, w, h = n['x'], n['y'], n['w'], n['h']
    lb = n.get('lb')
    k = n['kind']
    if k == 'task':
        return ('<Activity Id="%s" Name=%s><Description />%s<Performers /><Documentation /><Loop LoopType="None" />%s'
                '<ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" Value=%s /></ExtendedAttributes></Activity>'
                % (i, q(nm), _task_impl(n), _ngi(x, y, w, h, 'task'), q(RT_TASK)))
    if k == 'subprocess':
        exp = n.get('exp', (270, 180))
        return ('<Activity Id="%s" Name=%s><Description /><BlockActivity ActivitySetId="%s" /><Performers /><Documentation />'
                '<Loop LoopType="None" />%s<ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" Value=%s />'
                '</ExtendedAttributes></Activity>'
                % (i, q(nm), i, _ngi(x, y, w, h, 'sub', extra=' Expanded="false" ExpandedWidth="%s" ExpandedHeight="%s"'
                                     % (_n(exp[0]), _n(exp[1]))), q(RT_TASK)))
    if k == 'gateway':
        return ('<Activity Id="%s" Name=%s><Description />%s<Documentation />%s<ExtendedAttributes /></Activity>'
                % (i, q(nm), _gateway_xml(m, n), _ngi(x, y, w, h, 'gateway', lb or (x + w, y - 30, 90, 30))))
    role = n['role']
    kind = 'start' if role == 'start' else 'end' if role == 'end' else 'inter'
    rt = ''
    if role == 'start':
        rt = '<ExtendedAttribute Name="RuntimeProperties" Value="{}" />'
    elif role in ('catch', 'throw') and n.get('trigger') == 'timer':
        rt = '<ExtendedAttribute Name="RuntimeProperties" Value="{&quot;cost&quot;:0}" />'
    default_lb = (x - 30, y + h + 4, 90, 30) if role != 'boundary' else (x, y, w, h)
    return ('<Activity Id="%s" Name=%s><Description />%s<Documentation />%s<ExtendedAttributes>%s</ExtendedAttributes></Activity>'
            % (i, q(nm), _event_xml(n, notes), _ngi(x, y, w, h, kind, lb or default_lb), rt))


def _set_text(g, t):
    for k, v in zip(('TextX', 'TextY', 'TextWidth', 'TextHeight'), t):
        g.set(k, _n(v))


def _activity_el(m, n, notes):
    fr = fresh(_fresh_activity(m, n, notes))
    if not n.get('bz'):
        return fr
    if n.get('bz_sig') != sig(n):
        notes.append('elemen %r berubah tipe: data khusus Bizagi miliknya direset' % (n.get('name') or n['id']))
        return fr
    o = parse(n['bz'])
    nm = n.get('name') or ''
    if (o.get('Name') or '') != nm:
        o.set('Name', nm)
    g = o.find('.//x:NodeGraphicsInfo', ns)
    og = n.get('bz_geo')
    geo = (n['x'], n['y'], n['w'], n['h'])
    lb, olb = n.get('lb'), n.get('bz_lb')
    lb_changed = lb is not None and not (olb and all(close(a, b) for a, b in zip(lb, olb)))
    if og is None or not all(close(a, b) for a, b in zip(geo, og)) or lb_changed:
        c = g.find('x:Coordinates', ns)
        c.set('XCoordinate', _n(n['x']))
        c.set('YCoordinate', _n(n['y']))
        g.set('Width', _n(n['w']))
        g.set('Height', _n(n['h']))
        if n['kind'] in ('task', 'subprocess'):
            _set_text(g, geo)
        elif lb:
            _set_text(g, lb)
        elif og and g.get('TextX') is not None:
            _set_text(g, (float(g.get('TextX')) + n['x'] - og[0], float(g.get('TextY')) + n['y'] - og[1],
                          float(g.get('TextWidth') or 90), float(g.get('TextHeight') or 30)))
    return o


def _flow_el(f, notes):
    pts = f.get('points') or []
    if not pts:
        notes.append('flow %s tidak punya waypoint di sumber; ditulis tanpa rute' % f['id'])
    cond = '<Condition Type="CONDITION"><Expression /></Condition>' if f.get('label') else '<Condition />'
    nameattr = ' Name=%s' % q(f['label']) if f.get('label') else ''
    lp = f.get('lpos') or ((pts[0][0], pts[0][1] - 20, 90, 30) if pts else (0, 0, 90, 30))
    coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(px), _n(py)) for px, py in pts)
    fr = fresh('<Transition Id="%s" From="%s" To="%s"%s>%s<Description /><ConnectorGraphicsInfos>'
               '<ConnectorGraphicsInfo ToolId="BizAgi_Process_Modeler" BorderColor="-16777216" TextX="%s" TextY="%s" '
               'TextWidth="%s" TextHeight="%s">%s%s%s</ConnectorGraphicsInfo></ConnectorGraphicsInfos><ExtendedAttributes />'
               '</Transition>' % (f['id'], f['from'], f['to'], nameattr, cond, _n(lp[0]), _n(lp[1]), _n(lp[2]),
                                  _n(lp[3]), FMT % (8, 'false'), TAIL, coords))
    if not f.get('bz'):
        return fr
    o = parse(f['bz'])
    o.set('From', f['from'])
    o.set('To', f['to'])
    lab = f.get('label') or ''
    if (o.get('Name') or '') != lab:
        if lab:
            o.set('Name', lab)
        else:
            del o.attrib['Name']
        old = o.find('x:Condition', ns)
        o.replace(old, fr.find('x:Condition', ns))
    if not same_pts(pts, f.get('bz_pts')):
        cg = o.find('.//x:ConnectorGraphicsInfo', ns)
        for c in cg.findall('x:Coordinates', ns):
            cg.remove(c)
        for c in fr.findall('.//x:ConnectorGraphicsInfo/x:Coordinates', ns):
            cg.append(c)
        fg = fr.find('.//x:ConnectorGraphicsInfo', ns)
        for k in ('TextX', 'TextY', 'TextWidth', 'TextHeight'):
            cg.set(k, fg.get(k))
    return o


def _process_rt(name):
    now = datetime.now().isoformat()
    return q('{"processClassProperties":{"displayName":"%s","accessType":"Process","order":1,"useParentCaseNumber":true,'
             '"enableAlarms":true,"enableNotifications":true,"creationDate":"%s"},"processProperties":{"version":'
             '{"numberVersion":"1.0","isActive":true},"versionCreationDate":"%s","supportsScopes":true,'
             '"caseAccessType":"Public","renderVersion":2,"formsVersion":0}}' % (name, now, now))


def _lane_el(p, l):
    fr = fresh('<Lane Id="%s" Name=%s ParentPool="%s"><NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" '
               'Height="%s" Width="%s" BorderColor="-11513776" FillColor="-1" BorderVisible="false" TextX="%s" '
               'TextY="%s" TextWidth="%s" TextHeight="%s"><Coordinates XCoordinate="50" YCoordinate="%s" />%s%s'
               '</NodeGraphicsInfo></NodeGraphicsInfos><Documentation /><ExtendedAttributes /></Lane>'
               % (l['id'], q(l['name']), p['id'], _n(l['h']), _n(p['w'] - 50), _n(p['x'] + 50), _n(l['y']),
                  _n(p['w'] - 50), _n(l['h']), _n(l['y'] - p['y']), FMT % (8, 'true'), TAIL))
    if not l.get('bz'):
        return fr
    o = parse(l['bz'])
    if (o.get('Name') or '') != (l['name'] or ''):
        o.set('Name', l['name'])
    o.set('ParentPool', p['id'])
    og = l.get('bz_geo')
    if og is None or not (close(l['y'], og[0]) and close(l['h'], og[1])) or not close(p['w'] - 50, float(
            o.find('.//x:NodeGraphicsInfo', ns).get('Width'))):
        g, fg = o.find('.//x:NodeGraphicsInfo', ns), fr.find('.//x:NodeGraphicsInfo', ns)
        for k in ('Height', 'Width', 'TextX', 'TextY', 'TextWidth', 'TextHeight'):
            g.set(k, fg.get(k))
        g.find('x:Coordinates', ns).set('YCoordinate', fg.find('x:Coordinates', ns).get('YCoordinate'))
    return o


def _pool_el(m, p, proc_id):
    lanes = [_lane_el(p, l) for l in p['lanes']]
    fr = fresh('<Pool Id="%s" Name=%s Process="%s" BoundaryVisible="true"><Lanes />'
               '<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="%s" Width="%s" '
               'BorderColor="-16777216" FillColor="-1"><Coordinates XCoordinate="%s" YCoordinate="%s" />%s'
               '<TextDirection xsi:nil="true" /></NodeGraphicsInfo></NodeGraphicsInfos></Pool>'
               % (p['id'], q(p['name']), proc_id, _n(p['h']), _n(p['w']), _n(p['x']), _n(p['y']), FMT % (10, 'true')))
    if p.get('bz'):
        o = parse(p['bz'])
        if (o.get('Name') or '') != (p['name'] or ''):
            o.set('Name', p['name'])
        g = o.find('.//x:NodeGraphicsInfo', ns)
        geo = (p['x'], p['y'], p['w'], p['h'])
        if not all(close(a, b) for a, b in zip(geo, p.get('bz_geo', (None,) * 4) if p.get('bz_geo') else (1e9,) * 4)):
            c = g.find('x:Coordinates', ns)
            c.set('XCoordinate', _n(p['x']))
            c.set('YCoordinate', _n(p['y']))
            g.set('Width', _n(p['w']))
            g.set('Height', _n(p['h']))
        fr = o
    le = fr.find('x:Lanes', ns)
    for ch in list(le):
        le.remove(ch)
    for l in lanes:
        le.append(l)
    return fr


def _proc_el(p, proc_id, acts, trs, sets, name):
    if p.get('bz_proc'):
        o = parse(p['bz_proc'])
        if (o.get('Name') or '') != name:
            o.set('Name', name)
    else:
        now = datetime.now().isoformat()
        o = fresh('<WorkflowProcess Id="%s" Name=%s><ProcessHeader><Created>%s</Created><Description /></ProcessHeader>'
                  '<RedefinableHeader><Author /><Version /><Countrykey>CO</Countrykey></RedefinableHeader>'
                  '<DataInputOutputs /><ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" Value=%s />'
                  '</ExtendedAttributes></WorkflowProcess>' % (proc_id, q(name), now, _process_rt(name)))
    for ch in list(o):
        if _ln(ch) in ('ActivitySets', 'Activities', 'Transitions'):
            o.remove(ch)
    kids = list(o)
    pos = next((i + 1 for i, c in enumerate(kids) if _ln(c) == 'RedefinableHeader'), len(kids))
    s_el = etree.Element('{%s}ActivitySets' % NS)
    for s in sets:
        s_el.append(s)
    o.insert(pos, s_el)
    new = []
    if acts:
        a_el = etree.Element('{%s}Activities' % NS)
        for a in acts:
            a_el.append(a)
        new.append(a_el)
    if trs:
        t_el = etree.Element('{%s}Transitions' % NS)
        for t in trs:
            t_el.append(t)
        new.append(t_el)
    kids = list(o)
    at = next((i for i, c in enumerate(kids) if _ln(c) == 'ExtendedAttributes'), len(kids))
    for k, el in enumerate(new):
        o.insert(at + k, el)
    return o


def _set_el(m, n, ch, notes):
    sa = [_activity_el(ch, c, notes) for c in ch.nodes.values()]
    st = [_flow_el(f, notes) for f in ch.flows]
    if n.get('bz_set'):
        o = parse(n['bz_set'])
        if (o.get('Name') or '') != (n.get('name') or ''):
            o.set('Name', n.get('name') or '')
    else:
        o = fresh('<ActivitySet Id="%s" Name=%s><Associations /><Artifacts /></ActivitySet>' % (n['id'], q(n.get('name'))))
    a_el = etree.SubElement(o, '{%s}Activities' % NS)
    for a in sa:
        a_el.append(a)
    t_el = etree.SubElement(o, '{%s}Transitions' % NS)
    for t in st:
        t_el.append(t)
    return o


def _geom_patch(el, o_geo, geo):
    g = el.find('.//x:NodeGraphicsInfo', ns)
    if o_geo is None or not all(close(a, b) for a, b in zip(geo, o_geo)):
        c = g.find('x:Coordinates', ns)
        c.set('XCoordinate', _n(geo[0]))
        c.set('YCoordinate', _n(geo[1]))
        g.set('Width', _n(geo[2]))
        g.set('Height', _n(geo[3]))


def _write_pieces(m, notes):
    """Mengembalikan (elemen pool, elemen process, elemen message flow, elemen association, elemen artifact)."""
    pools, procs, artifacts, assocs, mfl = [], [], [], [], []
    skipped = set()
    for p in m.pools:
        proc_id = p.get('proc_id') or uid()
        acts, trs, sets = [], [], []
        if not p['blackbox']:
            for n in m.nodes.values():
                if n.get('pool') != p['id'] or n['kind'] == 'artifact':
                    continue
                if n['kind'] == 'subprocess':
                    ch = n.get('children')
                    sets.append(_set_el(m, n, ch if ch is not None else Model(n['name']), notes))
                acts.append(_activity_el(m, n, notes))
            for f in m.flows:
                src = m.nodes[f['from']]
                owner = m.nodes[src['attached_to']] if src['role'] == 'boundary' else src
                if owner.get('pool') == p['id']:
                    trs.append(_flow_el(f, notes))
        pools.append(_pool_el(m, p, proc_id))
        procs.append(_proc_el(p, proc_id, acts, trs, sets, p['name']))
    for f in m.mflows:
        pts = f.get('points') or []
        coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(a), _n(b)) for a, b in pts)
        t = pts[0] if pts else (0, 0)
        fr = fresh('<MessageFlow Id="%s" Source="%s" Target="%s"><ConnectorGraphicsInfos><ConnectorGraphicsInfo '
                   'ToolId="BizAgi_Process_Modeler" BorderColor="-16777216" TextX="%s" TextY="%s">%s%s%s'
                   '</ConnectorGraphicsInfo></ConnectorGraphicsInfos><ExtendedAttributes><ExtendedAttribute '
                   'Name="RuntimeProperties" Value="{}" /></ExtendedAttributes></MessageFlow>'
                   % (f['id'], f['from'], f['to'], _n(t[0]), _n(t[1]), FMT % (8, 'false'), TAIL, coords))
        if f.get('bz'):
            o = parse(f['bz'])
            o.set('Source', f['from'])
            o.set('Target', f['to'])
            if not same_pts(pts, f.get('bz_pts')):
                cg = o.find('.//x:ConnectorGraphicsInfo', ns)
                for c in cg.findall('x:Coordinates', ns):
                    cg.remove(c)
                for c in fr.findall('.//x:ConnectorGraphicsInfo/x:Coordinates', ns):
                    cg.append(c)
            fr = o
        mfl.append(fr)
    for n in m.nodes.values():
        if n['kind'] != 'artifact':
            continue
        if n['sub'] == 'annotation' and n.get('x') is not None:
            fr = fresh('<Artifact BizAgiArtifactTypeSpecified="false" Id="%s" ArtifactType="Annotation" TextAnnotation=%s>'
                       '<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="%s" Width="%s" '
                       'BorderColor="-2763307" FillColor="-2763307" BorderVisible="false"><Coordinates XCoordinate="%s" '
                       'YCoordinate="%s" />%s%s</NodeGraphicsInfo></NodeGraphicsInfos><Documentation /></Artifact>'
                       % (n['id'], q(n['name']), _n(n['h']), _n(n['w']), _n(n['x']), _n(n['y']), FMT % (8, 'false'), TAIL))
            if n.get('bz'):
                o = parse(n['bz'])
                if (o.get('TextAnnotation') or '') != (n.get('name') or ''):
                    o.set('TextAnnotation', n.get('name') or '')
                _geom_patch(o, n.get('bz_geo'), (n['x'], n['y'], n['w'], n['h']))
                fr = o
            artifacts.append(fr)
        else:
            skipped.add(n['id'])
            notes.append('%s %r TIDAK ditulis ke .bpm (belum ada bentuk Bizagi yang terverifikasi); hanya tetap ada di .bpmn sumber'
                         % (n['sub'], n.get('name') or n['id']))
    for a in m.assocs:
        if a['from'] in skipped or a['to'] in skipped or not a.get('points'):
            continue
        coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(px), _n(py)) for px, py in a['points'])
        fr = fresh('<Association Id="%s" Source="%s" Target="%s"><ConnectorGraphicsInfos><ConnectorGraphicsInfo '
                   'ToolId="BizAgi_Process_Modeler" BorderColor="-16777216">%s%s%s</ConnectorGraphicsInfo>'
                   '</ConnectorGraphicsInfos><ExtendedAttributes /></Association>'
                   % (a['id'], a['from'], a['to'], FMT % (8, 'false'), TAIL, coords))
        if a.get('bz'):
            o = parse(a['bz'])
            o.set('Source', a['from'])
            o.set('Target', a['to'])
            if not same_pts(a['points'], a.get('bz_pts')):
                cg = o.find('.//x:ConnectorGraphicsInfo', ns)
                for c in cg.findall('x:Coordinates', ns):
                    cg.remove(c)
                for c in fr.findall('.//x:ConnectorGraphicsInfo/x:Coordinates', ns):
                    cg.append(c)
            fr = o
        assocs.append(fr)
    return pools, procs, mfl, assocs, artifacts


def _asset(*parts):
    with open(os.path.join(ASSETS, *parts), 'rb') as fh:
        return fh.read()


def write_bpm(m, path, author='bpmn-tools', extra_files=None):
    notes = list(m.notes)
    bz = m.bz or {}
    now = datetime.now().isoformat()
    pools, procs, mfl, assocs, artifacts = _write_pieces(m, notes)
    diag_name = bz.get('diag_name') or (uid() + '.diag')
    diag_id = diag_name[:-5]
    # pool "Main Process" tersembunyi (selalu ada di berkas Bizagi)
    if bz.get('hidden_pool'):
        hidden_pool, hidden_proc = parse(bz['hidden_pool']), parse(bz['hidden_proc']) if bz.get('hidden_proc') else None
    else:
        hp, hpr = uid(), uid()
        hidden_pool = fresh('<Pool Id="%s" Name="Main Process" Process="%s" BoundaryVisible="false"><Lanes />'
                            '<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="350" Width="700" '
                            'BorderColor="-16777216" FillColor="-1"><Coordinates XCoordinate="30" YCoordinate="30" />%s'
                            '<TextDirection xsi:nil="true" /></NodeGraphicsInfo></NodeGraphicsInfos></Pool>'
                            % (hp, hpr, FMT % (10, 'true')))
        hidden_proc = None
    if hidden_proc is None:
        hidden_proc = _proc_el({}, hidden_pool.get('Process'), [], [], [], 'Main Process')
    # kerangka package
    if bz.get('pkg'):
        pkg = parse(bz['pkg'])
    else:
        pkg = fresh('<Package OnlyOneProcess="false" Id="%s" Name="Diagram 1"><PackageHeader><XPDLVersion>2.2</XPDLVersion>'
                    '<Vendor>Bizagi Process Modeler.</Vendor><Created>%s</Created><ModificationDate>%s</ModificationDate>'
                    '<Description>Diagram 1</Description><Documentation /><CreationVersion>4.3.0.008</CreationVersion>'
                    '<Version>4.3.0.008</Version></PackageHeader><RedefinableHeader><Author>%s</Author><Version>1.0</Version>'
                    '<Countrykey>CO</Countrykey></RedefinableHeader><ExternalPackages /><ExtendedAttributes /></Package>'
                    % (diag_id, now, now, author))
        pkg = etree.fromstring(etree.tostring(pkg))
        pkg.set('Id', diag_id)
    for ch in list(pkg):
        if _ln(ch) in ('Pools', 'MessageFlows', 'Associations', 'Artifacts', 'WorkflowProcesses'):
            pkg.remove(ch)
    kids = list(pkg)
    at = next((i for i, c in enumerate(kids) if _ln(c) == 'ExtendedAttributes'), len(kids))
    dyn = []
    for tag, items in (('Pools', [hidden_pool] + pools), ('MessageFlows', mfl), ('Associations', assocs),
                       ('Artifacts', artifacts), ('WorkflowProcesses', [hidden_proc] + procs)):
        if items:
            e = etree.Element('{%s}%s' % (NS, tag))
            for it in items:
                e.append(it)
            dyn.append(e)
    for k, e in enumerate(dyn):
        pkg.insert(at + k, e)
    body = _strip_decl(etree.tostring(pkg, encoding='unicode'))
    diagram_xml = guidify('<?xml version="1.0"?>\r\n' + body)
    etree.fromstring(diagram_xml.split('\r\n', 1)[1].encode('utf-8'))          # pemeriksaan well-formed
    # ExtendedAttributeValues dalam format Bizagi sendiri; entri yang tersimpan di berkas sumber dipertahankan
    old_eav = {}
    if bz.get('dfiles', {}).get('ExtendedAttributeValues.xml'):
        for e in parse(bz['dfiles']['ExtendedAttributeValues.xml']):
            if _ln(e) == 'ElementAttributeValues' and e.get('ElementId'):
                old_eav[e.get('ElementId')] = '  ' + etree.tostring(e, encoding='unicode').strip() + '\r\n'
    eav_out = eav_xml(diagram_xml, old_eav).encode('utf-8')
    dbuf = io.BytesIO()
    with zipfile.ZipFile(dbuf, 'w', zipfile.ZIP_DEFLATED) as z:
        df = bz.get('dfiles')
        if df:
            for nme, data in df.items():
                if nme != 'ExtendedAttributeValues.xml':
                    z.writestr(nme, data)
        else:
            z.writestr('Actions.xml', _asset('Actions.xml'))
            z.writestr('BPSimData.xml', BPSIM_SHELL % (uuid.uuid4(), author))
            z.writestr('BPSimDataResult.xml', _asset('BPSimDataResult.xml'))
        z.writestr('Diagram.xml', diagram_xml.encode('utf-8'))
        z.writestr('ExtendedAttributeValues.xml', eav_out)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(diag_name, dbuf.getvalue())
        files = bz.get('files')
        if files:
            for nme, data in files.items():
                if nme not in (extra_files or {}):
                    z.writestr(nme, data)
        else:
            info = ('<?xml version="1.0"?>\r\n<BizAgiModelInfo xmlns:xsd="%s" xmlns:xsi="%s" CreationVersion="4.3.0.008" '
                    'FilePersistenceVersion="5" ModifiedVersion="4.3.0.008" ModifiedDate="%s" IsInCollaboration="false" />'
                    % (XSD, XSI, now))
            z.writestr('ModelInfo.xml', info)
            z.writestr('Participants.xml', _asset('Participants.xml'))
            z.writestr('Preferences.bpp', _asset('Preferences.bpp'))
            for fn in ('DocumentationSettings.xml', 'PrintingPreferences.xml', 'UserPreferences.xml'):
                z.writestr('Users/Default/' + fn, _asset('Users', 'Default', fn).replace(b'{DIAG_ID}', diag_id.encode()))
        for nme, data in (extra_files or {}).items():
            z.writestr(nme, data)
    return sorted(set(notes))
