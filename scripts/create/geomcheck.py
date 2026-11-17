"""Run convert/verify.py --geometry-only on two diagram files (separate process: the create/ and convert/ libraries
share the package name `bpmnlib`, so they must never be imported into the same interpreter)."""
import os
import subprocess
import sys

VERIFY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'convert', 'verify.py')


def geometry_unchanged(a, b):
    """Returns (ok, output_text). ok=True when every element, shape bound and arrow waypoint is identical."""
    r = subprocess.run([sys.executable, VERIFY, a, b, '--geometry-only'], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()
