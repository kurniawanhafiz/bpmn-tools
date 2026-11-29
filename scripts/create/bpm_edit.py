#!/usr/bin/env python3
"""Edit kecil yang menjaga layout pada .bpm Bizagi yang sudah ada (tidak pernah menyentuh koordinat).

  python bpm_edit.py list in.bpm
  python bpm_edit.py in.bpm out.bpm  set-type        "<name|id-prefix>" user|manual|service|send|receive|script|businessRule|task
  python bpm_edit.py in.bpm out.bpm  interrupting    "<boundary host or event name|id-prefix>" true|false
  python bpm_edit.py in.bpm out.bpm  rename          "<name|id-prefix>" "New name"
  python bpm_edit.py in.bpm out.bpm  gateway-type    "<name|id-prefix>" exclusive|parallel|inclusive
  python bpm_edit.py in.bpm out.bpm  label-flow      "<from>" "<to>" "label"
  (beberapa edit: jalankan perintah berulang kali, dengan keluaran sebelumnya sebagai masukan)
Setelah setiap edit, hasilnya dibandingkan dengan masukan (convert/verify.py --geometry-only); shape atau panah yang bergeser akan dilaporkan.

Pencocokan: nama aktivitas yang persis sama (tidak peka huruf besar/kecil), atau awalan id. Untuk `interrupting` dapat juga
memakai nama atau id task tempat event timer/error itu dipasang. Kecocokan yang ambigu ditampilkan dan tidak ada yang diubah.
"""
import io
import os
import sys
import zipfile

from lxml import etree

NS = 'http://www.wfmc.org/2009/XPDL2.2'
ns = {'x': NS}
q = lambda t: '{%s}%s' % (NS, t)  # noqa: E731

TASK_TAG = {'user': ('TaskUser', {'Implementation': 'Unspecified'}), 'manual': ('TaskManual', {}),
            'service': ('TaskService', {}), 'send': ('TaskSend', {}), 'receive': ('TaskReceive', {'Instantiate': 'false'}),
            'script': ('TaskScript', {}), 'businessRule': ('TaskBusinessRule', {'BusinessRuleTaskImplementation': 'Unspecified'}),
            'task': (None, {})}


def load(path):
    zin = zipfile.ZipFile(path)
    diag = next(n for n in zin.namelist() if n.endswith('.diag'))
    zd = zipfile.ZipFile(io.BytesIO(zin.read(diag)))
    root = etree.fromstring(zd.read('Diagram.xml'))
    return zin, diag, zd, root


def save(zin, diag, zd, root, out):
    data = etree.tostring(root, xml_declaration=False, encoding='utf-8').replace(b'\n', b'\r\n')
    xml = b'<?xml version="1.0"?>\r\n' + data
    dbuf = io.BytesIO()
    with zipfile.ZipFile(dbuf, 'w', zipfile.ZIP_DEFLATED) as z:
        for info in zd.infolist():
            z.writestr(info.filename, xml if info.filename == 'Diagram.xml' else zd.read(info.filename))
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for info in zin.infolist():
            z.writestr(info.filename, dbuf.getvalue() if info.filename == diag else zin.read(info.filename))


def activities(root):
    return list(root.iter(q('Activity')))


def describe(a):
    kind = '?'
    if a.find('x:Route', ns) is not None:
        r = a.find('x:Route', ns)
        kind = 'gateway:' + (r.get('GatewayType') or ('event' if r.get('ExclusiveType') == 'Event' else 'exclusive'))
    elif a.find('x:Event', ns) is not None:
        e = a.find('x:Event', ns)[0]
        kind = etree.QName(e).localname + (':' + e.get('Trigger') if e.get('Trigger') else '')
        if e.get('IsAttached') == 'true':
            kind += '(boundary%s)' % ('' if e.get('Interrupting') != 'false' else ',non-interrupting')
    elif a.find('x:BlockActivity', ns) is not None:
        kind = 'subprocess'
    else:
        t = a.find('x:Implementation/x:Task', ns)
        kind = etree.QName(t[0]).localname if t is not None and len(t) else 'Task(untyped)'
    return kind


