#!/usr/bin/env python3
"""Verify original files, seed the R2 binding, and check a deployed copy."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inventory():
    rows = read_json(ROOT / "originals.json")
    keys = read_json(PUBLIC / "file-index.json")["keys"]
    if len(set(keys)) != len(rows) or set(keys) != {row["key"] for row in rows}:
        raise ValueError("originals.json and public/file-index.json disagree")
    for row in rows:
        if row["file"] != row["sha256"] + Path(row["key"]).suffix.lower():
            raise ValueError(f"Incorrect release filename for {row['key']}")
    return rows


def check_files(rows, media):
    for row in rows:
        path = media / row["file"]
        if not path.is_file() or path.stat().st_size != row["bytes"]:
            raise ValueError(f"Missing or incorrect size: {path}")
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != row["sha256"]:
                raise ValueError(f"SHA-256 mismatch: {path}")
    print(f"Verified {len(rows)} originals by byte count and SHA-256", flush=True)


def upload(rows, media, remote):
    check_files(rows, media)
    config = read_json(ROOT / "wrangler.jsonc")
    bucket = next(entry["bucket_name"] for entry in config["r2_buckets"] if entry["binding"] == "FILES")
    cli = ROOT / "node_modules/wrangler/bin/wrangler.js"
    if not cli.is_file():
        raise ValueError("Run npm ci to install Wrangler first")
    target = "--remote" if remote else "--local"
    print(f"Uploading to {bucket} ({target[2:]})", flush=True)

    def put(row):
        command = ["node", str(cli), "r2", "object", "put", f"{bucket}/{row['key']}",
                   target, "--file", str(media / row["file"]), "--content-type", row["content_type"]]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"Upload failed for {row['key']}\n{result.stderr}\n{result.stdout}")

    # Local Wrangler commands share a single SQLite-backed R2 store.
    with ThreadPoolExecutor(max_workers=4 if remote else 1) as pool:
        for count, _ in enumerate(pool.map(put, rows), 1):
            if count % 20 == 0 or count == len(rows):
                print(f"Uploaded {count}/{len(rows)}", flush=True)


def check_site(rows, origin, full):
    def fetch(path, method="GET", headers=None):
        return urlopen(Request(origin + path, method=method, headers=headers or {}), timeout=45)

    for path in PUBLIC.rglob("*"):
        if not path.is_file() or path.name in {"_headers", "404.html"}:
            continue
        route = path.relative_to(PUBLIC).as_posix().removesuffix("index.html")
        with fetch("/" + quote(route)) as result:
            if result.read() != path.read_bytes():
                raise ValueError(f"Static resource mismatch: {path.relative_to(PUBLIC)}")
    print("Verified static pages and preview assets", flush=True)

    def check_object(row):
        route = "/files/" + quote(row["key"])
        with fetch(route + "?dl=1", method="HEAD") as result:
            if int(result.headers.get("X-Object-Size", -1)) != row["bytes"]:
                raise ValueError(f"Incorrect size from site: {row['key']}")
            if not result.headers.get("Content-Disposition", "").startswith("attachment;"):
                raise ValueError(f"Download header missing: {row['key']}")
        if row["content_type"] == "video/mp4":
            with fetch(route, headers={"Range": "bytes=16-31"}) as result:
                if result.status != 206 or result.headers.get("Content-Range") != f"bytes 16-31/{row['bytes']}":
                    raise ValueError(f"Range response invalid: {row['key']}")
                if len(result.read()) != 16:
                    raise ValueError(f"Incorrect range size: {row['key']}")
        if full:
            with fetch(route) as result:
                if hashlib.file_digest(result, "sha256").hexdigest() != row["sha256"]:
                    raise ValueError(f"SHA-256 mismatch from site: {row['key']}")

    with ThreadPoolExecutor(max_workers=6) as pool:
        for _ in pool.map(check_object, rows):
            pass
    print(f"Verified {len(rows)} originals and video seeking" + (" with SHA-256" if full else ""), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "upload"):
        command = sub.add_parser(action)
        command.add_argument("--media", type=Path, default=ROOT / ".docbay-media")
        if action == "upload":
            command.add_argument("--remote", action="store_true", help="write to Cloudflare R2, instead of local storage")
    site = sub.add_parser("site")
    site.add_argument("origin")
    site.add_argument("--full", action="store_true", help="download and hash every original")
    args = parser.parse_args()
    rows = inventory()
    if args.action == "check":
        check_files(rows, args.media.resolve())
    elif args.action == "upload":
        upload(rows, args.media.resolve(), args.remote)
    else:
        check_site(rows, args.origin.rstrip("/"), args.full)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        sys.exit(str(error))
