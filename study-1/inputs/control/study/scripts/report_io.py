"""Deterministic artifact I/O: fixed float formatting, sorted keys, LF endings,
no timestamps. Every published table/json goes through here (DESIGN §12).
"""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TABLES = os.path.join(ROOT, "reports", "tables")
FIGS = os.path.join(ROOT, "reports", "figures")


def fmt(x):
    if isinstance(x, float):
        return "%.10g" % x
    return str(x)


def save_csv(name, header, rows):
    os.makedirs(TABLES, exist_ok=True)
    path = os.path.join(TABLES, name)
    with open(path, "w", newline="") as f:
        f.write(",".join(header) + "\n")
        for r in rows:
            f.write(",".join(fmt(x) for x in r) + "\n")
    return path


def save_json(name, obj):
    os.makedirs(TABLES, exist_ok=True)
    path = os.path.join(TABLES, name)
    with open(path, "w") as f:
        json.dump(obj, f, sort_keys=True, indent=1, default=float)
        f.write("\n")
    return path


def load_json(name):
    with open(os.path.join(TABLES, name)) as f:
        return json.load(f)
