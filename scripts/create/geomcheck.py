"""Menjalankan convert/verify.py --geometry-only pada dua berkas diagram (proses terpisah: pustaka create/ dan convert/
sama-sama bernama paket `bpmnlib`, sehingga tidak boleh diimpor ke interpreter yang sama)."""
import os
import subprocess
import sys

VERIFY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'convert', 'verify.py')


def geometry_unchanged(a, b):
    """Mengembalikan (ok, output_text). ok=True bila setiap elemen, bounds shape, dan waypoint panah identik."""
    r = subprocess.run([sys.executable, VERIFY, a, b, '--geometry-only'], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()