def find(root, key, boundary_host=False):
    key_l = key.strip().lower()
    acts = activities(root)
    hits = [a for a in acts if (a.get('Name') or '').replace('\n', ' ').strip().lower() == key_l
            or a.get('Id').lower().startswith(key_l)]
    if boundary_host:
        hosts = {h.get('Id') for h in hits}
        ev = [a for a in acts if a.find('.//x:IntermediateEvent[@IsAttached="true"]', ns) is not None and
              a.find('.//x:IntermediateEvent', ns).get('Target') in hosts]
        hits = ev or hits
    if len(hits) != 1:
        print('Kecocokan untuk %r: %d hasil%s' % (key, len(hits), ':' if hits else ''))
        for a in hits:
            print('   %s  %-28s %s' % (a.get('Id')[:8], describe(a), (a.get('Name') or '').replace('\n', ' ')))
        sys.exit(2)
    return hits[0]


def main(argv):
    if len(argv) >= 2 and argv[0] == 'list':
        zin, diag, zd, root = load(argv[1])
        for a in activities(root):
            print('%s  %-34s %s' % (a.get('Id')[:8], describe(a), (a.get('Name') or '').replace('\n', ' ')))
        return 0
    if len(argv) < 4:
        print(__doc__)
        return 2
    src, dst, cmd, *args = argv
    zin, diag, zd, root = load(src)
    if cmd == 'set-type':
        a = find(root, args[0])
        impl = a.find('x:Implementation', ns)
        if impl is None or impl.find('x:Task', ns) is None:
            print('Bukan task:', args[0])
            return 2
        task = impl.find('x:Task', ns)
        for c in list(task):
            task.remove(c)
        tag, attrs = TASK_TAG[args[1]]
        if tag:
            el = etree.SubElement(task, q(tag))
            for k, v in attrs.items():
                el.set(k, v)
            if tag == 'TaskScript':
                etree.SubElement(el, q('Script'))
    elif cmd == 'interrupting':
        a = find(root, args[0], boundary_host=True)
        ev = a.find('.//x:IntermediateEvent', ns)
        if ev is None or ev.get('IsAttached') != 'true':
            print('Bukan boundary event:', args[0])
            return 2
        if args[1].lower() == 'false':
            ev.set('Interrupting', 'false')
            # pertahankan urutan atribut Bizagi: Trigger, Target, Interrupting, IsAttached
            items = [(k, ev.attrib[k]) for k in ('Trigger', 'Target', 'Interrupting', 'IsAttached')]
            for k, _ in items:
                del ev.attrib[k]
            for k, v in items:
                ev.set(k, v)
        elif 'Interrupting' in ev.attrib:
            del ev.attrib['Interrupting']
    elif cmd == 'rename':
        find(root, args[0]).set('Name', args[1])
    elif cmd == 'gateway-type':
        a = find(root, args[0])
        r = a.find('x:Route', ns)
        if r is None:
            print('Bukan gateway:', args[0])
            return 2
        for k in ('GatewayType', 'ExclusiveType'):
            if k in r.attrib:
                del r.attrib[k]
        if args[1] == 'exclusive':
            r.set('MarkerVisible', 'true')
        else:
            r.attrib.pop('MarkerVisible', None)
            r.set('GatewayType', args[1].capitalize())
    elif cmd == 'label-flow':
        u, v = find(root, args[0]), find(root, args[1])
        ts = [t for t in root.iter(q('Transition')) if t.get('From') == u.get('Id') and t.get('To') == v.get('Id')]
        if len(ts) != 1:
            print('Diharapkan tepat 1 flow, ditemukan', len(ts))
            return 2
        ts[0].set('Name', args[2])
        c = ts[0].find('x:Condition', ns)
        for k in list(c.attrib):
            del c.attrib[k]
        for ch in list(c):
            c.remove(ch)
        c.set('Type', 'CONDITION')
        etree.SubElement(c, q('Expression'))
    else:
        print(__doc__)
        return 2
    save(zin, diag, zd, root, dst)
    print('ditulis:', dst)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from geomcheck import geometry_unchanged
    ok, text = geometry_unchanged(src, dst)
    if not ok:
        print('GEOMETRY CHANGED oleh edit ini (seharusnya tidak):')
        print(text)
        return 1
    print('GEOMETRY: untouched - elemen, bounds, dan waypoint panah sama dengan masukan')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
