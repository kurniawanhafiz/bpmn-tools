"""Penulis dan pembaca .bpm Bizagi Modeler (zip di dalam zip, XPDL 2.2).

Semua yang ditulis di sini meniru XML yang disimpan Bizagi sendiri (lihat references/bizagi-format.md).
Konstruksi yang belum pernah terlihat di berkas Bizagi asli didaftar di UNVERIFIED dan dilaporkan sebagai catatan.
"""
import io
import os
import re
import uuid
import zipfile
from datetime import datetime
from xml.sax.saxutils import quoteattr

from lxml import etree

from .model import Model, uid

NS = 'http://www.wfmc.org/2009/XPDL2.2'
ns = {'x': NS}
BOILER = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'assets', 'bpm_boilerplate')

COL = {  # (BorderColor, FillColor) sesuai penyimpanan Bizagi
    'task': (-16553830, -1249281), 'start': (-10311914, -1638505), 'end': (-6750208, -1135958),
    'inter': (-6909623, -66833), 'gateway': (-5855715, -52), 'sub': (-16553830, -1249281),
    'note': (-2763307, -2763307),
}
FMT = ('<Formatting><Alignment>Center</Alignment><FontName>Segoe UI</FontName><SizeFont>%s</SizeFont>'
       '<Bold>%s</Bold><Italic>false</Italic><Strikeout>false</Strikeout><Underline>false</Underline>'
       '<ColorFont>-16777216</ColorFont></Formatting>')
TAIL = '<TextDirection xsi:nil="true" /><TextBackgroundColor>16777215</TextBackgroundColor>'
UNVERIFIED = ('message throw event', 'message/timer start event', 'message/terminate end event', 'signal event',
              'data object', 'data store')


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
    """Bizagi menyimpan setiap Id sebagai GUID. Id yang bukan GUID (slug dari spec, id dari .bpmn) membuat Bizagi menolak
    berkas, jadi tiap Id diganti GUID baru di semua tempat yang merujuknya (Id, From, To, Process, ParentPool, ActivitySetId...).
    Sub-process mempertahankan ActivitySet/@Id == Activity/@Id, persis seperti yang ditulis Bizagi."""
    ids = {m.group(1) for m in re.finditer(r'\bId="([^"]*)"', diagram_xml)}
    mp = {i: str(uuid.uuid4()) for i in sorted(ids) if not GUID_RE.match(i)}
    if not mp:
        return diagram_xml
    return _ID_ATTR.sub(lambda m: '%s="%s"' % (m.group(1), mp.get(m.group(2), m.group(2))), diagram_xml)


def eav_xml(diagram_xml, keep=None):
    """ExtendedAttributeValues.xml seperti yang ditulis Bizagi: root DiagramAttributeValues, satu ElementAttributeValues per pool
    yang terlihat, per activity tingkat atas, dan per transition tingkat atas (anak sub-process yang diciutkan dan pool tersembunyi tidak didaftar).
    Nama root/anak yang salah di sini membuat Bizagi berhenti dengan 'There is an error in XML document (2, 2)'."""
    root = etree.fromstring(diagram_xml.split('\r\n', 1)[1].encode('utf-8'))
    ids = [p.get('Id') for p in root.iterfind('.//x:Pool', ns) if p.get('BoundaryVisible') != 'false']
    for wp in root.iterfind('.//x:WorkflowProcess', ns):
        ids += [a.get('Id') for a in wp.iterfind('x:Activities/x:Activity', ns)]
        ids += [t.get('Id') for t in wp.iterfind('x:Transitions/x:Transition', ns)]
    keep = keep or {}
    return _EAV_HEAD + ''.join(keep.get(i) or _EAV_ITEM % i for i in ids) + '</DiagramAttributeValues>'


def q(s):
    s = '' if s is None else str(s)
    return quoteattr(s).replace('\n', '&#10;')


def enc_name(s):
    """Mirip XmlConvert.EncodeName (Bizagi menyimpan nama link dengan cara ini)."""
    return ''.join(c if re.match(r'[A-Za-z0-9_\-.]', c) else '_x%04X_' % ord(c) for c in s).replace('_x0020_', '_x0020_')


def _n(v):
    v = round(float(v), 1)
    return str(int(v)) if v == int(v) else str(v)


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
    ins = len(m.in_flows(n['id']))
    outs = len(m.out_flows(n['id']))
    direction = 'Converging' if ins > 1 and outs <= 1 else 'Diverging'
    if s == 'exclusive':
        return '<Route MarkerVisible="true" GatewayDirection="%s" />' % direction
    if s == 'eventBased':
        return '<Route ExclusiveType="Event" GatewayDirection="Diverging" />'
    return '<Route GatewayType="%s" GatewayDirection="%s" />' % (s.capitalize(), direction)


