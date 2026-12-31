"""Stage only the inspected browser bundle and approved server modules."""

import base64
import hashlib
import json
import sys
from pathlib import Path

from tools.replay_release import ASSET, PACKAGES

WEB = Path(".local/platform/web")
MANIFEST = Path(".local/platform/digests.json")
EXTRA = {
    name: Path("hosted") / name
    for name in (
        "api/vault.mjs",
        "api/ingest.mjs",
        "api/account.mjs",
        "lib/db.mjs",
        "lib/http.mjs",
        "engine/analyze.js",
        "engine/engine/contracts.js",
        "engine/engine/format.js",
    )
} | {
    "package.json": Path("hosted/package.json"),
    "package-lock.json": Path("hosted/package-lock.json"),
    "vercel.json": Path("frontend/platform/vercel.json"),
}


def build() -> dict[str, bytes]:
    if WEB.is_symlink() or not WEB.is_dir():
        raise ValueError("Missing web build")
    html = (WEB / "index.html").read_text()
    policy = "connect-src 'self' https://api.github.com;"
    if policy not in html or policy not in EXTRA["vercel.json"].read_text():
        raise ValueError("Unexpected connection policy")
    notices = []
    for package in PACKAGES:
        folder = Path("frontend/node_modules") / package
        version = json.loads((folder / "package.json").read_text())["version"]
        notices.append(f"{package} {version}\n\n" + (folder / "LICENSE").read_text())
    if (WEB / "licenses.txt").is_symlink():
        raise ValueError("Unexpected symlink")
    (WEB / "licenses.txt").write_text("\n\n".join(notices))
    files = {}
    for path in sorted(WEB.rglob("*")):
        name = path.relative_to(WEB).as_posix()
        if path.is_symlink():
            raise ValueError("Unexpected symlink")
        if name == "assets" and path.is_dir():
            continue
        if name not in {"index.html", "licenses.txt"} and not ASSET.fullmatch(name):
            raise ValueError("Unexpected file " + name)
        files["public/" + name] = path.read_bytes()
    for suffix in (".js", ".css"):
        if (
            sum(n.endswith(suffix) and n.removeprefix("public/") in html for n in files)
            != 1
        ):
            raise ValueError("Missing bundle")
    for name, path in EXTRA.items():
        if path.is_symlink():
            raise ValueError("Unexpected source symlink")
        files[name] = path.read_bytes()
    for name, data in files.items():
        if any(
            x in data
            for x in (
                b"/Users/",
                b"SDK_REF",
                b"postgresql://",
                b"BEGIN PRIVATE KEY",
                b"INGEST_TOKEN",
                b"GEMINI_API_KEY",
                b"REVIEW_TOKEN",
            )
        ):
            raise ValueError("Private marker or placeholder in " + name)
    return files


if __name__ == "__main__":
    files = build()
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    if "--package" in sys.argv:
        if json.loads(MANIFEST.read_text()) != hashes:
            raise ValueError("Staged files changed")
        print(
            json.dumps(
                [
                    {
                        "file": name,
                        "encoding": "base64",
                        "data": base64.b64encode(data).decode(),
                    }
                    for name, data in files.items()
                ]
            )
        )
    else:
        MANIFEST.write_text(json.dumps(hashes, indent=2))
        print(len(files), "platform files staged, including vault and project settings")
