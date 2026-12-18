"""Synthetic, in-memory tests. No network, market history or artifact writes."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest import mock

import capture_hourly as cap

H = cap.HOUR


def fixture(source, coin, stamp):
    if source == "D1":
        return {"coin": coin, "time": stamp * 1000 + 61_234,
                "fundingRate": "0.001", "premium": "-0.002"}
    return [stamp, 1, 4, 3, 2, 0]


class ClockTests(unittest.TestCase):
    def test_fixed_calendar_and_request_bounds(self):
        self.assertEqual(cap.utc(cap.WARM), "2023-05-12T00:00:00Z")
        self.assertEqual(cap.utc(cap.START), "2023-06-23T00:00:00Z")
        self.assertEqual(cap.utc(cap.EXTENSION), "2026-09-17T15:00:00Z")
        self.assertEqual(cap.utc(cap.END), "2026-12-14T23:00:00Z")
        self.assertEqual((cap.EXTENSION - cap.START) // H, 28383)
        self.assertEqual((cap.END - cap.EXTENSION) // H + 1, 2121)
        for source in ("D1", "D2"):
            pages = list(cap.pages(source, "ETH"))
            self.assertEqual(pages[0]["source_start_s"], cap.WARM)
            for prev, page in zip(pages, pages[1:]):
                self.assertEqual(prev["source_stop_exclusive_s"], page["source_start_s"] + H)
                hours = (page["source_stop_exclusive_s"] - page["source_start_s"]) // H
                self.assertLess(hours, cap.PAGE_LIMIT[source])
            if source == "D1":
                self.assertEqual(json.loads(pages[-1]["body"])["endTime"], (cap.END + H) * 1000 - 1)
            else:
                self.assertEqual(pages[-1]["parameters"]["end"], cap.utc(cap.END))
                self.assertEqual(cap.label(source, "ETH", fixture(source, "ETH", cap.END - H)), cap.END)

    def test_schema_and_wrong_units(self):
        d1 = fixture("D1", "BTC", cap.END)
        for changes in ({"time": cap.END}, {"premium": None}, {"fundingRate": "NaN"},
                        {"coin": "ETH"}, {"time": False}):
            with self.assertRaises(ValueError):
                cap.label("D1", "BTC", {**d1, **changes})
        for bad in ([cap.END + 1, 1, 4, 3, 2, 0], [cap.END, 3, 1, 2, 2, 0],
                    [cap.END, 1, 4, 3, 2, -1], [cap.END, 1, 4, 3, True, 0], []):
            with self.assertRaises(ValueError):
                cap.label("D2", "BTC", bad)

    def test_destination_refuses_existing_or_nested_source(self):
        folder = Path(__file__).resolve().parent
        with mock.patch.object(Path, "mkdir") as mkdir:
            with self.assertRaises(FileExistsError):
                cap.new_destination(folder)
            with self.assertRaises(ValueError):
                cap.new_destination(folder / "would-be-capture")
            mkdir.assert_not_called()

    def test_destination_checks_resolved_ancestor_case_insensitively(self):
        # Model a directory symlink without creating any files on disk.
        alias = Path("fixture-link") / "new"
        resolved = Path.cwd() / "BaSeLiNe OrIgInAL" / "inside" / "new"
        original = Path.resolve
        with mock.patch.object(Path, "resolve", autospec=True,
                               side_effect=lambda p: resolved if p == alias else original(p)), \
                mock.patch.object(Path, "mkdir") as mkdir:
            with self.assertRaisesRegex(ValueError, "source tree"):
                cap.new_destination(alias)
            mkdir.assert_not_called()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(cap.urllib.request.OpenerDirector, "open",
                          side_effect=AssertionError("network forbidden")).start()
        mock.patch.multiple(cap, START=cap.WARM + 4*H, EXTENSION=cap.WARM + 8*H,
                            END=cap.WARM + 12*H, PAGE_HOURS={"D1": 4, "D2": 4}).start()
        self.sleep = mock.patch.object(cap.time, "sleep").start()
        self.request = mock.patch.object(cap, "request", side_effect=self.response).start()
        mock.patch.object(cap, "save", side_effect=self.save).start()
        self.log, self.saved, self.skip = io.BytesIO(), {}, set()
        self.mutate = lambda page, rows: rows

    def save(self, root, filename, body):
        self.assertNotIn(filename, self.saved)
        self.saved[filename] = body
        return {"file": filename, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}

    def response(self, page):
        source, coin = page["source"], page["coin"]
        rows = [fixture(source, coin, t) for t in
                range(page["source_start_s"], page["source_stop_exclusive_s"], H)
                if t + cap.LAG[source] not in self.skip]
        if source == "D2":
            rows.reverse()
        return 200, None, cap.encode(self.mutate(page, rows))

    def stream(self, source="D1"):
        return cap.capture_stream(None, self.log, source, "ETH")

    def test_bounded_normalization_and_minute_jitter(self):
        self.mutate = lambda p, rows: rows + [fixture(p["source"], "ETH", cap.END + H)]
        for source, rel in (("D1", "hyperliquid/funding_ETH.json"),
                            ("D2", "coinbase/candles1h_ETHUSD.json")):
            info = self.stream(source)
            self.assertEqual(info["status"], "complete")
            self.assertGreater(info["out_of_page_rows"], 0)
            self.assertTrue(info["duplicates"])
            rows = json.loads(self.saved["normalized/" + rel])
            labels = [cap.label(source, "ETH", r) for r in rows]
            self.assertEqual(labels, list(range(cap.WARM + cap.LAG[source], cap.END + H, H)))
            if source == "D1":
                self.assertEqual(rows[-1]["time"], cap.END * 1000 + 61_234)
                self.assertEqual(info["jitter_ms_by_normalized_row"][-1], 61_234)
                rows[-1]["time"] = (cap.END + H) * 1000 - 1
                self.assertEqual(cap.label(source, "ETH", rows[-1]), cap.END)
            else:
                self.assertEqual(rows[-1][0], cap.END - H)

    def test_missing_endpoints_do_not_rewind(self):
        self.skip = {cap.END}
        for source in ("D1", "D2"):
            info = self.stream(source)
            self.assertEqual(info["status"], "blocked")
            self.assertIsNone(info["boundary_records"][cap.utc(cap.END)])
            self.assertNotIn("normalized", info)

    def test_missing_warmup_and_start(self):
        self.skip = {cap.WARM + H, cap.START}
        info = self.stream("D2")
        self.assertEqual(info["status"], "blocked")
        self.assertEqual(len(info["problems"]), 2)

    def test_sparse_eight_hour_warmup(self):
        with mock.patch.multiple(cap, START=cap.WARM + 16*H, EXTENSION=cap.WARM + 20*H,
                                 END=cap.WARM + 24*H, PAGE_HOURS={"D1": 24}):
            self.skip = {cap.WARM + i*H for i in range(16) if i % 8}
            info = self.stream()
            self.assertEqual(info["status"], "review_gaps")
            self.assertEqual(info["segments"]["warmup"]["present"], 2)
            self.assertEqual(info["segments"]["original"]["missing_labels"], [])
            self.assertIn("normalized", info)

    def test_premium_seed_required(self):
        with mock.patch.dict(cap.PAGE_HOURS, D1=24):
            self.skip = set(range(cap.WARM, cap.START, H))
            info = self.stream()
            self.assertEqual(info["status"], "blocked")
            self.assertIn("no valid pre-window premium", info["problems"])

    def test_gaps_on_both_sides_of_split(self):
        self.skip = {cap.START + H, cap.EXTENSION}
        info = self.stream()
        self.assertEqual(info["status"], "review_gaps")
        for name, gap in (("original", cap.START + H), ("extension", cap.EXTENSION)):
            self.assertEqual(info["segments"][name]["missing_labels"], [cap.utc(gap)])
        rows = json.loads(self.saved[info["normalized"]["file"]])
        self.assertTrue(self.skip.isdisjoint(cap.label("D1", "ETH", row) for row in rows))

    def test_distinct_payments_in_one_label_and_conflicting_candles(self):
        def mutate(page, rows):
            if page["page"] == 2:
                if page["source"] == "D1":
                    rows[0]["time"] += 1
                else:
                    rows[-1][4] += 1
            return rows
        self.mutate = mutate
        for source in ("D1", "D2"):
            info = self.stream(source)
            self.assertEqual(info["status"], "blocked")
            self.assertEqual(len(info["conflicts"]), 1)
            self.assertNotIn("normalized", info)

    def test_retry_log_and_raw_bytes(self):
        self.request.side_effect = [(429, "3", b"slow down"), TimeoutError("timeout"),
                                    (200, None, b" [  ]\n")]
        page = next(cap.pages("D1", "ETH"))
        self.assertEqual(cap.capture_page(None, self.log, page), b" [  ]\n")
        records = [json.loads(line) for line in self.log.getvalue().splitlines()]
        self.assertEqual([r["status"] for r in records], [429, None, 200])
        self.assertEqual([r["wait_s"] for r in records], [0.6, 3, 4])
        self.assertEqual(records[0]["sha256"], hashlib.sha256(b"slow down").hexdigest())
        self.assertEqual(self.saved[records[2]["file"]], b" [  ]\n")
        self.assertTrue(records[2]["retrieved_utc"].endswith("Z"))
        self.assertEqual(records[2]["parameters"], json.loads(records[2]["body"]))

    def test_transport_failure_has_no_gap_census(self):
        self.request.side_effect = [(503, None, b"busy")] * 3
        info = self.stream()
        self.assertEqual(info["status"], "blocked")
        self.assertNotIn("segments", info)
        self.assertEqual(self.request.call_count, 3)

    def test_bad_page_has_no_gap_census(self):
        self.request.side_effect = [(200, None, b"[]"), (200, None, b"not-json")]
        for source in ("D1", "D2"):
            info = self.stream(source)
            self.assertEqual(info["status"], "blocked")
            self.assertNotIn("segments", info)

    def test_four_stream_manifest(self):
        with mock.patch.object(cap, "new_destination", return_value=Path("fixture")), \
                mock.patch.object(Path, "open", return_value=contextlib.nullcontext(self.log)), \
                mock.patch.object(Path, "read_bytes", side_effect=self.log.getvalue), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cap.capture("fixture"), 0)
        report = json.loads(self.saved["coverage.json"])
        self.assertEqual(set(report["streams"]), {"D1_ETH", "D1_BTC", "D2_ETH", "D2_BTC"})
        self.assertEqual(report["provenance_sha256"], hashlib.sha256(self.log.getvalue()).hexdigest())


if __name__ == "__main__":
    unittest.main()
