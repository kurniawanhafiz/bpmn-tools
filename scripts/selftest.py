#!/usr/bin/env python3
"""Rangkaian uji regresi untuk bpmn-tools.   python scripts/selftest.py

create : bangun kedua spec contoh -> .bpm/.bpmn, setiap spec lolos validasi
convert: .bpm -> .bpmn -> .bpm menghasilkan Diagram.xml yang identik (XML kanonik); .bpmn -> .bpm -> .bpmn menjaga geometri;
         sub-process tanpa keputusan berhenti dengan ASK_USER; batch (folder / zip / pilihan per berkas); --no-embed
edit   : bpm_edit.py rename menjaga geometri (GEOMETRY: untouched); check.py --against mendeteksi shape yang bergeser
sidecar: --keep-source / --use-source memulihkan durasi timer, kondisi flow, dan data store
"""
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile

from lxml import etree

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
S = os.path.join(ROOT, 'scripts')
SAMPLES = os.path.join(ROOT, 'tests', 'samples')
EXAMPLES = os.path.join(ROOT, 'examples')
CONV, VERIFY = os.path.join(S, 'convert', 'convert.py'), os.path.join(S, 'convert', 'verify.py')
BUILD, CHECK, EDIT = (os.path.join(S, 'create', f) for f in ('build.py', 'check.py', 'bpm_edit.py'))

fails = 0


def run(*a):
    r = subprocess.run([sys.executable, *a], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, cond, detail=''):
    global fails
    fails += not cond
    print('%-4s %s%s' % ('PASS' if cond else 'FAIL', name, ('  -> ' + detail[:300]) if (detail and not cond) else ''))


def c14n(path):
    with zipfile.ZipFile(path) as z:
        diag = next(n for n in z.namelist() if n.endswith('.diag'))
        with zipfile.ZipFile(io.BytesIO(z.read(diag))) as d:
            return etree.tostring(etree.fromstring(d.read('Diagram.xml')), method='c14n')


def read(p):
    with open(p, encoding='utf-8') as fh:
        return fh.read()


