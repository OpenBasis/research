"""Check Study 1 files and selected calculations offline with the standard library."""

import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from datetime import datetime, timedelta
import zlib


ROOT = Path(__file__).resolve().parent
MANIFEST = "SHA256SUMS"
EQUITY = "verification/equity.csv.gz"
PATHS = "results/tables/bootstrap_paths.csv"
STRESS = "results/tables/stress_battery.csv"
REQUIRED = {
    EQUITY, PATHS, STRESS, "verify.py", "verification/README.md",
    "results/figures/one-dollar.png", "results/figures/extension.png",
}
INITIAL = 2_000_000
FIRST = datetime(2023, 6, 23)
HOURS = 30_504
SPLIT = HOURS - 2_121 - 1  # Index of the last mark before the extension.


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def compare(label, value, expected, digits=0):
    """Compare at the precision displayed in the report."""
    require(round(value, digits) == expected,
            f"{label} expected {expected}, calculated {value}")


def check_record():
    """Connect released files to the original inventory and both result manifests."""
    def manifest(name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))

    def digest(name):
        check = hashlib.sha256()
        with (ROOT / name).open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                check.update(chunk)
        return check.hexdigest()

    reviewed = manifest("audit/round-2/submitted_hashes.json")
    corrected = manifest("audit/checks/after-review-hashes.json")
    require(len(reviewed) == 76 and reviewed.keys() == corrected.keys(),
            "Unexpected result manifest")
    inputs = manifest("inputs/inputs.json")
    require(len(inputs) == 659, "Unexpected historical input count")
    require(digest("inputs/inputs.json") == "253f9bc4b85b69d986c71e76b721779cf0c9c1dc7a6e68f81e5664fa68532038",
            "Input index differs from the seal")
    require(digest("DESIGN.md") == "e9540bd40d756470cc771a48867a9448c02b259af103a275360dbe3ac52e1bc5",
            "Design differs from the seal")
    with (ROOT / "data/RECORD.csv").open(encoding="utf-8", newline="") as f:
        entries = list(csv.DictReader(f))
    names = {e["original_path"] for e in entries}
    require(len(names) == len(entries) == 829, "Unexpected publication inventory")
    require(all("inputs/" + p in names for p in inputs), "Missing input reference")
    require(all("results/" + p in names for p in corrected), "Missing output reference")
    files = set((ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
    kept = 0
    for row in entries:
        old, new = row["original_path"], row["public_path"]
        old_hash, new_hash = row["original_sha256"], row["public_sha256"]
        kind = row["treatment"]
        require(kind in ("original", "edited", "extract", "withheld"),
                f"Unknown treatment for {old}")
        if old.startswith("inputs/") and old != "inputs/inputs.json":
            require(inputs[old[7:]] == old_hash, f"Wrong input reference for {old}")
        if old.startswith("results/"):
            key = old[8:]
            require(corrected[key] == old_hash, f"Wrong result reference for {old}")
            if kind == "original":
                require(reviewed[key] == old_hash, f"Mismatch with Round 2 for {old}")
                kept += 1
        if kind == "withheld":
            require(not new and not new_hash, f"Unexpected destination for {old}")
        else:
            require(f"{new_hash}  {new}" in files, f"Public record mismatch for {old}")
            if kind == "original":
                require(old_hash == new_hash, f"Changed original {old}")
    require(kept == 61, "Unexpected number of unchanged results")
    print(f"Design, input inventory and publication record agree | {kept} original results match Round 2")


def check_files():
    manifest = ROOT / MANIFEST
    require(manifest.is_file() and not manifest.is_symlink(),
            "Expected a regular SHA256SUMS file")
    pins = {}
    seen = set()
    for i, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match, f"Invalid checksum entry on line {i}")
        digest, name = match.groups()
        # Validate names before any access. The walker below reads only local files.
        require(name.isprintable() and "\\" not in name and ":" not in name and
                all(p not in ("", ".", "..") and p == p.strip() for p in name.split("/")),
                f"Unsafe file name on line {i}")
        key = name.casefold()
        require(key not in seen and key != MANIFEST.casefold(),
                f"Duplicate or self-referential checksum on line {i}")
        seen.add(key)
        pins[name] = digest

    missing = REQUIRED.difference(pins)
    require(not missing, f"Missing mandatory checksums for {sorted(missing)}")

    def walk_error(error):
        raise error

    count = len(pins)
    for base, dirs, files in os.walk(ROOT, onerror=walk_error, followlinks=False):
        for name in dirs + files:
            path = Path(base, name)
            rel = path.relative_to(ROOT).as_posix()
            require(not path.is_symlink() and path.resolve() == path,
                    f"Link or redirected path in package at {rel}")
            if name in dirs:
                continue
            require(path.is_file(), f"Expected a regular file at {rel}")
            if rel == MANIFEST or name == ".DS_Store":
                continue
            require(rel in pins, f"Unlisted file {rel}")
            digest = hashlib.sha256()
            with path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
            require(digest.hexdigest() == pins.pop(rel), f"SHA-256 mismatch for {rel}")
    require(not pins, f"Missing files {sorted(pins)}")
    print(f"Verified SHA-256 for {count} files")


def number(row, key):
    value = float(row[key])
    require(math.isfinite(value), f"Non-finite value in {key}")
    return value


def check_history():
    funding = []
    peak = INITIAL
    drawdown = 0.0
    with gzip.open(ROOT / EQUITY, "rt", newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source, strict=True)
        require(reader.fieldnames == ["utc", "nav", "reserve_only", "funding"],
                "Unexpected equity fields")
        for i, row in enumerate(reader):
            expected = (FIRST + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
            require(i < HOURS and row["utc"] == expected and None not in row,
                    f"Expected exactly one observation per UTC hour, row {i + 1}")
            nav, reserve = number(row, "nav"), number(row, "reserve_only")
            require(min(nav, reserve) > 0, f"Invalid balance at {expected}")
            funding.append(number(row, "funding"))
            peak = max(peak, nav)
            drawdown = max(drawdown, 1 - nav / peak)
            if i == SPLIT:
                require(expected == "2026-09-17T14:00:00Z", "Incorrect extension boundary")
                start_nav, start_reserve = nav, reserve
    require(len(funding) == HOURS, f"Expected {HOURS} marks, found {len(funding)}")
    per_dollar = nav / INITIAL, reserve / INITIAL
    annual, benchmark = (v ** (8760 / HOURS) - 1 for v in per_dollar)
    added, passive = nav / start_nav - 1, reserve / start_reserve - 1
    net, added_net = math.fsum(funding), math.fsum(funding[SPLIT + 1:])
    negative = sum(v < 0 for v in funding)

    compare("Ending baseline", nav, 2565275.09, 2)
    compare("Ending reserve", reserve, 2359861.73, 2)
    compare("Baseline per dollar", per_dollar[0], 1.2826, 4)
    compare("Reserve per dollar", per_dollar[1], 1.1799, 4)
    compare("Baseline annualized (%)", annual * 100, 7.41, 2)
    compare("Reserve annualized (%)", benchmark * 100, 4.87, 2)
    compare("Full gap (bp)", (annual - benchmark) * 10000, 254.38, 2)
    compare("Baseline extension (%)", added * 100, 0.476, 3)
    compare("Reserve extension (%)", passive * 100, 0.850, 3)
    compare("Extension gap (bp)", (added - passive) * 10000, -37.45, 2)
    compare("Baseline drawdown (%)", drawdown * 100, 0.594, 3)
    compare("Total funding", net, 390504.26, 2)
    compare("Funding over extension", added_net, 20218.61, 2)
    compare("Negative cash-flow hours", negative, 3521)

    print(f"{HOURS:,} hours | baseline and reserve, respectively")
    print(f"End value per dollar    {per_dollar[0]:.4f}    {per_dollar[1]:.4f}")
    print(f"Annualized              {annual:.2%}     {benchmark:.2%}    {(annual-benchmark)*10000:+.2f} bp")
    print(f"Added hours, cumulative {added:.3%}    {passive:.3%}   {(added-passive)*10000:+.2f} bp")
    print(f"Baseline maximum drawdown {drawdown:.3%}")
    print(f"Net funding ${net:,.2f} | ${added_net:,.2f} in added hours | {negative:,} negative hours")


def table(name, n):
    with (ROOT / name).open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source, strict=True))
    require(len(rows) == n and all(r["status"] == "0" for r in rows),
            f"Expected {n} successful rows in {name}")
    return rows


