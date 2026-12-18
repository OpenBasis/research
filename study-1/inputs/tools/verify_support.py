"""Cross-check captured support series, warm-up and changed fields. No strategy calculations."""
from collections import Counter
import json
from pathlib import Path
import sys
import capture_hourly as h
import capture_support as a

def read(path):
    return json.loads(path.read_bytes())

def records(path):
    return [json.loads(row) for row in path.read_text().splitlines() if row.strip()]

class Replay:
    """Supply the collector with exactly the replies in its ledger, in order."""
    def __init__(self, path):
        self.base = path
        self.entries = iter(row for row in records(path / "requests.jsonl") if "file" in row)
        self.count = 0

    def json(self, tag, url, payload=None):
        row = next(self.entries)
        body = json.loads(row["body"]) if row.get("body") else None
        a.insist((row["tag"], row["url"], body) == (tag, url, payload), "Unexpected " + tag)
        raw = (self.base / row["file"]).read_bytes()
        a.insist(a.digest(raw) == row["sha256"] and row["bytes"] == len(raw), "Bad hash " + tag)
        self.count += 1
        return json.loads(raw)

    def done(self):
        a.insist(next(self.entries, None) is None, "Unused response")

def check(root, original):
    raw = original / "data/raw"
    norm = root / "support/normalized"
    hourly = root / "hourly"
    report = {"scope": "Source replay, inventories and field comparisons only.", "warmup": {}, "support": {}}
    info = report["support"]
    coverage = read(hourly / "coverage.json")
    for key, stream in coverage["streams"].items():
        src, coin = key.split("_")
        rel = Path(stream["normalized"]["file"])
        archive = read(raw / rel.relative_to("normalized"))
        refreshed = read(hourly / rel)
        def keyed(rows):
            return {h.label(src, coin, row): row for row in rows}
        new, old = keyed(refreshed), keyed(archive)
        supplied = sorted(t for t in new if t < h.START)
        a.insist(supplied == sorted(t for t in old if t < h.START), "Warm-up labels changed")
        if src == "D1":
            switch = h.epoch("2023-06-08")
            expected = list(range(h.WARM, switch, 8*h.HOUR)) + list(range(switch, h.START, h.HOUR))
        else:
            expected = list(range(h.WARM + h.HOUR, h.START, h.HOUR))
        a.insist(supplied == expected and h.START-h.HOUR in new, "Warm-up incomplete " + key)
        different = [h.utc(t) for t in supplied if old[t] != new[t]]
        out = Counter()
        for req in records(hourly / "provenance.jsonl"):
            if (req["source"], req["coin"]) != (src, coin) or req.get("status") != 200:
                continue
            for row in read(hourly / req["file"]):
                t = h.label(src, coin, row)
                if not req["source_start_s"] <= t - h.LAG[src] < req["source_stop_exclusive_s"]:
                    if t not in new:
                        out["outside_window"] += 1
                    elif new[t] == row:
                        out["same_as_in_range"] += 1
                    else:
                        out["inconsistent"] += 1
        a.insist(out["inconsistent"] == 0, "Inconsistent extra row " + key)
        report["warmup"][key] = dict(rows=len(supplied), changed=different, previous_label=h.utc(supplied[-1]),
            page_spill=dict(out), first_label=h.utc(supplied[0]))
    rec = Replay(root / "support")
    for coin in a.ASSETS:
        rows, summary = a.candles(rec, coin)
        a.insist(rows == read(norm / f"hyperliquid/candles1h_{coin}.json"), "Candle replay " + coin)
        info["D3_" + coin] = summary
    for tag, name in (("D4","liquidity_by_coin"),("D5","open_interest")):
        rows, summary = a.market_days(name, rec.json(tag, a.CDN + name))
        rel = "hl_stats/" + name + ".json"
        a.insist(rows == read(norm / rel), "Daily replay " + tag)
        for coin in a.ASSETS:
            def select(obj):
                data = obj["chart_data"]
                selected = data[coin] if isinstance(data, dict) else [x for x in data if x["coin"] == coin]
                return {x["time"]: x for x in selected}
            old, new = select(read(raw / rel)), select(rows)
            counter = Counter(k for t in new.keys() & old.keys() for k in old[t].keys() | new[t].keys()
                              if old[t].get(k) != new[t].get(k))
            dates = {int(a.stats_day(t)) for t in new}
            summary[coin]["changed_fields"] = dict(counter)
            summary[coin]["missing_dates"] = [h.utc(t)[:10] for t in range(min(dates),max(dates),a.DAYS) if t not in dates]
            if "mid_price" in counter:
                summary[coin]["largest_absolute_mid_price_revision"] = max(abs(new[t]["mid_price"] - old[t]["mid_price"]) for t in new.keys() & old.keys())
        info[tag] = summary
    for name,pool in a.POOLS.items():
        tag = "D6" if name.startswith("aave") else ("D7" if name=="lido_steth" else "D9")
        rows, summary = a.rates(name, rec.json(tag, a.LLAMA + pool))
        rel = "defillama/" + name + ".json"
        a.insist(rows == read(norm / rel), "Rate replay " + name)
        def index(doc):
            return {x["timestamp"]:x for x in doc["data"] if a.epoch(x["timestamp"]) < h.EXTENSION - h.HOUR}
        old, new = index(read(raw / rel)), index(rows)
        summary["changed_fields"] = dict(Counter(k for t in old.keys() & new.keys() for k in ("apy", "apyBase","apyReward","tvlUsd")
                                                   if old[t].get(k) != new[t].get(k)))
        summary["non_null_counts"] = {k:sum(r.get(k) is not None for r in rows["data"]) for k in ("apy","apyBase","apyReward")}
        summary["absent_prior_timestamps"] = sorted(old.keys()-new.keys())
        info[tag+"_"+name] = summary
    rec.done()
    report["support_replayed"] = rec.count
    route = Replay(root / "route")
    meta = route.json("D11", a.HL, {"type":"meta"})
    a.insist(meta == read(root / "route/normalized/hyperliquid/meta.json"), "Metadata mismatch")
    a.insist(a.route(route) == read(root / "route/D10-candidate.json"), "D10 replay failed")
    route.done()
    report["route_replayed"] = route.count
    return report

if __name__ == "__main__":
    print(json.dumps(check(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
