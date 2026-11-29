#!/usr/bin/env python3
"""Rangkaian uji regresi untuk bpmn-tools.   python scripts/selftest.py

create : bangun kedua spec contoh -> .bpm/.bpmn, setiap spec lolos validasi, nama berkas mengikuti pola BPM (Bizagi) / BPMN (all) / Pratinjau
convert: hanya .bpm -> .bpmn (VERIFY: OK); .bpmn -> .bpm ditolak (exit 2); sub-process tanpa keputusan berhenti dengan ASK_USER;
         batch (folder / zip / pilihan per berkas)
edit   : bpm_edit.py rename menjaga geometri (GEOMETRY: untouched); check.py --against mendeteksi shape yang bergeser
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


def main():
    with tempfile.TemporaryDirectory() as t:
        P = lambda n: os.path.join(t, n)  # noqa: E731
        # ---- create
        BPM = lambda j: 'BPM (Bizagi) - %s.bpm' % j  # noqa: E731
        BPMN = lambda j: 'BPMN (all) - %s.bpmn' % j  # noqa: E731
        built = {}
        for spec in ('klinik-pratama', 'pengajuan-layanan-it'):
            rc, out = run(BUILD, os.path.join(EXAMPLES, spec + '.spec.json'), '--out', t, '--formats', 'bpm,bpmn',
                          '--no-preview', '--name', spec)
            built[spec] = P(BPM(spec))
            check('create: bangun %s' % spec, rc == 0 and os.path.exists(built[spec]) and os.path.exists(P(BPMN(spec))), out)
        rc, out = run(BUILD, os.path.join(EXAMPLES, 'pengajuan-layanan-it.spec.json'), '--out', P('nm'), '--formats', 'bpm,bpmn',
                      '--name', 'Uji: Layanan/IT')
        check('create: nama berkas BPM (Bizagi) - / BPMN (all) - / Pratinjau - dengan karakter terlarang diganti',
              rc == 0 and sorted(os.listdir(P('nm'))) == ['BPM (Bizagi) - Uji- Layanan-IT.bpm', 'BPMN (all) - Uji- Layanan-IT.bpmn',
                                                          'Pratinjau - Uji- Layanan-IT.png'], str(os.listdir(P('nm'))) + out)
        # ---- convert: .bpm -> .bpmn pada sampel tersimpan dan pada berkas yang baru dibuat
        cases = [(os.path.join(SAMPLES, 'klinik.bpm'), ['collapsed']), (os.path.join(SAMPLES, 'itreq.bpm'), ['collapsed', 'expanded'])]
        cases += [(built[k], ['collapsed']) for k in built if os.path.exists(built[k])]
        for src, modes in cases:
            for mode in modes:
                tag = re.sub(r'\W+', '_', os.path.basename(src)[:-4]) + '_' + mode
                rc, o = run(CONV, src, P(tag + '.bpmn'), '--subprocess', mode)
                check('convert: %s .bpm->.bpmn(%s) VERIFY: OK' % (os.path.basename(src), mode),
                      rc == 0 and 'VERIFY: OK' in o and os.path.exists(P(tag + '.bpmn')), o)
        rc, o = run(CONV, os.path.join(SAMPLES, 'klinik.bpmn'), P('balik.bpm'))
        check('convert: .bpmn -> .bpm ditolak, exit 2, tidak ada berkas', rc == 2 and not os.path.exists(P('balik.bpm')), o)
        rc, out = run(CONV, os.path.join(SAMPLES, 'itreq.bpm'), P('x.bpmn'))
        check('convert: sub-process tanpa keputusan -> ASK_USER, exit 3', rc == 3 and 'ASK_USER' in out)
        rc, out = run(CONV, '--inspect', os.path.join(SAMPLES, 'itreq.bpm'))
        check('convert: --inspect mencetak DECISION untuk sub-process', rc == 0 and 'DECISION' in out, out)
        # ---- batch (hanya .bpm yang diproses; .bpmn pada folder diabaikan)
        rc, out = run(CONV, '--outdir', P('b1'), SAMPLES, '--subprocess-for', 'itreq.bpm=expanded', '--zip', P('b1.zip'))
        check('batch: folder, pilihan sub-process per berkas, bundel zip',
              rc == 0 and sorted(os.listdir(P('b1'))) == ['BPMN (all) - itreq.bpmn', 'BPMN (all) - klinik.bpmn'] and zipfile.is_zipfile(P('b1.zip')), out)
        rc, out = run(CONV, '--outdir', P('b2'), os.path.join(SAMPLES, 'klinik.bpm'), os.path.join(SAMPLES, 'itreq.bpm'))
        check('batch: berkas sub-process tanpa keputusan dilewati (ASK), lainnya dikonversi, exit 3',
              rc == 3 and 'ASK' in out and os.path.exists(P('b2/BPMN (all) - klinik.bpmn')) and not os.path.exists(P('b2/BPMN (all) - itreq.bpmn')), out)
        with zipfile.ZipFile(P('src.zip'), 'w') as z:
            for n in ('klinik.bpm', 'itreq.bpm'):
                z.write(os.path.join(SAMPLES, n), n)
        rc, out = run(CONV, '--outdir', P('b3'), P('src.zip'), '--subprocess', 'collapsed')
        check('batch: zip sebagai sumber', rc == 0 and len(os.listdir(P('b3'))) == 2, out)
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
        # ---- format Bizagi (dicocokkan dengan .bpm hasil ekspor Bizagi Modeler) dan routing
        guid = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        idattr = re.compile(r'\b(Id|From|To|Source|Target|Process|ParentPool|ActivitySetId|ElementId)="([^"]*)"')
        for spec in ('klinik-pratama', 'pengajuan-layanan-it'):
            with zipfile.ZipFile(P(BPM(spec))) as z:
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
            rc, out = run(os.path.join(S, 'create', 'bpm_repair.py'), P(BPM(spec)), P(spec + '_rep.bpm'))
            check('repair: %s.bpm sudah berformat Bizagi -> tidak ada yang perlu diubah' % spec, rc == 0 and 'tidak ada yang perlu diubah' in out, out)
            rc, out = run(CHECK, P(BPM(spec)))
            check('routing: %s.bpm tidak ada panah yang saling bertumpuk' % spec, 'saling bertumpuk' not in out, out)
    print('ALL PASSED' if not fails else '%d FAILED' % fails)
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
