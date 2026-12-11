"""Fingerprint the browser-facing Pages files, ignoring JSON refresh timestamps."""
import hashlib
import json
import subprocess
from pathlib import Path

PUBLIC_DATA = {
    "archive_events.json", "media_events.json", "events.json", "discovered_events.json", "theater_events.json",
    "manual_events.json", "performers.json", "stream_events.json", "external_stream_events.json",
    "x_accounts.json", "x_posts.json", "radio_events.json", "flyer_events.json", "radio-programs.json",
}
PUBLIC_EXTENSIONS = {".css", ".html", ".ico", ".js", ".png", ".svg", ".webp", ".woff2"}


def fingerprint(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        content = path.read_bytes()
        if path.name in PUBLIC_DATA:
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                parsed.pop("syncedAt", None)
            content = json.dumps(parsed, sort_keys=True, ensure_ascii=False,
                                 separators=(",", ":")).encode("utf-8")
        digest.update(str(path).encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(content).digest())
    return digest.hexdigest()


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], text=True).split("\0")
    paths = set()
    for name in filter(None, tracked):
        path = Path(name)
        if path.parts[0].startswith("."):
            continue
        if path.suffix in PUBLIC_EXTENSIONS or path == Path("radio/radio.json") or len(path.parts) == 1 and path.name in PUBLIC_DATA:
            paths.add(path)
    if Path("index.html") not in paths:
        raise RuntimeError("Pages index.html is missing")
    print(fingerprint(paths))


if __name__ == "__main__":
    main()
