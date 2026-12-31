"""macOS integration suite using a disposable, synthetic source directory."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory(dir=os.environ.get("CODEX_TEST_CACHE")) as work:
    env = dict(os.environ, STUDIO_FIXTURES=work)
    for script in ("local_video_fixtures.py", "local_video_integration.py"):
        subprocess.run([sys.executable, "-B", str(Path(__file__).with_name(script))],
                       env=env, check=True)
