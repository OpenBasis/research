from pathlib import Path
import json,sys
import capture_support as a
import capture_hourly as h
def process(base):
    p=Path(base)/'data/raw'
    def read(rel): return json.loads((p/rel).read_bytes())
    summary=dict(scope='Archive schema and timestamp checks only. Dates are evidence of the original vintage. No fresh retrieval or new strategy result.',legacy_hourly={},daily={},ancillary={})
    for coin in h.LAG:
        for asset in a.ASSETS:
            name='hyperliquid/funding_'+asset+'.json' if coin=='D1' else 'coinbase/candles1h_'+asset+'USD.json'
            rows=read(name)
            times=[h.label(coin,asset,r) for r in rows]
            a.insist(len(times)==len(set(times)),name+' duplicate timestamp')
            labels=set(times)
            obj={}
            for category,interval in [('warmup',range(h.WARM+h.LAG[coin],h.START,h.HOUR)),('original',range(h.START,h.EXTENSION,h.HOUR))]:
                obj[category+'_gap_count']=sum(t not in labels for t in interval)
            obj['first_required_label_present']=h.START in labels
            obj['final_control_label_present']=h.EXTENSION-h.HOUR in labels
            summary['legacy_hourly'][coin+'_'+asset]=obj
    for name in a.POOLS:
        doc,meta=a.rates(name,read(f'defillama/{name}.json'))
        summary['daily'][name]=meta
    for name in ['liquidity_by_coin','open_interest']:
        obj,meta=a.market_days(name,read(f'hl_stats/{name}.json'))
        summary['daily'][name]=meta
    _,meta=a.treasury((p/'fred/DTB3.csv').read_bytes())
    summary['daily']['DTB3']=meta
    summary['ancillary']['D11']=set(a.ASSETS).issubset({i['name'] for i in read('hyperliquid/meta.json')['universe']})
    for coin in a.ASSETS:
        for row in read(f'hyperliquid/candles1h_{coin}.json'):
            a.insist(row['s']==coin and row['i']=='1h' and row['t']%3600000==0, 'Invalid candle')
            a.number(row['c'])
        summary['ancillary']['D3_'+coin]='schema verified'
    return summary
if __name__=="__main__":
    print(json.dumps(process(sys.argv[1]),indent=2))
