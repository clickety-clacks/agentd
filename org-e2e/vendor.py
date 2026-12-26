#!/usr/bin/env python3
"""Build an offline Cargo directory source from Cargo.lock.

Usage: vendor.py CARGO_LOCK DESTINATION

Downloads each crates.io package pinned in CARGO_LOCK, verifies it against the
lockfile checksum, and unpacks it in the layout `cargo vendor` produces, so the
journey can build with no network access.
"""
import hashlib
import io
import json
import os
import sys
import tarfile
import urllib.request

CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"


def read_lock(lock_path):
    """Return the [[package]] tables of a Cargo.lock as dicts of string keys."""
    packages, current = [], None
    with open(lock_path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line == "[[package]]":
                current = {}
                packages.append(current)
            elif line.startswith("["):
                current = None
            elif current is not None and " = \"" in line:
                key, value = line.split(" = ", 1)
                current[key] = value.strip('"')
    return packages


def main(lock_path, destination):
    packages = read_lock(lock_path)
    os.makedirs(destination, exist_ok=True)
    count = 0
    for package in packages:
        source = package.get("source")
        if source is None:
            continue
        if source != CRATES_IO:
            sys.exit(f"unsupported dependency source for {package['name']}: {source}")
        name, version, expected = package["name"], package["version"], package["checksum"]
        url = f"https://static.crates.io/crates/{name}/{name}-{version}.crate"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        actual = hashlib.sha256(data).hexdigest()
        if actual != expected:
            sys.exit(f"checksum mismatch for {name} {version}: {actual} != {expected}")
        target = os.path.join(destination, f"{name}-{version}")
        prefix = f"{name}-{version}/"
        files = {}
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive.getmembers():
                if not member.name.startswith(prefix):
                    sys.exit(f"unexpected path in {name} {version}: {member.name}")
                relative = member.name[len(prefix):]
                if not member.isfile() or relative in ("", ".cargo-ok"):
                    continue
                content = archive.extractfile(member).read()
                path = os.path.join(target, relative)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as out:
                    out.write(content)
                if member.mode & 0o111:
                    os.chmod(path, 0o755)
                files[relative] = hashlib.sha256(content).hexdigest()
        with open(os.path.join(target, ".cargo-checksum.json"), "w") as out:
            json.dump({"files": files, "package": expected}, out, sort_keys=True)
        count += 1
    print(f"Vendored {count} locked crates")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