def main():
    with tempfile.TemporaryDirectory() as t:
        P = lambda n: os.path.join(t, n)  # noqa: E731
        # ---- create
        built = {}
        for spec in ('klinik-pratama', 'pengajuan-layanan-it'):
            rc, out = run(BUILD, os.path.join(EXAMPLES, spec + '.spec.json'), '--out', t, '--formats', 'bpm,bpmn',
                          '--no-preview', '--name', spec)
            built[spec] = P(spec + '.bpm')
            check('create: bangun %s' % spec, rc == 0 and os.path.exists(built[spec]) and os.path.exists(P(spec + '.bpmn')), out)
        # ---- convert: round trip bpm pada sampel tersimpan dan pada berkas yang baru dibuat
        cases = [(os.path.join(SAMPLES, 'klinik.bpm'), ['collapsed']), (os.path.join(SAMPLES, 'itreq.bpm'), ['collapsed', 'expanded'])]
        cases += [(built[k], ['collapsed']) for k in built if os.path.exists(built[k])]
        for src, modes in cases:
            for mode in modes:
                tag = os.path.basename(src)[:-4] + '_' + mode
                rc1, o1 = run(CONV, src, P(tag + '.bpmn'), '--subprocess', mode)
                rc2, o2 = run(CONV, P(tag + '.bpmn'), P(tag + '_back.bpm'))
                same = os.path.exists(P(tag + '_back.bpm')) and c14n(src) == c14n(P(tag + '_back.bpm'))
                check('convert: %s .bpm->.bpmn(%s)->.bpm Diagram.xml identik' % (os.path.basename(src), mode),
                      rc1 == 0 and rc2 == 0 and same, o1 + o2)
        for name in ('klinik', 'itreq'):
            src = os.path.join(SAMPLES, name + '.bpmn')
            rc1, o1 = run(CONV, src, P(name + '_p.bpm'))
            rc2, o2 = run(CONV, P(name + '_p.bpm'), P(name + '_p.bpmn'), '--subprocess', 'collapsed')
            rc3, o3 = run(VERIFY, src, P(name + '_p.bpmn'))
            check('convert: %s.bpmn -> .bpm -> .bpmn geometri identik' % name, rc1 == rc2 == rc3 == 0, o1 + o2 + o3)
        rc, out = run(CONV, os.path.join(SAMPLES, 'itreq.bpm'), P('x.bpmn'))
        check('convert: sub-process tanpa keputusan -> ASK_USER, exit 3', rc == 3 and 'ASK_USER' in out)
        rc, out = run(CONV, os.path.join(SAMPLES, 'klinik.bpm'), P('ne.bpmn'), '--no-embed')
        check('convert: --no-embed lolos verifikasi', rc == 0, out)
        # ---- batch
        rc, out = run(CONV, '--outdir', P('b1'), SAMPLES, '--subprocess-for', 'itreq.bpm=expanded', '--zip', P('b1.zip'))
        check('batch: folder, pilihan sub-process per berkas, bundel zip',
              rc == 0 and len(os.listdir(P('b1'))) == 4 and zipfile.is_zipfile(P('b1.zip')), out)
        rc, out = run(CONV, '--outdir', P('b2'), os.path.join(SAMPLES, 'klinik.bpm'), os.path.join(SAMPLES, 'itreq.bpm'))
        check('batch: berkas sub-process tanpa keputusan dilewati (ASK), lainnya dikonversi, exit 3',
              rc == 3 and 'ASK' in out and os.path.exists(P('b2/klinik.bpmn')) and not os.path.exists(P('b2/itreq.bpmn')), out)
        rc, out = run(CONV, '--outdir', P('b3'), P('b1.zip'), '--subprocess', 'collapsed')
        check('batch: zip sebagai sumber', rc == 0 and len(os.listdir(P('b3'))) == 4, out)
        # ---- edit
        klinik = os.path.join(SAMPLES, 'klinik.bpm')
        rc, lst = run(EDIT, 'list', klinik)
        first = lst.splitlines()[2][45:].strip()
        rc, out = run(EDIT, klinik, P('ed.bpm'), 'rename', first, 'Nama uji')
        check('edit: bpm_edit rename menjaga geometri', rc == 0 and 'GEOMETRY: untouched' in out, out)
        z = zipfile.ZipFile(P('ed.bpm'))
        diag = next(n for n in z.namelist() if n.endswith('.diag'))
        d = zipfile.ZipFile(io.BytesIO(z.read(diag)))
        xml = d.read('Diagram.xml').decode()
        mo = re.search(r'<Activity Id="[^"]+"[^>]*>.*?<Coordinates XCoordinate="([\d.]+)"', xml, re.S)
        xml = xml.replace(mo.group(0), mo.group(0).replace('XCoordinate="%s"' % mo.group(1), 'XCoordinate="%s"' % (float(mo.group(1)) + 25)), 1)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as o:
            for i in d.infolist():
                o.writestr(i.filename, xml.encode() if i.filename == 'Diagram.xml' else d.read(i.filename))
        with zipfile.ZipFile(P('moved.bpm'), 'w') as o:
            for i in z.infolist():
                o.writestr(i.filename, buf.getvalue() if i.filename == diag else z.read(i.filename))
        rc, out = run(CHECK, P('moved.bpm'), '--against', klinik)
        check('edit: check.py --against mendeteksi shape yang bergeser', 'CHANGED' in out and 'bounds' in out, out)
        # ---- sidecar
        s = read(os.path.join(SAMPLES, 'itreq.bpmn'))
        s = re.sub(r'(<bpmn:intermediateCatchEvent id="[^"]+"[^>]*>\s*)<bpmn:timerEventDefinition\s*/>',
                   r'\1<bpmn:timerEventDefinition><bpmn:timeDuration xsi:type="bpmn:tFormalExpression">PT2H</bpmn:timeDuration></bpmn:timerEventDefinition>', s, 1)
        f = re.search(r'<bpmn:sequenceFlow id="[^"]+" name="[^"]+"[^>]*?/>', s)
        s = s.replace(f.group(0), f.group(0)[:-2] + '><bpmn:conditionExpression xsi:type="bpmn:tFormalExpression">${urgent}</bpmn:conditionExpression></bpmn:sequenceFlow>', 1)
        s = s.replace('</bpmn:process>', '<bpmn:dataStoreReference id="DS_1" name="Database Tiket" /></bpmn:process>', 1)
        s = s.replace('</bpmndi:BPMNPlane>', '<bpmndi:BPMNShape id="DS_1_di" bpmnElement="DS_1"><dc:Bounds x="900" y="20" width="50" height="50" /></bpmndi:BPMNShape></bpmndi:BPMNPlane>', 1)
        if 'xmlns:xsi' not in s:
            s = s.replace('<bpmn:definitions ', '<bpmn:definitions xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" ', 1)
        with open(P('extra.bpmn'), 'w', encoding='utf-8') as fh:
            fh.write(s)
        rc1, o1 = run(CONV, P('extra.bpmn'), P('ks.bpm'), '--keep-source')
        rc2, o2 = run(CONV, P('ks.bpm'), P('plain.bpmn'), '--subprocess', 'collapsed')
        rc3, o3 = run(CONV, P('ks.bpm'), P('used.bpmn'), '--subprocess', 'collapsed', '--use-source')
        plain, used = read(P('plain.bpmn')), read(P('used.bpmn'))
        check('sidecar: nonaktif secara bawaan (tanpa durasi/kondisi/data store bila tanpa --use-source)',
              rc2 == 0 and 'PT2H' not in plain and 'conditionExpression' not in plain and 'dataStoreReference' not in plain, o2)
        check('sidecar: --keep-source + --use-source memulihkan durasi, kondisi, data store',
              rc1 == 0 and rc3 == 0 and 'PT2H' in used and 'conditionExpression' in used and 'dataStoreReference' in used, o1 + o3)
        # ---- format Bizagi (dicocokkan dengan .bpm hasil ekspor Bizagi Modeler) dan routing
        guid = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        idattr = re.compile(r'\b(Id|From|To|Source|Target|Process|ParentPool|ActivitySetId|ElementId)="([^"]*)"')
        for spec in ('klinik-pratama', 'pengajuan-layanan-it'):
            with zipfile.ZipFile(P(spec + '.bpm')) as z:
                dg = next(n for n in z.namelist() if n.endswith('.diag'))
                with zipfile.ZipFile(io.BytesIO(z.read(dg))) as d:
                    dx = d.read('Diagram.xml').decode('utf-8-sig')
                    eav = etree.fromstring(d.read('ExtendedAttributeValues.xml'))
                    bps = etree.fromstring(d.read('BPSimData.xml'))
            bad = [v for _, v in idattr.findall(dx) if not guid.match(v)]
            check('format: %s.bpm hanya berisi id GUID (Bizagi menolak id slug)' % spec, not bad, str(bad[:5]))
            check('format: %s.bpm ExtendedAttributeValues = DiagramAttributeValues/ElementAttributeValues' % spec,
                  etree.QName(eav).localname == 'DiagramAttributeValues' and len(eav) > 0 and
                  all(etree.QName(c).localname == 'ElementAttributeValues' and c.get('ElementId') for c in eav))
            check('format: %s.bpm BPSimData adalah kerangka Scenario bpsim' % spec,
                  bps.tag == '{http://www.bpsim.org/schemas/1.0}BPSimData' and len(bps) == 1)
            ids_in = set(re.findall(r'\bId="([^"]+)"', dx))
            check('format: %s.bpm setiap ElementAttributeValues menunjuk ke elemen yang ada' % spec,
                  all(c.get('ElementId') in ids_in for c in eav))
            rc, out = run(os.path.join(S, 'create', 'bpm_repair.py'), P(spec + '.bpm'), P(spec + '_rep.bpm'))
            check('repair: %s.bpm sudah berformat Bizagi -> tidak ada yang perlu diubah' % spec, rc == 0 and 'tidak ada yang perlu diubah' in out, out)
            rc, out = run(CHECK, P(spec + '.bpm'))
            check('routing: %s.bpm tidak ada panah yang saling bertumpuk' % spec, 'saling bertumpuk' not in out, out)
    print('ALL PASSED' if not fails else '%d FAILED' % fails)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
