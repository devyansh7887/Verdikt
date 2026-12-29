"""Expose only the generated static bundle on loopback."""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

pid = Path(".local/demo.pid")
if pid.is_file():
    try:
        os.kill(int(pid.read_text()), 0)
    except ProcessLookupError:
        pass
    else:
        with urlopen("http://127.0.0.1:5175/", timeout=2) as response:
            if b"Verdikt" in response.read():
                sys.exit(0)
with Path(".local/demo.log").open("w") as log:
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            "5175",
            "--bind",
            "127.0.0.1",
            "--directory",
            ".local/demo",
        ],
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    time.sleep(0.4)
    if proc.poll() is not None:
        raise SystemExit("Demo port unavailable")
    pid.write_text(str(proc.pid))
print("http://127.0.0.1:5175/")
