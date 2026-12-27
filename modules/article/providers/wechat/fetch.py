import subprocess
import sys
from pathlib import Path

def fetch(url, out):
    return subprocess.run([sys.executable, str(Path(__file__).with_name("reader.py")),
                           url, "--output-dir", str(out), "--quiet"]).returncode