def _activity(m, n, notes, ox=0, oy=0):
    i, nm = n['id'], n.get('name', '')
    x, y, w, h = n['x'] + ox, n['y'] + oy, n['w'], n['h']
    lb = n.get('lb')
    lbt = (lb[0] + ox, lb[1] + oy, lb[2], lb[3]) if lb else None
    k = n['kind']
    if k == 'task':
        rt = '{"cost":0,"priority":0,"notifyOnMobile":false,"isSingleton":false,"isConditional":false}'
        return ('<Activity Id="%s" Name=%s><Description />%s<Performers /><Documentation /><Loop LoopType="None" />%s'
                '<ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" Value=%s /></ExtendedAttributes></Activity>'
                % (i, q(nm), _task_impl(n), _ngi(x, y, w, h, 'task'), q(rt)))
    if k == 'subprocess':
        exp = n.get('exp', (270, 180))
        rt = '{"cost":0,"priority":0,"notifyOnMobile":false,"isSingleton":false,"isConditional":false}'
        return ('<Activity Id="%s" Name=%s><Description /><BlockActivity ActivitySetId="%s" /><Performers /><Documentation />'
                '<Loop LoopType="None" />%s<ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" Value=%s />'
                '</ExtendedAttributes></Activity>'
                % (i, q(nm), i, _ngi(x, y, w, h, 'sub', extra=' Expanded="false" ExpandedWidth="%s" ExpandedHeight="%s"'
                                     % (_n(exp[0]), _n(exp[1]))), q(rt)))
    if k == 'gateway':
        return ('<Activity Id="%s" Name=%s><Description />%s<Documentation />%s<ExtendedAttributes /></Activity>'
                % (i, q(nm), _gateway_xml(m, n), _ngi(x, y, w, h, 'gateway', lbt or (x + w, y - 30, 90, 30))))
    # events
    role = n['role']
    kind = 'start' if role == 'start' else 'end' if role == 'end' else 'inter'
    rt = ''
    if role == 'start':
        rt = '<ExtendedAttribute Name="RuntimeProperties" Value="{}" />'
    elif role in ('catch', 'throw') and n.get('trigger') == 'timer':
        rt = '<ExtendedAttribute Name="RuntimeProperties" Value="{&quot;cost&quot;:0}" />'
    default_lb = (x - 30, y + h + 4, 90, 30) if role != 'boundary' else (x, y, w, h)
    return ('<Activity Id="%s" Name=%s><Description />%s<Documentation />%s<ExtendedAttributes>%s</ExtendedAttributes></Activity>'
            % (i, q(nm), _event_xml(n, notes), _ngi(x, y, w, h, kind, lbt or default_lb), rt))


def _transition(f, ox=0, oy=0):
    pts = f.get('points') or []
    cond = '<Condition Type="CONDITION"><Expression /></Condition>' if f.get('label') else '<Condition />'
    nameattr = ' Name=%s' % q(f['label']) if f.get('label') else ''
    lp = f.get('lpos') or ((pts[0][0], pts[0][1] - 20, 90, 30) if pts else (0, 0, 90, 30))
    coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(px + ox), _n(py + oy)) for px, py in pts)
    return ('<Transition Id="%s" From="%s" To="%s"%s>%s<Description /><ConnectorGraphicsInfos>'
            '<ConnectorGraphicsInfo ToolId="BizAgi_Process_Modeler" BorderColor="-16777216" TextX="%s" TextY="%s" '
            'TextWidth="%s" TextHeight="%s">%s%s%s</ConnectorGraphicsInfo></ConnectorGraphicsInfos><ExtendedAttributes />'
            '</Transition>' % (f['id'], f['from'], f['to'], nameattr, cond, _n(lp[0] + ox), _n(lp[1] + oy),
                               _n(lp[2]), _n(lp[3]), FMT % (8, 'false'), TAIL, coords))


def _process_rt(name):
    now = datetime.now().isoformat()
    return q('{"processClassProperties":{"displayName":"%s","accessType":"Process","order":1,"useParentCaseNumber":true,'
             '"enableAlarms":true,"enableNotifications":true,"creationDate":"%s"},"processProperties":{"version":'
             '{"numberVersion":"1.0","isActive":true},"versionCreationDate":"%s","supportsScopes":true,'
             '"caseAccessType":"Public","renderVersion":2,"formsVersion":0}}' % (name, now, now))


