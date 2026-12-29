"""Produce an allowlisted static distribution with local dependency notices."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(".local/demo")
ASSET = re.compile(
    r"assets/(?:index-[\w-]+\.(?:js|css)|(?:inter|jetbrains-mono)-[\w-]+\.woff2)"
)
PACKAGES = (
    "react",
    "react-dom",
    "scheduler",
    "lucide-react",
    "@fontsource-variable/inter",
    "@fontsource-variable/jetbrains-mono",
)


def verify(root: Path) -> list[Path]:
    if root.is_symlink():
        raise ValueError("Expected real directory")
    files = []
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError("Unexpected symlink")
        if name == "assets" and path.is_dir():
            continue
        if not path.is_file() or (
            name not in ("index.html", "licenses.txt") and not ASSET.fullmatch(name)
        ):
            raise ValueError("Unexpected public file " + name)
        if path.suffix != ".woff2":
            data = path.read_text()
            if any(
                key in data
                for key in (
                    "RECEIPT_KEY",
                    "DATABASE_URL",
                    "INGEST_TOKEN",
                    "REVIEW_TOKEN",
                    "GEMINI_API_KEY",
                    "/Users/",
                    "postgresql://",
                    "postgresql+psycopg://",
                    "BEGIN PRIVATE KEY",
                )
            ):
                raise ValueError("Private marker in " + name)
        files.append(path)
    html = (root / "index.html").read_text()
    if "connect-src 'none'" not in html or not all(
        sum(p.suffix == ext and p.name in html for p in files) == 1
        for ext in (".js", ".css")
    ):
        raise ValueError("Incomplete or network-enabled replay")
    js = [p for p in files if p.suffix == ".js"]
    if len(js) != 1 or "synthetic-v1" not in js[0].read_text():
        raise ValueError("Expected a single synthetic replay script")
    return files


def main() -> None:
    verify(ROOT)
    notices = []
    for package in PACKAGES:
        folder = Path("frontend/node_modules") / package
        version = json.loads((folder / "package.json").read_text())["version"]
        notices.append(f"{package} {version}\n\n" + (folder / "LICENSE").read_text())
    (ROOT / "licenses.txt").write_text("\n\n".join(notices))
    digest = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in verify(ROOT)
    }
    Path(".local/replay-digests.json").write_text(json.dumps(digest, indent=2))
    print(len(digest), "static files checked, SHA-256 list saved outside public bundle")


if __name__ == "__main__":
    main()
