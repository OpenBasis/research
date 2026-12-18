"""Synthetic fixtures only. No requests to the network."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import capture_support as aux
import capture_hourly as primary
import collect

class Sources(unittest.TestCase):
    def test_identical_dates_and_caps(self):
        self.assertEqual(primary.START,aux.FIRST)
        self.assertEqual(primary.END,aux.CUTOFF)
        self.assertEqual(30504,1+(primary.END-primary.START)//3600)
        self.assertEqual(2121,1+(primary.END-primary.EXTENSION)//3600)
        self.assertLess(primary.EXTENSION,aux.SAMPLE)
        self.assertLess(aux.SAMPLE,aux.CUTOFF)

    def test_defillama_uses_prior(self):
        sample={"timestamp":"2023-06-28T23:00:59.543Z","apy":0}
        exact={"timestamp":aux.iso(aux.CUTOFF),"apy":0}
        before={"timestamp":aux.iso(aux.CUTOFF-.25),"apy":1}
        rows,counts=aux.rates("test",{"data":[sample,exact,before,sample]})
        self.assertEqual(rows["data"],[sample,before])
        self.assertEqual(counts["duplicates"],1)
        self.assertEqual(counts["first_eligible_label"],"2023-06-29T00:00:00Z")
        with self.assertRaises(ValueError):
            aux.rates("test",{"data":[sample,dict(sample,apy=1)]})
        with self.assertRaises(ValueError):
            aux.epoch("2026-03-01T00:00:00")

    def test_stats_utc_lag(self):
        self.assertEqual(aux.stats_day("2026-04-03T00:00:00"),aux.epoch("2026-04-03T00:00:00Z"))
        with self.assertRaises(ValueError):
            aux.stats_day("2026-04-03T14:00:00")
        days=["2023-06-13","2026-12-13","2026-12-14"]
        raw=[dict(coin=c,time=d+"T00:00:00",open_interest=100) for c in aux.ASSETS for d in days]
        out,info=aux.market_days("open_interest",{"chart_data":raw})
        self.assertEqual(len(out["chart_data"]),4)
        self.assertEqual(info["ETH"]["last"],"2026-12-13T00:00:00Z")
        with self.assertRaises(ValueError):
            aux.market_days("open_interest",{"chart_data":raw[3:]})

    def test_treasury(self):
        dt,info=aux.treasury(b"DATE,DTB3\n2023-06-21,0.2\n2023-06-22,.\n2026-12-14,0.8\n")
        self.assertEqual(info["last"],"2023-06-21")
        self.assertNotIn(b"2026-12-14",dt)

    def test_candles_bound(self):
        class Fake:
            def json(_,tag,url,payload):
                t=payload["req"]["startTime"]
                return [dict(t=t,T=t+3599999,s="ETH",i="1h",c="20")]
        rows,meta=aux.candles(Fake(),"ETH")
        self.assertTrue(all(x["T"]<aux.CUTOFF*1000 for x in rows))
        self.assertEqual(meta["observations"],12)

    def test_route_fixture(self):
        first=101000000
        class RPC:
            count=0
            def json(self,tag,url,payload):
                self.count+=1
                if url==aux.HL:
                    return []
                method=payload["method"]
                if method=="eth_blockNumber":
                    return dict(result=hex(first+5000))
                if method=="eth_getBlockByNumber":
                    n=payload["params"][0]
                    return dict(result=dict(number=n,timestamp=hex(aux.SAMPLE+int(n,16)-first)))
                if method=="eth_getLogs":
                    topic=payload["params"][0]["topics"][2]
                    return dict(result=[dict(blockNumber=hex(first),transactionHash="fixture",
                      logIndex="0x1",address=aux.USDC,topics=[aux.TRANSFER,"0x"+"0"*64,topic])])
                raise AssertionError(method)
        doc=aux.route(RPC())
        self.assertEqual(doc["first_block"],first)
        self.assertEqual(len(doc["block_timestamps"]),61)
        self.assertEqual(len(doc["attempted"]),1)
        self.assertEqual(doc["attempted"][0]["records"],0)

    def test_capture_is_not_a_seal(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"new"
            with patch.object(primary,"capture",return_value=1),patch.object(aux,"collect") as f:
                self.assertEqual(collect.collect(base),1)
                f.assert_called_once()
            state=json.loads((base/"INVENTORY.json").read_text())
            self.assertFalse(state["study_sealed"])
            self.assertEqual(state["status"]["hourly"],"review_gaps")
            with self.assertRaises((ValueError,FileExistsError)):
                collect.collect(base)

    def test_coverage_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)/"new"
            with patch.object(primary,"capture",return_value=2),patch.object(aux,"collect") as f:
                self.assertEqual(collect.collect(base),2)
                f.assert_not_called()
            self.assertEqual(json.loads((base/"INVENTORY.json").read_text())["status"]["hourly"],"blocked")

if __name__=="__main__":
    unittest.main()