def write_bpm(m, path, author='create-bpmn'):
    notes = m.notes
    diag_id = uid()
    now = datetime.now().isoformat()
    pools_xml, procs_xml, mflow_xml = [], [], []
    hidden_pool, hidden_proc = uid(), uid()
    pools_xml.append('<Pool Id="%s" Name="Main Process" Process="%s" BoundaryVisible="false"><Lanes />'
                     '<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="350" Width="700" '
                     'BorderColor="-16777216" FillColor="-1"><Coordinates XCoordinate="30" YCoordinate="30" />%s%s'
                     '</NodeGraphicsInfo></NodeGraphicsInfos></Pool>' % (hidden_pool, hidden_proc, FMT % (10, 'true'),
                                                                        '<TextDirection xsi:nil="true" />'))
    procs_xml.append('<WorkflowProcess Id="%s" Name="Main Process"><ProcessHeader><Created>%s</Created><Description />'
                     '</ProcessHeader><RedefinableHeader><Author /><Version /><Countrykey>CO</Countrykey></RedefinableHeader>'
                     '<ActivitySets /><DataInputOutputs /><ExtendedAttributes><ExtendedAttribute Name="RuntimeProperties" '
                     'Value=%s /></ExtendedAttributes></WorkflowProcess>' % (hidden_proc, now, _process_rt('Main Process')))
    artifacts, assocs = [], []
    skipped = set()
    for p in m.pools:
        proc_id = uid()
        lanes = ''
        if p['lanes']:
            ls = []
            for l in p['lanes']:
                ls.append('<Lane Id="%s" Name=%s ParentPool="%s"><NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" '
                          'Height="%s" Width="%s" BorderColor="-11513776" FillColor="-1" BorderVisible="false" TextX="%s" '
                          'TextY="%s" TextWidth="%s" TextHeight="%s"><Coordinates XCoordinate="50" YCoordinate="%s" />%s%s'
                          '</NodeGraphicsInfo></NodeGraphicsInfos><Documentation /><ExtendedAttributes /></Lane>'
                          % (uid(), q(l['name']), p['id'], _n(l['h']), _n(p['w'] - 50), _n(p['x'] + 50), _n(l['y']),
                             _n(p['w'] - 50), _n(l['h']), _n(l['y'] - p['y']), FMT % (8, 'true'), TAIL))
            lanes = '<Lanes>%s</Lanes>' % ''.join(ls)
        else:
            lanes = '<Lanes />'
        pools_xml.append('<Pool Id="%s" Name=%s Process="%s" BoundaryVisible="true">%s<NodeGraphicsInfos>'
                         '<NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="%s" Width="%s" BorderColor="-16777216" '
                         'FillColor="-1"><Coordinates XCoordinate="%s" YCoordinate="%s" />%s<TextDirection xsi:nil="true" />'
                         '</NodeGraphicsInfo></NodeGraphicsInfos></Pool>'
                         % (p['id'], q(p['name']), proc_id, lanes, _n(p['h']), _n(p['w']), _n(p['x']), _n(p['y']),
                            FMT % (10, 'true')))
        acts, trs, sets = [], [], []
        if not p['blackbox']:
            for n in m.nodes.values():
                if n.get('pool') != p['id'] or n['kind'] == 'artifact':
                    continue
                if n['kind'] == 'subprocess':
                    ch = n.get('children')
                    sa, st = [], []
                    if ch is not None:
                        for c in ch.nodes.values():
                            sa.append(_activity(ch, c, notes, 40, 40))
                        for f in ch.flows:
                            st.append(_transition(f, 40, 40))
                    sets.append('<ActivitySet Id="%s" Name=%s><Associations /><Artifacts /><Activities>%s</Activities>'
                                '<Transitions>%s</Transitions></ActivitySet>' % (n['id'], q(n['name']), ''.join(sa), ''.join(st)))
                acts.append(_activity(m, n, notes))
            for n in m.nodes.values():
                if n['role'] == 'boundary' and m.nodes[n['attached_to']].get('pool') == p['id']:
                    pass
            for f in m.flows:
                src = m.nodes[f['from']]
                owner = m.nodes[src['attached_to']] if src['role'] == 'boundary' else src
                if owner.get('pool') == p['id']:
                    trs.append(_transition(f))
        procs_xml.append('<WorkflowProcess Id="%s" Name=%s><ProcessHeader><Created>%s</Created><Description /></ProcessHeader>'
                         '<RedefinableHeader><Author /><Version /><Countrykey>CO</Countrykey></RedefinableHeader>'
                         '<ActivitySets>%s</ActivitySets><DataInputOutputs />%s%s<ExtendedAttributes>'
                         '<ExtendedAttribute Name="RuntimeProperties" Value=%s /></ExtendedAttributes></WorkflowProcess>'
                         % (proc_id, q(p['name']), now, ''.join(sets),
                            ('<Activities>%s</Activities>' % ''.join(acts)) if acts else '',
                            ('<Transitions>%s</Transitions>' % ''.join(trs)) if trs else '', _process_rt(p['name'])))
    # message flow
    for f in m.mflows:
        pts = f.get('points') or []
        coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(a), _n(b)) for a, b in pts)
        t = pts[0] if pts else (0, 0)
        mflow_xml.append('<MessageFlow Id="%s" Source="%s" Target="%s"><ConnectorGraphicsInfos><ConnectorGraphicsInfo '
                         'ToolId="BizAgi_Process_Modeler" BorderColor="-16777216" TextX="%s" TextY="%s">%s%s%s'
                         '</ConnectorGraphicsInfo></ConnectorGraphicsInfos><ExtendedAttributes><ExtendedAttribute '
                         'Name="RuntimeProperties" Value="{}" /></ExtendedAttributes></MessageFlow>'
                         % (f['id'], f['from'], f['to'], _n(t[0]), _n(t[1]), FMT % (8, 'false'), TAIL, coords))
    # anotasi (data object / data store belum punya bentuk .bpm yang terverifikasi)
    for n in m.nodes.values():
        if n['kind'] != 'artifact':
            continue
        if n['sub'] == 'annotation' and n.get('x') is not None:
            artifacts.append('<Artifact BizAgiArtifactTypeSpecified="false" Id="%s" ArtifactType="Annotation" TextAnnotation=%s>'
                             '<NodeGraphicsInfos><NodeGraphicsInfo ToolId="BizAgi_Process_Modeler" Height="%s" Width="%s" '
                             'BorderColor="-2763307" FillColor="-2763307" BorderVisible="false"><Coordinates XCoordinate="%s" '
                             'YCoordinate="%s" />%s%s</NodeGraphicsInfo></NodeGraphicsInfos><Documentation /></Artifact>'
                             % (n['id'], q(n['name']), _n(n['h']), _n(n['w']), _n(n['x']), _n(n['y']), FMT % (8, 'false'), TAIL))
        else:
            skipped.add(n['id'])
            notes.append('%s %r dilewati: belum ada bentuk .bpm yang terverifikasi (tambahkan manual di Bizagi atau pakai .bpmn)'
                         % (n['sub'], n.get('name', n['id'])))
    for a in m.assocs:
        if a['from'] in skipped or a['to'] in skipped or not a.get('points'):
            continue
        coords = ''.join('<Coordinates XCoordinate="%s" YCoordinate="%s" />' % (_n(px), _n(py)) for px, py in a['points'])
        assocs.append('<Association Id="%s" Source="%s" Target="%s"><ConnectorGraphicsInfos><ConnectorGraphicsInfo '
                      'ToolId="BizAgi_Process_Modeler" BorderColor="-16777216">%s%s%s</ConnectorGraphicsInfo>'
                      '</ConnectorGraphicsInfos><ExtendedAttributes /></Association>'
                      % (a['id'], a['from'], a['to'], FMT % (8, 'false'), TAIL, coords))

    pkg = ['<?xml version="1.0"?>\r\n<Package xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" OnlyOneProcess="false" Id="%s" Name="Diagram 1" '
           'xmlns="%s">' % (diag_id, NS),
           '<PackageHeader><XPDLVersion>2.2</XPDLVersion><Vendor>Bizagi Process Modeler.</Vendor><Created>%s</Created>'
           '<ModificationDate>%s</ModificationDate><Description>Diagram 1</Description><Documentation />'
           '<CreationVersion>4.3.0.008</CreationVersion><Version>4.3.0.008</Version></PackageHeader>' % (now, now),
           '<RedefinableHeader><Author>%s</Author><Version>1.0</Version><Countrykey>CO</Countrykey></RedefinableHeader>'
           % author, '<ExternalPackages />', '<Pools>%s</Pools>' % ''.join(pools_xml)]
    if mflow_xml:
        pkg.append('<MessageFlows>%s</MessageFlows>' % ''.join(mflow_xml))
    if assocs:
        pkg.append('<Associations>%s</Associations>' % ''.join(assocs))
    if artifacts:
        pkg.append('<Artifacts>%s</Artifacts>' % ''.join(artifacts))
    pkg.append('<WorkflowProcesses>%s</WorkflowProcesses><ExtendedAttributes /></Package>' % ''.join(procs_xml))
    diagram_xml = guidify(''.join(pkg))
    etree.fromstring(diagram_xml.split('\r\n', 1)[1].encode('utf-8'))   # pemeriksaan well-formed
    # ---- pengemasan
    eav = eav_xml(diagram_xml)
    bps = BPSIM_SHELL % (uuid.uuid4(), author)
    dbuf = io.BytesIO()
    with zipfile.ZipFile(dbuf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('Actions.xml', open(os.path.join(BOILER, 'Actions.xml'), 'rb').read())
        z.writestr('BPSimData.xml', bps)
        z.writestr('BPSimDataResult.xml', open(os.path.join(BOILER, 'BPSimDataResult.xml'), 'rb').read())
        z.writestr('Diagram.xml', diagram_xml.encode('utf-8'))
        z.writestr('ExtendedAttributeValues.xml', eav)
    info = ('<?xml version="1.0"?>\r\n<BizAgiModelInfo xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" CreationVersion="4.3.0.008" FilePersistenceVersion="5" '
            'ModifiedVersion="4.3.0.008" ModifiedDate="%s" IsInCollaboration="false" />' % now)
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(diag_id + '.diag', dbuf.getvalue())
        z.writestr('ModelInfo.xml', info)
        z.writestr('Participants.xml', open(os.path.join(BOILER, 'Participants.xml'), 'rb').read())
        z.writestr('Preferences.bpp', open(os.path.join(BOILER, 'Preferences.bpp'), 'rb').read())
        for fn in ('DocumentationSettings.xml', 'PrintingPreferences.xml', 'UserPreferences.xml'):
            data = open(os.path.join(BOILER, 'Users', 'Default', fn), 'rb').read().replace(b'{DIAG_ID}', diag_id.encode())
            z.writestr('Users/Default/' + fn, data)
    return sorted(set(notes))


# ===================================================================== PEMBACA
def _ln(e):
    return etree.QName(e).localname


def _pts(e):
    return [(float(c.get('XCoordinate')), float(c.get('YCoordinate'))) for c in e.iter('{%s}Coordinates' % NS)
            if c.getparent().tag.endswith('ConnectorGraphicsInfo')]


def _read_diagram_xml(path):
    with zipfile.ZipFile(path) as z:
        diag = next(n for n in z.namelist() if n.endswith('.diag'))
        with zipfile.ZipFile(io.BytesIO(z.read(diag))) as d:
            return etree.fromstring(d.read('Diagram.xml'))


def read_bpm(path):
    root = _read_diagram_xml(path)
    m = Model(root.get('Name') or 'Diagram')
    m.options['single_start_end'] = False
    procs = {p.get('Id'): p for p in root.iter('{%s}WorkflowProcess' % NS)}
    pool_by_proc = {}
    for pe in root.find('x:Pools', ns):
        g = pe.find('x:NodeGraphicsInfos/x:NodeGraphicsInfo', ns)
        c = g.find('x:Coordinates', ns)
        proc = procs.get(pe.get('Process'))
        has_acts = proc is not None and proc.find('x:Activities', ns) is not None and len(proc.find('x:Activities', ns))
        if pe.get('BoundaryVisible') == 'false' and not has_acts and not len(pe.find('x:Lanes', ns)):
            continue
        pool = {'id': pe.get('Id'), 'name': pe.get('Name'), 'blackbox': not has_acts and not len(pe.find('x:Lanes', ns)),
                'lanes': [], 'position': 'top', 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                'w': float(g.get('Width')), 'h': float(g.get('Height'))}
        for le in pe.find('x:Lanes', ns):
            lg = le.find('x:NodeGraphicsInfos/x:NodeGraphicsInfo', ns)
            ly = pool['y'] + float(lg.find('x:Coordinates', ns).get('YCoordinate'))
            pool['lanes'].append({'id': le.get('Id'), 'name': le.get('Name'), 'x': pool['x'] + 50, 'y': ly,
                                  'w': float(lg.get('Width')), 'h': float(lg.get('Height'))})
        m.pools.append(pool)
        pool_by_proc[pe.get('Process')] = pool

    def read_activities(model, container, pool, sets):
        for a in container.findall('x:Activities/x:Activity', ns):
            g = a.find('.//x:NodeGraphicsInfo', ns)
            c = g.find('x:Coordinates', ns)
            n = {'id': a.get('Id'), 'name': (a.get('Name') or ''), 'pool': pool['id'], 'sub': None, 'role': None,
                 'trigger': None, 'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                 'w': float(g.get('Width')), 'h': float(g.get('Height'))}
            if g.get('TextX') is not None and g.get('TextWidth'):
                n['lb'] = (float(g.get('TextX')), float(g.get('TextY')), float(g.get('TextWidth')), float(g.get('TextHeight')))
            ev, route, impl, blk = (a.find('x:Event', ns), a.find('x:Route', ns), a.find('x:Implementation/x:Task', ns),
                                    a.find('x:BlockActivity', ns))
            if route is not None:
                gt = route.get('GatewayType')
                n['kind'] = 'gateway'
                n['sub'] = 'eventBased' if route.get('ExclusiveType') == 'Event' else \
                    {'Parallel': 'parallel', 'Inclusive': 'inclusive'}.get(gt, 'exclusive')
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
                        nm = thr.get('Name') if thr is not None else ''
                        n['link'] = re.sub(r'_x([0-9A-Fa-f]{4})_', lambda mo: chr(int(mo.group(1), 16)), nm or '')
                    if n['trigger'] == 'none':
                        n['trigger'] = 'none'
            elif blk is not None:
                n['kind'] = 'subprocess'
                n['exp'] = (float(g.get('ExpandedWidth') or 270), float(g.get('ExpandedHeight') or 180))
                aset = sets.get(blk.get('ActivitySetId'))
                ch = Model(n['name'])
                ch.pools.append({'id': 'sub', 'name': '', 'blackbox': False, 'lanes': [], 'position': 'top'})
                if aset is not None:
                    read_activities(ch, aset, {'id': 'sub'}, {})
                    for t in aset.findall('x:Transitions/x:Transition', ns):
                        ch.flows.append(_flow(t))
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

    def _flow(t):
        return {'id': t.get('Id'), 'from': t.get('From'), 'to': t.get('To'), 'label': t.get('Name') or '',
                'points': _pts(t), 'lpos': _lpos(t)}

    def _lpos(t):
        cg = t.find('.//x:ConnectorGraphicsInfo', ns)
        if cg is not None and cg.get('TextX'):
            return (float(cg.get('TextX')), float(cg.get('TextY')), float(cg.get('TextWidth') or 90),
                    float(cg.get('TextHeight') or 30))
        return None
    for proc_id, pool in pool_by_proc.items():
        proc = procs[proc_id]
        sets = {s.get('Id'): s for s in proc.findall('x:ActivitySets/x:ActivitySet', ns)}
        read_activities(m, proc, pool, sets)
        for t in proc.findall('x:Transitions/x:Transition', ns):
            m.flows.append(_flow(t))
    # lane berdasarkan geometri
    for n in m.nodes.values():
        pool = m.pool(n['pool'])
        if pool and pool['lanes']:
            cy = n['y'] + n['h'] / 2
            for l in pool['lanes']:
                if l['y'] <= cy < l['y'] + l['h']:
                    n['lane'] = l['id']
    for mf in root.findall('x:MessageFlows/x:MessageFlow', ns):
        m.mflows.append({'id': mf.get('Id'), 'from': mf.get('Source'), 'to': mf.get('Target'), 'name': '',
                         'points': _pts(mf)})
    for art in root.findall('x:Artifacts/x:Artifact', ns):
        g = art.find('.//x:NodeGraphicsInfo', ns)
        c = g.find('x:Coordinates', ns)
        m.nodes[art.get('Id')] = {'id': art.get('Id'), 'kind': 'artifact', 'sub': 'annotation', 'role': None,
                                  'trigger': None, 'name': art.get('TextAnnotation') or '',
                                  'x': float(c.get('XCoordinate')), 'y': float(c.get('YCoordinate')),
                                  'w': float(g.get('Width')), 'h': float(g.get('Height')), 'pool': None}
    for a in root.findall('x:Associations/x:Association', ns):
        m.assocs.append({'id': a.get('Id'), 'from': a.get('Source'), 'to': a.get('Target'), 'points': _pts(a)})
    return m
