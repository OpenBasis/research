"""Compare the included historical hashes and receipts using only the standard library."""
from pathlib import Path
from hashlib import sha256
import json

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise SystemExit("Mismatch in " + message)


def compare_round(n, expected, build_prefix):
    base = Path(f"round-{n}")
    receipt = read(base / "RECEIPT.json")
    submitted = base / "submitted_hashes.json"
    reference = digest(submitted)
    require(reference == receipt["submitted_result_manifest_sha256"], str(submitted))
    require(len(read(submitted)) == expected, "output count for " + str(base))
    for attempt in (1, 2):
        name = f"audit-evidence/manifests/{build_prefix}-{attempt}-result_hashes.json"
        require(reference == digest(base / name) == receipt["sha256"][name], name)
    print(f"Round {n} · both archived reviewer manifests match all {expected} submitted hashes")
    return read(submitted)


def main():
    copies = read("checks/public-copies.json")
    for name, record in copies.items():
        require(digest(name) == record["published_sha256"], name)
    for n in (1, 2):
        base = Path(f"round-{n}")
        witnesses = read(base / "RECEIPT.json")["sha256"]
        for key in ("AUDIT_RESPONSE.md", "audit-evidence/notes/test_plan.md" if n == 1 else "audit-evidence/TEST_PLAN.md"):
            original = copies[(base / key).as_posix()]["original_sha256"]
            require(original == witnesses[key], str(base / key))
    print("Public transcriptions match their listed hashes. Original verdict and plan hashes agree with the receipts.")
    first = compare_round(1, 68, "cold-audit")
    second = compare_round(2, 76, "cold-r2")
    revised = read("checks/after-review-hashes.json")
    docs = {"ASSUMPTIONS.md", "CLAIMS.md", "DATA_APPENDIX.md", "PUBLICATION.md", "REPORT.md"}
    require(first.keys() <= second.keys(), "Round 1 file retention")
    require({k for k in first if first[k] != second[k]} == docs | {"validation/source_clock.json"},
            "Round 1 to Round 2 differences")
    require(second.keys() == revised.keys(), "post-review file list")
    require({k for k in second if second[k] != revised[k]} == docs, "post-review differences")
    for phase, name in (("round-2", "round-2/submitted_hashes.json"),
                        ("after-review", "checks/after-review-hashes.json")):
        builds = read(f"checks/internal-{phase}.json")["builds"]
        for i in ("one", "two"):
            require(builds[i]["manifest_sha256"] == digest(name), phase + " build " + i)
    print("Round 1 to Round 2 · 62 unchanged, 6 revised, 8 added")
    print("Round 2 to the corrected draft · 71 unchanged, 5 revised documents")
    print("This checks consistency of the published records only. No strategy simulation ran.")


if __name__ == "__main__":
    main()
