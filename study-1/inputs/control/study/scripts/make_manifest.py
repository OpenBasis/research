"""Build data/MANIFEST.json: SHA256 of every raw, processed, result, report,
and frozen-rules artifact plus the study sources and the environment recipe.
Deterministic output (sorted keys, no timestamps beyond the pinned raw
provenance which lives in PROVENANCE.jsonl).
"""
import hashlib
import json
import os
import platform
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

SCOPES = {
    "raw": "data/raw",
    "registry": "data/registry.yaml",
    "processed": "data/processed",
    "reports": "reports",
    "frozen_rules": "frozen_rules",
    "study_sources": "study",
    "design": "DESIGN.md",
    "lockfile": "requirements.lock",
}
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk(rel):
    p = os.path.join(ROOT, rel)
    if os.path.isfile(p):
        return {rel: sha256_file(p)}
    out = {}
    for dirpath, dirnames, filenames in os.walk(p):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
        for fn in sorted(filenames):
            if fn.endswith(".pyc") or fn == ".DS_Store":
                continue
            fp = os.path.join(dirpath, fn)
            out[os.path.relpath(fp, ROOT)] = sha256_file(fp)
    return out


def env_block():
    try:
        import numpy
        import pandas
        import numba
        pkg = {"numpy": numpy.__version__, "pandas": pandas.__version__,
               "numba": numba.__version__}
    except ImportError:
        pkg = {}
    return {
        "python": sys.version.split()[0],
        "platform": f"{platform.system()}-{platform.machine()}",
        "packages": pkg,
        "env": {"PYTHONHASHSEED": "0", "TZ": "UTC", "SOURCE_DATE_EPOCH": "0",
                "MPLBACKEND": "Agg", "thread_counts": "1 (all BLAS/OMP)"},
        "lockfile": "requirements.lock (pip freeze of the study venv)",
    }


def main():
    manifest = {"scopes": {}, "environment": env_block()}
    for name, rel in SCOPES.items():
        files = walk(rel)
        manifest["scopes"][name] = {
            "n_files": len(files),
            "files": files,
        }
    out = os.path.join(ROOT, "data", "MANIFEST.json")
    with open(out, "w") as f:
        json.dump(manifest, f, sort_keys=True, indent=1)
        f.write("\n")
    total = sum(s["n_files"] for s in manifest["scopes"].values())
    print(f"manifest: {total} files hashed -> data/MANIFEST.json")


if __name__ == "__main__":
    main()
