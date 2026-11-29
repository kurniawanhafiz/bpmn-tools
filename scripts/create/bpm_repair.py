#!/usr/bin/env python3
"""Memperbaiki .bpm buatan skill versi lama agar dapat dibuka di Bizagi Modeler.

  python bpm_repair.py in.bpm [out.bpm]        (keluaran bawaan: <in>_fixed.bpm; berkas masukan tidak pernah ditimpa)

Yang diperbaiki (semuanya sudah dicocokkan dengan .bpm hasil ekspor Bizagi Modeler sendiri):
  * id yang bukan GUID (slug spec seperti "t_login")              -> GUID baru, semua referensi diperbarui
  * ExtendedAttributeValues.xml dengan nama root/anak yang salah   -> DiagramAttributeValues / ElementAttributeValues
                                                                     ("There is an error in XML document (2, 2)")
  * BPSimData.xml yang bukan kerangka Scenario bpsim              -> kerangka milik Bizagi
Geometri, nama, dan tipe elemen tidak diubah.
"""
import io
import os
import re
import sys
import uuid
import zipfile

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bpmnlib.bpm_io import BPSIM_SHELL, eav_xml, guidify  # noqa: E402


def repair(src, dst):
    with zipfile.ZipFile(src) as zin:
        diag_name = next(n for n in zin.namelist() if n.endswith('.diag'))
        with zipfile.ZipFile(io.BytesIO(zin.read(diag_name))) as dz:
            raw = dz.read('Diagram.xml')
            bom = raw.startswith(b'\xef\xbb\xbf')
            text = raw.decode('utf-8-sig')
            if '\r\n' not in text.split('>', 1)[1][:4]:
                text = re.sub(r'^(<\?xml[^>]*\?>)\s*', r'\1\r\n', text, count=1)
            fixed = guidify(text)
            changed = []
            if fixed != text:
                changed.append('id non-GUID diganti')
            old_eav = etree.fromstring(dz.read('ExtendedAttributeValues.xml'))
            keep = {}
            if etree.QName(old_eav).localname == 'DiagramAttributeValues' and fixed == text:
                for e in old_eav:
                    keep[e.get('ElementId')] = '  ' + etree.tostring(e, encoding='unicode').strip() + '\r\n'
            new_eav = eav_xml(fixed, keep)
            if etree.QName(old_eav).localname != 'DiagramAttributeValues':
                changed.append('ExtendedAttributeValues ditulis ulang')
            bps_old = dz.read('BPSimData.xml').decode('utf-8-sig')
            bps = bps_old if 'www.bpsim.org' in bps_old else BPSIM_SHELL % (uuid.uuid4(), 'bpmn-tools')
            if bps is not bps_old:
                changed.append('BPSimData diganti')
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zo:
                for i in dz.infolist():
                    d = dz.read(i.filename)
                    if i.filename == 'Diagram.xml':
                        d = (b'\xef\xbb\xbf' if bom else b'') + fixed.encode('utf-8')
                    elif i.filename == 'ExtendedAttributeValues.xml':
                        d = new_eav.encode('utf-8')
                    elif i.filename == 'BPSimData.xml':
                        d = bps.encode('utf-8')
                    zo.writestr(i.filename, d)
        with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zo:
            for i in zin.infolist():
                zo.writestr(i.filename, buf.getvalue() if i.filename == diag_name else zin.read(i.filename))
    return changed


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(src)[0] + '_fixed.bpm'
    if os.path.abspath(src) == os.path.abspath(dst):
        raise SystemExit('menolak menimpa berkas masukan')
    changed = repair(src, dst)
    print('ditulis: %s' % dst)
    print('diubah: ' + (', '.join(changed) if changed else 'tidak ada yang perlu diubah (berkas sudah berformat Bizagi)'))


if __name__ == '__main__':
    main()