def p5(values):
    ordered = sorted(values)
    position = (len(ordered) - 1) * 0.05
    i = int(position)
    return ordered[i] + (position - i) * (ordered[i + 1] - ordered[i])


def check_scenarios():
    rows = table(PATHS, 1000)
    require(sorted(int(r["path"]) for r in rows) == list(range(1000)), "Invalid path IDs")
    baseline = [number(r, "apy") for r in rows]
    reserve = [number(r, "floor_apy") for r in rows]
    x, y = p5(baseline), p5(reserve)
    paired = p5([a - b for a, b in zip(baseline, reserve)])
    halted = sum(int(row["halts"]) > 0 for row in rows)
    compare("Baseline p5 (%)", x * 100, 6.72, 2)
    compare("Reserve p5 (%)", y * 100, 4.52, 2)
    compare("Difference of p5s (bp)", (x - y) * 10000, 219.83, 2)
    compare("Paired p5 (bp)", paired * 10000, 200.01, 2)
    compare("Halted paths", halted, 59)
    print(f"Fifth percentiles       {x:.2%}     {y:.2%}    {(x-y)*10000:+.2f} bp")
    print(f"Fifth percentile of paired gaps {paired*10000:+.2f} bp | {halted} of {len(rows):,} paths halted")

    scenarios = table(STRESS, 672)
    keys = {(r["scenario"], r["anchor_requested"], r["route_path"]) for r in scenarios}
    require(len(keys) == len(scenarios), "Repeated stress scenario")
    require(all(r["coverage_complete"] == "1" for r in scenarios), "Incomplete stress coverage")
    loss, name = min((number(r, "loss_trough_frac"), r["scenario"]) for r in scenarios)
    compare("Worst scenario trough (%)", loss * 100, -15.55, 2)
    require(name == "F4_outage_30d_rec0", "Unexpected worst scenario")
    print(f"Worst of {len(scenarios)} stress cases {loss:.2%} from anchor | {name}")


if __name__ == "__main__":
    try:
        check_files()
        check_record()
        check_history()
        check_scenarios()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, EOFError,
            csv.Error, zlib.error) as error:
        sys.exit(f"Verification failed: {error}")
    print("Selected calculations agree. This check uses saved outputs only.")
