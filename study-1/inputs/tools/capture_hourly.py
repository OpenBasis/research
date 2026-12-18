"""OpenBasis Study 1. Capture D1 and D2 into a new, private directory.

Usage: python3 -B capture_hourly.py OUTPUT_DIRECTORY
Exit 0 for complete inventories, 1 for missing labels needing review,
2 for blocked capture or invalid destination. No date fallback or gap filling.
"""
import argparse
import datetime as dt
import hashlib
import http.client
import json
import math
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request


def epoch(day, hour=0):
    return int(dt.datetime.fromisoformat(day).replace(hour=hour, tzinfo=dt.timezone.utc).timestamp())


def utc(seconds):
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


HOUR = 3600
WARM = epoch("2023-05-12")
START = epoch("2023-06-23")
EXTENSION = epoch("2026-09-17", 15)
END = epoch("2026-12-14", 23)
LAG = {"D1": 0, "D2": HOUR}
PAGE_HOURS = {"D1": 480, "D2": 288}
PAGE_LIMIT = {"D1": 500, "D2": 300}
HEADERS = {"User-Agent": "OpenBasis-Study1/1", "Accept": "application/json",
           "Accept-Encoding": "identity"}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def new_destination(path):
    path = Path(path).expanduser()
    if path.is_symlink() or path.exists():
        raise FileExistsError(f"Destination must be new: {path}")
    path = path.resolve()
    script_dir = Path(__file__).resolve().parent
    for parent in path.parents:
        if (parent == script_dir or parent.name.casefold() == "baseline original"
                or (parent / ".git").exists()
                or (parent / "study" / "engine").is_dir()
                or (parent / "provenance.jsonl").exists()):
            raise ValueError(f"Refusing a source tree or prior capture: {parent}")
    path.mkdir(mode=0o700)  # Existing parent only. Never reuse a previous destination.
    return path


