"""Build both frontend plugins without touching runtime configuration."""
from pathlib import Path
import subprocess
import sys
root = Path(__file__).resolve().parents[1]
for script in ['build-branding.py', 'build-workbench.py']:
    subprocess.run([sys.executable, str(root / 'scripts' / script)], check=True)