def save(root, relative, body):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(body)
    return {"file": relative, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def pages(source, coin):
    """Request fixed source-time intervals [lo, hi), with one hour of overlap."""
    stop = END + HOUR - LAG[source]
    step = PAGE_HOURS[source] * HOUR
    for index, first in enumerate(range(WARM, stop, step), 1):
        lo, hi = max(WARM, first - HOUR), min(first + step, stop)
        if source == "D1":
            params = {"coin": coin, "type": "fundingHistory",
                      "startTime": lo * 1000, "endTime": hi * 1000 - 1}
            url = "https://api.hyperliquid.xyz/info"
            body = encode(params).decode()
        else:
            params = {"granularity": 3600, "start": utc(lo), "end": utc(hi)}
            url = (f"https://api.exchange.coinbase.com/products/{coin}-USD/candles?"
                   + urllib.parse.urlencode(params))
            body = None
        yield {"source": source, "coin": coin, "page": index, "url": url,
               "method": "POST" if body else "GET", "parameters": params, "body": body,
               "source_start_s": lo, "source_stop_exclusive_s": hi}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(page):
    data = page["body"].encode() if page["body"] else None
    req = urllib.request.Request(page["url"], data=data, headers=HEADERS)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        reply = urllib.request.build_opener(NoRedirect()).open(req, timeout=20)
    except urllib.error.HTTPError as error:
        reply = error  # Preserve denied, throttled and failed response bodies too.
    with reply:
        return reply.code, reply.headers.get("Retry-After"), reply.read()


def capture_page(root, log, page):
    """Pin each response before parsing. Failed attempts never become empty hours."""
    name = f"{page['source']}_{page['coin']}_{page['page']:04d}"
    delay = 0.6
    for attempt in range(1, 4):
        time.sleep(delay)
        record = dict(page, attempt=attempt, wait_s=delay, requested_utc=now())
        status = retry_after = None
        try:
            status, retry_after, body = request(page)
        except (OSError, http.client.HTTPException) as error:
            record.update(retrieved_utc=now(), status=None, error=str(error))
            if isinstance(error, http.client.IncompleteRead):
                record.update(save(root, f"raw/{name}_{attempt}.partial", error.partial))
        else:
            record.update(retrieved_utc=now(), status=status, retry_after=retry_after)
            record.update(save(root, f"raw/{name}_{attempt}.body", body))
        log.write(encode(record) + b"\n")
        log.flush()
        if status == 200:
            return body
        if status is not None and status not in (408, 429) and status < 500:
            break
        delay = 2 ** attempt
        if retry_after:
            if not retry_after.isdigit() or int(retry_after) > 60:
                break
            delay = max(delay, int(retry_after))
    raise ValueError(f"{name} unavailable after {attempt} attempt(s), see provenance.jsonl")


def number(value):
    if isinstance(value, bool) or not isinstance(value, (str, float, int)):
        raise ValueError("invalid numeric field")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("nonfinite numeric field")
    return value


def label(source, coin, row):
    if source == "D1":
        if not isinstance(row, dict) or row.get("coin") != coin:
            raise ValueError("invalid funding record or asset")
        stamp = row["time"]
        if type(stamp) is not int or not 10**12 <= stamp < 10**13:
            raise ValueError("funding time must be integer epoch milliseconds")
        number(row["fundingRate"])
        number(row["premium"])
        return (stamp // (HOUR * 1000)) * HOUR
    if not isinstance(row, list) or len(row) != 6:
        raise ValueError("expected six candle fields")
    stamp = row[0]
    if type(stamp) is not int or not 10**9 <= stamp < 10**10 or stamp % HOUR:
        raise ValueError("unaligned candle start or wrong time unit")
    if any(type(x) not in (int, float) for x in row[1:]):
        raise ValueError("candle prices and volume must be JSON numbers")
    low, high, opening, close, volume = map(number, row[1:])
    if not (0 < low <= opening <= high and low <= close <= high and volume >= 0):
        raise ValueError("invalid candle range or volume")
    return stamp + HOUR


def inventory(rows, source):
    """Only count scheduled timestamps. No rate, price or performance estimates."""
    windows = (("warmup", WARM + LAG[source], START),
               ("original", START, EXTENSION), ("extension", EXTENSION, END + HOUR))
    segments = {}
    for name, lo, hi in windows:
        labels = range(lo, hi, HOUR)
        missing = [utc(t) for t in labels if t not in rows]
        segments[name] = {"first_label": utc(lo), "last_label": utc(hi - HOUR),
                          "expected": len(labels), "present": len(labels) - len(missing),
                          "missing_labels": missing}
    checks = {}
    for t in (WARM + LAG[source], START - HOUR, START, EXTENSION - HOUR, EXTENSION,
              END - HOUR, END):
        row = rows.get(t)
        if row is None:
            checks[utc(t)] = None
        elif source == "D1":
            checks[utc(t)] = {"payment_ms": row["time"], "jitter_ms": row["time"] - t * 1000}
        else:
            checks[utc(t)] = {"candle_start_utc": utc(row[0])}
    return {"segments": segments, "boundary_records": checks}


def capture_stream(root, log, source, coin):
    rows, origin, canonical = {}, {}, {}
    info = {"status": "blocked", "problems": [], "duplicates": [], "conflicts": [],
            "out_of_page_rows": 0}
    for page in pages(source, coin):
        position = [page["page"], None]
        try:
            result = json.loads(capture_page(root, log, page))
            if not isinstance(result, list) or not result:
                raise ValueError("empty page or unexpected response schema")
            lo, hi = page["source_start_s"], page["source_stop_exclusive_s"]
            if len(result) > PAGE_LIMIT[source]:
                raise ValueError("response exceeds documented page size")
            seen = set()
            for index, row in enumerate(result):
                position = [page["page"], index]
                t = label(source, coin, row)
                # Extra Coinbase rows still participate in conflict detection,
                # but cannot fill a gap on another page or extend the cutoff.
                inside = lo <= t - LAG[source] < hi
                if not inside:
                    info["out_of_page_rows"] += 1
                if not WARM + LAG[source] <= t <= END:
                    continue
                if t in origin:
                    key = "duplicates" if encode(row) == canonical[t] else "conflicts"
                    info[key].append({"label": utc(t), "first": origin[t], "repeat": position})
                else:
                    origin[t], canonical[t] = position, encode(row)
                if inside:
                    seen.add(t)
                    rows.setdefault(t, row)
            if not seen:
                raise ValueError("no records inside requested page")
            if len(result) == PAGE_LIMIT[source] and len(seen) * HOUR < hi - lo:
                raise ValueError("possibly truncated page at source limit")
        except (ValueError, KeyError, OverflowError) as error:
            info["problems"].append(f"Page and zero-based row {position}: {error}")
            return info  # No gap census from an incomplete download.

    info.update(inventory(rows, source))
    if info["conflicts"]:
        info["problems"].append("different rows for one UTC label")
    warmup = info["segments"]["warmup"]
    # Early settlement cadence may be sparse. Keep absent D1 warm-up labels
    # separate from study gaps and require a dated premium seed.
    if source == "D1" and warmup["present"] == 0:
        info["problems"].append("no valid pre-window premium")
    if source == "D2" and warmup["missing_labels"]:
        info["problems"].append("incomplete candle warm-up")
    for endpoint in (START, END):
        if endpoint not in rows:
            info["problems"].append(f"missing endpoint {utc(endpoint)}")
    if info["problems"]:
        return info
    ordered = [rows[t] for t in sorted(rows)]
    if source == "D1":
        path = f"normalized/hyperliquid/funding_{coin}.json"
        info["jitter_ms_by_normalized_row"] = [r["time"] % (HOUR * 1000) for r in ordered]
    else:
        path = f"normalized/coinbase/candles1h_{coin}USD.json"
    info["normalized"] = save(root, path, encode(ordered))
    gaps = any(s["missing_labels"] for s in info["segments"].values())
    info["status"] = "review_gaps" if gaps else "complete"
    return info


def capture(destination):
    root = new_destination(destination)
    streams = {}
    with (root / "provenance.jsonl").open("xb") as log:
        for source in ("D1", "D2"):
            for coin in ("ETH", "BTC"):
                key = f"{source}_{coin}"
                streams[key] = capture_stream(root, log, source, coin)
                print(key, streams[key]["status"], *streams[key]["problems"], flush=True)
    levels = ("complete", "review_gaps", "blocked")
    code = max(levels.index(s["status"]) for s in streams.values())
    manifest = {"status": levels[code], "streams": streams, "finished_utc": now(),
                "provenance_sha256": hashlib.sha256((root / "provenance.jsonl").read_bytes()).hexdigest()}
    save(root, "coverage.json", encode(manifest) + b"\n")
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory")
    args = parser.parse_args()
    try:
        raise SystemExit(capture(args.output_directory))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
