"""Render the private review draft only from checks and registered measurements."""
import sys,json,csv,math,gzip
from pathlib import Path
import numpy as np
from build import read,save,sha,I
r=Path(sys.argv[1])/'results'
v=r/'validation'
t=r/'tables'
add=r/'checks/updated'
def rows(f):
    with open(f) as stream: return list(csv.DictReader(stream))
def md(name,body):
    (r/name).write_text(body.strip()+'\n')
def pct(n,d=2):return f'{float(n):.{d}%}'
def cash(a):return ('−' if float(a)<0 else '')+f'${abs(float(a)):,.2f}'
def grid(cols,data):
    data=list(data)
    assert all(len(q)==len(cols) for q in data),cols
    return '\n'.join('| '+' | '.join(map(str,row))+' |' for row in [cols,['---']+['---:']*(len(cols)-1)]+data)
w=read(v/'windows.json')
dc=read(t/'decomposition_2m.json')
# R2-N01. The market-rate series and the portfolio cash flows have different weights.
with gzip.open(t/'operating_ledger.csv.gz','rt',newline='') as ledger:
    negative_cash_hours=sum(float(row['funding'])<0 for row in csv.DictReader(ledger))
boot=read(t/'bootstrap_2m.json')
ref=read(t/'floor_baseline.json')
fam=read(v/'family_checks.json')
tm=read(v/'timing_seconds.json')
checks=read(v/'source_clock.json')
clock=read(v/'panel.json')
cashflows=w['full']['streams_usd']
f=w['full']; ex=w['extension']
s=f['strategy']; b=f['reserve']
o=w['archived']; ov=w['refreshed_overlap']
cashpos=w['cash_and_inventory'];first=w['first_label']
op=read(t/'ops_census_2m.json')
sets=rows(t/'capacity_base_runs.csv')
bench=rows(t/'benchmarks.csv')
p0=2_000_000
path_data=rows(add/'f7_paths.csv')
runs=rows(add/'transfer_runs.csv')
reals=rows(add/'capacity_summary.csv')
assert len(path_data)==1000 and len(reals)==9
assert s['annualized']>b['annualized'] and ex['strategy']['return']<ex['reserve']['return']
assert all(i['status']=='0' for i in path_data)
assert all(fam[i]['rows']==fam[i]['row_gates'] for i in fam)
assert all(k['anchor_caps']==k['rows'] for k in fam.values())
assert len(rows(t/'mandated_tail_violations.csv'))==0
assert math.isclose(s['ending_usd'],dc['final_nav']) and len(sets)==3
assert boot['apy_p5']>boot['floor_apy_p5']
note='**Private draft · 15 December 2026** · [Round 1 failed and Round 2 passed. Two wording corrections followed the review.](../audit/ROUND_2.md)'
full=f"The baseline earned {pct(s['annualized'])} annualized after modeled costs, compared with {pct(b['annualized'])} for leaving all capital in Aave USDC. Each starting dollar became **${s['ending_usd']/p0:.4f}** in the baseline and **${b['ending_usd']/p0:.4f}** in the reserve."
recent=f"During the {ex['hours']:,} hours added after 17 September 2026 at 14:00 UTC, the baseline gained **{pct(ex['strategy']['return'],3)}** while the reserve gained **{pct(ex['reserve']['return'],3)}**. The baseline trailed by {abs(ex['strategy_minus_reserve_return_bp']):.2f} basis points over this period. Both figures are cumulative."
prior="OpenBasis tested an earlier version of this policy before publishing Study 0. We knew its results on overlapping dates. This retrospective study repeats the fixed policy with refreshed inputs and a longer history. Study 0 described funding per dollar short. This study follows each dollar of total committed capital."
risk="Both daily depth and open interest end on 3 April 2026. Every hour of the extension uses those last observations to estimate slippage and size limits. Spot and funding were refreshed independently. The simulation cannot establish the fills or size that would have been available in the later market."
def annual():
    results=[]
    for year,base in zip(rows(t/'per_year_2m.csv'),ref['per_year'],strict=True):
        assert int(year['year'])==base['year'] and int(year['hours'])==base['hours']
        refapy=base['apy_geometric']; eq=float(year['apy_geometric'])
        results.append([year['year']+(' (partial)' if year['year'] in ('2023','2026') else ''),f"{int(year['hours']):,}",pct(eq),pct(refapy),f"{(eq-refapy)*10000:+.1f}"])
    return grid(['Year','Hours','Baseline APY','Reserve APY','Gap, bp'],results)
def describe_cash(d):
    return [d['funding'],d['aave_reserve'],d['steth_floor'],d['price_spot']+d['price_perp'],d['perp_fees'],d['spot_fees'],d['slippage'],d['gas'],d['venue_event']+d['depeg'],math.fsum(d.values())]
comps=grid(['Dollar contribution','Full study','Extension alone'],zip(['Net funding','Reserve interest','stETH accrual','Spot and perp price changes combined','Perp fees','Spot costs','Slippage','Route gas','Venue loss and USDC revaluation','**Net gain**'],map(cash,describe_cash(cashflows)),map(cash,describe_cash(ex['streams_usd']))))
paths=grid(['Series','Median','5th percentile','1st percentile'],[[label]+[pct(boot[pre+'apy_'+q]) for q in ['p50','p5','p1']] for label,pre in [('Baseline',''),('Reserve','floor_')]])
capacity=grid(['Capital','APY','Mean share of target','Annual slippage, bp','Worst drawdown','Modeled costs'],[
    [cash(z['nav0']),pct(z['apy_geometric']),pct(z['mean_deploy_frac_of_target']),f"{float(z['slippage_drag_bps_ann']):.2f}",pct(z['max_drawdown']),cash(-float(z['total_costs_usd']))] for z in sets])
active=grid(['Capital and asset','OI limits','Execution clips','Funding limits','Cash limits','Multiple limits','Ties'],[
 [f"${float(z['nav0'])/1e6:g}m · {z['asset']}"]+[f"{int(z[k]):,}" for k in ['oi_hours','execution_clip_hours','funding_hours','cash_hours','multiple_hours','any_tie_hours']] for z in reals])
scen_names={'F1':'Price gaps','F2':'Day-long ramps','F3':'Historical shock replays','F4':'Venue outages and loss','F5':'USDC or yield shocks','F8':'Transfer disruptions'}
shocks=grid(['Family','Cases','Worst trough','Liquidations','Halt events','Re-arms','Trims'],[
 [k+' · '+scen_names[k],z['rows'],pct(z['worst']),z['liquidations'],z['halt_events'],z['rearms'],f"{z['trims']:,}"] for k,z in fam.items()])
comp_names={'tbill_bey':'3-month Treasury proxy','aave_usdc':'Aave USDC','floor_composite_50steth_50zero':'Half stETH yield, half zero','susde':'sUSDe','sdai':'sDAI','steth':'stETH yield'}
comparisons=grid(['Comparison','First UTC date','Hours','Baseline APY','Comparator APY','Gap, bp'],[
    [comp_names[z['benchmark']],z['common_window_start'],f"{int(z['hours']):,}",pct(z['strategy_apy_same_window']),pct(z['benchmark_apy']),f"{float(z['strategy_edge_bps']):+.1f}"] for z in bench])
variants=grid(['Single change','APY','Worst drawdown','Liquidations'],[
    [name,pct(z['apy_geometric']),pct(z['max_drawdown']),z['liquidations']] for name,z in zip(['Original 45% target','30% target','40% target','Zero reserve yield','Doubled costs · F6'],rows(t/'sensitivities.csv'),strict=True)])
route=grid(['Seconds','p50','p95','p99'],[[name]+[f"{tm[q][k]:.3f}" for q in ['50','95','99']] for k,name in [
 ('redemption_proxy','Redemption, assumed submission plus gap'),('transfer_proxy','USDC transfer, assumed submission plus gap'),
 ('conditional_credit','Matched bridge credit'),('independent_composition','Modeled sum under independence'),
 ('v1_interpolated_sum','V1 interpolated quantile sum'),('discrete_dependence_bound','Discrete empirical upper bound')]])
regimes=grid(['Regime','Hours','Annualized conditional growth'],[[name,f"{int(z['hours']):,}",pct(z['apy_annualized'])] for name,z in zip(['Crash','Rally','Range, nonnegative funding','Range, negative funding'],rows(t/'per_regime_2m.csv'),strict=True)])
sizing=read(v/'control.json')
assert not sizing['mismatches']
total_rows=sum(z['rows'] for z in fam.values())
worst=fam['F4']
def capital(n):return cash(n).removesuffix('.00')
pos=w['last_label']
flow=ex['streams_usd']
name_run=lambda name:next(z for z in runs if z['run']==name)
normal=name_run('base_2000000'); slow=name_run('base_2000000_d2')
failed=[z for z in runs if z['scenario'].startswith('F8_failed')]
assert sum(int(z['actual_failures']) for z in failed)==30
technical=read(add/'summary.json')
assert not technical['technical_issues'] and not technical['equality']['differing_hashes']
ctrl=read(r/'checks/control/summary.json')
# Use a single observation per asset and date for the capacity subset.
import gzip
sample={}
with gzip.open(add/'capacity_hourly.csv.gz','rt') as af:
    reader=csv.DictReader(af)
    assert len(set(reader.fieldnames))==len(reader.fieldnames)
    for z in reader:
        if int(z['t'])<ov['hours']:continue
        row=sample.setdefault((z['nav0'],z['asset']),dict(rows=0,oi=0,execution_clip=0,funding=0))
        row['rows']+=1
        for key in ('oi','execution_clip','funding'):
            row[key]+=int(z[key])
assert len(sample)==2*len(sets) and all(q['rows']==ex['hours'] for q in sample.values())
save(v/'extension_limits.json',[dict(nav_usd=int(float(key[0])),asset=key[1],**q) for key,q in sorted(sample.items())])
max_fresh=max(float(z['max_fresh_lb_excess_usd']) for z in path_data)
max_stale=max(float(z['max_stale_lb_excess_usd']) for z in path_data if z['max_stale_lb_excess_usd'])
# Round 2 figures and disclosures use derived observations only.
exposure=read(v/'exposure.json')
px=exposure['price']
eth=exposure['base']
halt=exposure['f7']
down=exposure['down']
di=checks['reserve_diagnostics']
notices=checks['notice_coverage']
capture=read(I/'checks/capture.json')
control_clock=read(I/'control/data/processed/index.json')
pre=read(v/'prefix_tests.json')
fund=checks['funding']['ETH']
hourly=I/'evidence/hourly/normalized'
warm_spot=sum(row[0]+3600 < clock['window_start_s'] for row in read(hourly/'coinbase/candles1h_ETHUSD.json'))
warm_funding=sum(row['time']//3600000*3600 < clock['window_start_s'] for row in read(hourly/'hyperliquid/funding_ETH.json'))
spot_changes=capture['hourly']['D2_ETH']['policy_field_changes']
old_misses=len(spot_changes['added'])
assert spot_changes['added']==capture['hourly']['D2_BTC']['policy_field_changes']['added']
segments=capture['source_receipts']
request_n=sum(z['requests'] for z in segments.values())
success_n=sum(z['successful'] for z in segments.values())
failed_n=sum(z['failed'] for z in segments.values())
first_attempts=len((I/'checks/first-attempt/blocked_requests.jsonl').read_text().splitlines())
depth=capture['other']['liquidity_by_coin_ETH']
oi=capture['other']['open_interest_ETH']
missing_depth=checks['daily']['ETH_depth']['prior_date_missing']
missing_oi=checks['daily']['ETH_open_interest']['prior_date_missing']
early=missing_depth-missing_oi
assert early==24*depth['internal_calendar_gaps']
assert missing_depth==checks['daily']['BTC_depth']['prior_date_missing']
assert missing_oi==checks['daily']['BTC_open_interest']['prior_date_missing']
legacy=next(int(z['oi_bound_hours']) for z in sets if float(z['nav0'])==p0)
observed=next(int(z['oi_hours']) for z in reals if float(z['nav0'])==p0 and z['asset']=='either')
large=str(int(max(float(k['nav0']) for k in sets)))
clips=[sample[(large,c)]['execution_clip'] for c in ('ETH','BTC')]
oi_ext={c:sample[(str(p0),c)]['oi'] for c in ('ETH','BTC')}
gaps_old=read(I/'control/data/raw/bridge/block_gap_samples.json')['windows']
credits_old=read(I/'control/data/raw/bridge/deposit_credit_lineage_v2.json')['samples']
joined=read(I/'registry/october_joins.json')
credit_stats=capture['other']['D10']
impact=di['six_day_window']
low=di['extension_below_100k']
lag_hours=sum(z['hours'] for z in low)
assert sum(z['above_snapshot'] for z in low)==di['extension_exceedances']
threshold_grid=grid(['Strictly prior native tvlUsd','Hours below','Share of native hours'],
                    [[capital(z['threshold_usd']),f"{z['hours']:,}",pct(z['hours']/di['active_native_hours'])] for z in di['below']])
low_grid=grid(['Observed UTC','First modeled UTC','tvlUsd','Posted APY','Hours','Top-ups','Above snapshot'],
              [[z['snapshot'].replace('T',' '),z['first_applied'].replace('T',' '),capital(z['tvl_usd']),
                pct(z['apy_pct']/100),z['hours'],z['topups'],z['above_snapshot']] for z in low])
rate_note=f"""The passive comparison used the generic APY. Substituting only the base field in the same rate calculation gives {pct(di['base_only']['annualized'],4)} against {pct(di['generic']['annualized'],4)} with the generic field. The difference is {di['generic_minus_base_bp']:.2f} basis points annualized, or {cash(di['generic_minus_base_end_usd'])} in ending value. The native series includes {di['reward_snapshots']} snapshots with a reward, applied for {di['reward_hours']:,} hours. This comparison holds the clock and compounding fixed. It cannot establish how much reward a participant could collect."""
liquidity_note=f"""The first native USDC observation used on {di['cutover']['first_applied']} reported {capital(di['cutover']['tvl_usd'])} in tvlUsd. The minimum, {capital(di['minimum']['tvl_usd'])}, first applied on {di['minimum']['first_applied']}. We use the recorded tvlUsd, the source’s dollar measure of pool liquidity, as a comparison point for the size of a withdrawal. The counts below use {di['active_native_hours']:,} active native hours. Each hour uses the latest strictly earlier observation. A single observation can supply many hours.

{threshold_grid}

{low_grid}

The table lists every extension snapshot below {capital(di['below'][0]['threshold_usd'])}. The $2 million portfolio made {sum(z['topups'] for z in low)} margin requests in those {lag_hours} modeled hours. Across the entire extension, {di['extension_exceedances']} of its {di['extension_topups']} top-up requests exceeded the latest available snapshot. We compare one request at a time with the prior recorded amount. Actual balances could change between observations, and a deposit of this size could itself change the rate and available cash. These snapshots cannot establish utilization, actual settlement or the price of an immediate withdrawal.

[Native observations](validation/reserve_native_observations.csv) · [Extension top-ups](validation/reserve_extension_requests.csv) · [D6 checks](validation/source_clock.json)"""
notice_note=f"""The saved Hyperliquid feeds contain {notices['incidents']} incident records and {notices['maintenance']} scheduled maintenance notices. The sealed design retained {notices['inherited']} inherited dates for the overlap and added one Arbitrum degradation and {notices['extension_maintenance']} scheduled upgrades for the extension. The other {notices['pre_incidents_outside_list']} incident records, including {notices['major_pre_incidents']} marked major, and {notices['pre_maintenance']} earlier scheduled notices fall outside that selection. The tests cover the registered dates only.

The official API delay update records **29 July 2025, 14:10–14:47 UTC**. The update text states the interval. Its display time matches the start, while the separate started_at field differs. The inherited anchor is **30 July 2025, 12:00 UTC**, {notices['difference_hours']:g} hours later than the floored incident hour. The inherited case is a conditional stress test. It does not simulate the documented time of the incident. The 15 August 2024 network upgrade ended near the missing 13:00 UTC funding label. The timing alone cannot establish cause.

The [notice table](validation/notice_reconciliation.csv) covers only the {notices['incidents']+notices['maintenance']} Hyperliquid records. The [event register](../inputs/registry/census.json) tracks Arbitrum separately using the [third-quarter](../inputs/evidence/documents/F8_ARB_Q3.html) and [fourth-quarter](../inputs/evidence/documents/F8_ARB_Q4.html) records. It separates Arbiscan explorer alerts from the [18 November Arbitrum One degradation](../inputs/evidence/additional/ARB1_Nov18.html) included in the stress tests.

[Registered dates and first shock hours](validation/event_selection.csv) · [Official incident records](../inputs/evidence/documents/F8_HL_incidents.json) · [Maintenance notices](../inputs/evidence/documents/F8_HL_maintenance.json)"""
roll_note=f"""The resampled median of {pct(boot['apy_p50'])} exceeded historical growth of {pct(s['annualized'])} by {(boot['apy_p50']-s['annualized'])*10000:.2f} basis points. The model pairs resampled funding and returns with open interest in its original chronological order. Joins between {boot['block_hours']}-hour blocks can introduce premium jumps. Both features can affect the distribution. This comparison does not isolate how much either contributed to the gap."""
shock_note="""F1–F3 and F8 multiply each affected spot price and its perp price by the same factor. They introduce no additional widening of the relative basis. The historical premium can still move. Execution uses dated median slippage estimates, carrying the April observation where later data are missing. Actual stressed spreads could be wider."""
depeg_note="""In F5 the model posts each dollar of perp gains, losses, funding and fees as one USDC unit. It translates those flows and USDC balances into dollars at the shocked price. It compares venue units at face value with dollar margin caps and maintenance thresholds. During a depeg these conventions can alter hedge offsets and which controls bind."""
prices=grid(['Price contribution','Unhedged ETH','Matched basis','Combined','Unhedged share of loss'],
    [[label,cash(px[k]['unhedged_usd']),cash(px[k]['matched_usd']),cash(px[k]['recorded_usd']),f"{px[k]['unhedged_pct']:.2f}%"]
     for k,label in [('full','Full history'),('overlap','Refreshed overlap'),('extension','Added hours')]])
repeated=f"""All {halt['hash_matches']} halted paths matched the original state and cash-flow hashes. In {halt['with_buy_trim']} of them, ordinary purchases and mandatory risk reductions occurred in the same hour repeatedly, for {halt['buy_trim_hours'][0]} to {halt['buy_trim_hours'][1]} hours between each recorded peak and its halt. Across these intervals, including the halt, total trading fees, slippage and gas ranged from {cash(halt['cost_usd'][0])} to {cash(halt['cost_usd'][1])}. The totals cover all trades in each interval. They do not measure costs attributable solely to repeated buying and trimming."""
mechanism=f"""Staking increases the ETH balance without an additional short. Paired trades change both legs by equal units, leaving this mismatch in place. If short exposure drops below the 40% lower band, the policy can buy toward its target. The separate loss test adds marked venue equity, absolute dollar mismatches and half the short notional. If that sum exceeds 40% of equity, the model cuts exposure again. Trading costs can then accumulate until the drawdown rule halts the portfolio.

Unhedged ETH exceeded 5% of equity at some point before the halt in {halt['crossed']} paths. In {halt['below_at_last']} paths it was below 5% just before the halt. Five percent is an illustration of the remaining room when margin is 15% and half the short notional is 20%. The actual test uses the observed balances and both asset mismatches. The halt itself requires an 8% drawdown."""

md('PUBLICATION.md',f"""# Study 1 · The basis trade baseline

{note}

## What we tested

What did a dollar earn after paying for both sides of the trade, holding margin and keeping a reserve? The model buys ETH and BTC and opens matching short perpetuals. Staking then adds ETH units without increasing the short. Uncommitted USDC earns the modeled Aave rate. We compare this portfolio with putting the whole dollar in Aave.

{prior}

## What we expected

The earlier test suggested that the baseline could beat the reserve after costs, both in the full simulation and at the fifth percentile of the resampled paths. Neither test set a target percentage.

## What we found

{full} The simulation starts with $2 million and covers 23 June 2023 through 14 December 2026 UTC.

![Modeled growth per dollar](figures/one-dollar.png)

{recent}

During those hours the strategy earned {cash(flow['funding'])} in net funding. As ETH fell from {cash(eth['split_spot_usd'])} to {cash(eth['end_spot_usd'])}, the extra ETH earned through staking lost **{cash(-px['extension']['unhedged_usd'])}** in value. It had no matching short. Changes in the price gap on the matched positions cost another {cash(-px['extension']['matched_usd'])}. Together, those moves cost {cash(-px['extension']['recorded_usd'])}, allowing for rounding. After all income and costs, the strategy gained {cash(ex['strategy']['gain_usd'])}.

![Cumulative performance during the extension](figures/extension.png)

The baseline completed the historical run without a halt. In {halt['halts']} of {halt['paths']:,} resampled histories the strategy hit the 8% drawdown rule. All {halt['with_buy_trim']} showed a costly pattern before the halt. As unmatched ETH accumulated, the strategy repeatedly bought toward its target and cut exposure again within the same hour to meet the risk limit. A separate venue-outage test lost {pct(abs(worst['worst']))} from its starting balance. A halt cannot cap losses at 8%.

## What it means for the design

The fixed policy cleared its two historical economic comparisons. The recent shortfall makes the full-period average a poor guide to the latest market. The strategy also trailed sUSDe on their shared dates. Neither comparison establishes a live advantage.

{risk}

The simulation also assumes that the reserve can supply cash when needed. In the added period, the $2 million portfolio requested {di['extension_topups']} top-ups. Of these, {di['extension_exceedances']} exceeded the latest reported pool liquidity snapshot. We cannot tell whether those withdrawals would have settled on time.

This is a historical simulation with open positions marked at the end. [Full study](REPORT.md) · [Study design](../DESIGN.md) · [Source checks](DATA_APPENDIX.md) · [Model assumptions](ASSUMPTIONS.md) · [Reproduction](../README.md) · [Review history](../audit/ROUND_2.md)
""")
md('REPORT.md',f"""# Study 1 · What a committed dollar earned

{note}

{full} {recent}

The economic tests compare the fixed policy with the reserve. They cannot establish whether an investor could have traded at the modeled prices. [Round 1](../audit/RESPONSE.md) identified problems with price attribution, event records and reserve assumptions. This revision addresses the evidence while retaining the original trading decisions.

![Full-window growth of both portfolios](figures/one-dollar.png)

## From funding to total capital

{prior} The [sealed design](../DESIGN.md) fixes the inherited rules and identifies differences between the old description and execution. All three original investment sizes are included.

We start in USDC. As the model buys spot exposure it shorts a matching quantity of perpetuals. The short target is 45% of total marked equity, split equally between ETH and BTC. Capacity, price moves and the margin rule change the achieved exposure. The remaining capital supports margin and reserve holdings. The model credits extra ETH units at the stETH rate and leaves them unhedged. BTC units earn no yield. The reserve comparator holds no hedge. The [operating ledger](tables/operating_ledger.csv.gz) records every hour.

| Measure | Baseline | All capital in reserve |
| --- | ---: | ---: |
| Initial balance | $2,000,000 | $2,000,000 |
| Ending marked equity | {cash(s['ending_usd'])} | {cash(b['ending_usd'])} |
| Cumulative gain | {pct(s['return'])} | {pct(b['return'])} |
| Geometric annualized return | {pct(s['annualized'])} | {pct(b['annualized'])} |
| Resampled fifth percentile | {pct(boot['apy_p5'])} | {pct(boot['floor_apy_p5'])} |

Annualized baseline growth exceeded the reserve by {ref['strategy_minus_floor_full_window_bps']:.2f} basis points. The end balances differ by {cash(f['ending_difference_usd'])}. In the base run the largest peak-to-trough drawdown was {pct(abs(dc['max_drawdown']),3)}. The base path recorded {op['halts']} halts, {op['liquidations']} liquidations, {op['trims']:,} trims and {op['topups']:,} top-ups.

At the final mark the model held {cash(cashpos['wallet_eth_value'])} in ETH exposure and {cash(cashpos['wallet_btc_value'])} in BTC, with {cash(cashpos['venue_equity'])} in venue equity, {cash(cashpos['reserve'])} in the reserve and {cash(cashpos['in_flight'])} in transit. The open shorts had notionals of {cash(cashpos['eth_short_notional'])} and {cash(cashpos['btc_short_notional'])} respectively. Short notionals measure exposure and do not increase marked assets. No terminal unwind costs are charged.

## The new months earned less than the reserve

![Growth since the original final mark](figures/extension.png)

At the 17 September 2026 14:00 UTC split, the refreshed strategy held {cash(ex['strategy']['start_usd'])} and the reserve account held {cash(ex['reserve']['start_usd'])}. The books kept their positions. Subsequent gains were {cash(ex['strategy']['gain_usd'])} and {cash(ex['reserve']['gain_usd'])}. Each percentage uses its own starting balance.

{comps}

The spot price leg lost {cash(-flow['price_spot'])} in the added hours and the short price leg gained {cash(flow['price_perp'])}. Their combined change absorbed {pct(-(flow['price_spot']+flow['price_perp'])/flow['funding'],1)} of net funding. Over the full study, the portfolio received {cash(dc['funding_received_usd'])} in funding and paid {cash(-dc['funding_paid_usd'])}. The [portfolio ledger](tables/operating_ledger.csv.gz) shows net funding payments in {negative_cash_hours:,} hours. The equally weighted average of the ETH and BTC funding rates was negative in {dc['negative_funding_hours']:,} hours. The two counts differ because the dollar value of each short can move away from half the total. Amounts above are arithmetic contributions with rounding. See [dollar decomposition](tables/decomposition_2m.json) and [window reconciliation](validation/windows.json).

### Which price moves mattered

{prices}

The staking income entry values new ETH units at the previous spot price. We then multiply the unmatched ETH units, including that hour’s accrual, by the change in ETH spot. For the matched units of each asset, we multiply the previous short quantity by the change in spot less the change in the perp price. BTC units matched throughout. The components reconcile to the recorded price entries for all {px['full']['transitions']:,} transitions. The largest hourly difference was {px['full']['max_error_usd']:.2e} dollars. Independent rounding can leave a one-cent difference.

Unhedged ETH rose from {eth['split_units']:.4f} units at the split to {eth['end_units']:.4f} at the end. ETH spot fell from {cash(eth['split_spot_usd'])} to {cash(eth['end_spot_usd'])}. That accounts for {px['extension']['unhedged_pct']:.2f}% of the combined extension price loss. At {eth['peak_utc']} the extra units reached their highest dollar value of {cash(eth['peak_usd'])}. Valuing the two legs at their respective marks instead gives an ETH dollar mismatch of {cash(eth['eth_mismatch_at_peak_usd'])} at that time. The risk test uses the latter measure and the BTC mismatch.

The base path recorded {eth['trim_hours']:,} hours of paired risk reductions, including {eth['extension_trim_hours']} in the added segment. The total short notional reduced was {cash(eth['paired_trim_usd'])}. Unhedged ETH ranged from {eth['trim_min_pct']:.2f}% to {eth['trim_max_pct']:.2f}% of end-of-hour equity on those dates. The count of base hours with both an ordinary purchase and a paired risk reduction was {eth['buy_trim_hours']}. [Hourly attribution and risk checks](validation/exposure_hourly.csv.gz) · [Summary](validation/exposure.json).

### Could the reserve support the model?

{rate_note}

{liquidity_note}

From 16 through 21 November 2026 UTC, the passive account earned {cash(impact['comparator_interest'])} in {impact['hours']} hours, or {pct(impact['share_of_extension'],1)} of its extension gain. This retrospective window checks a question raised in Round 1. It is part of the continuous account history.

### Annualized results by calendar period

{annual()}

The 2023 period begins on 23 June. The 2026 period ends on 14 December. The partial-year figures are annualized, so they differ from the actual gain over each period. The 2026 figure includes the weaker extension.

### How the same policy behaved in different markets

{regimes}

The trailing 720-hour basket return below −15% defines a crash and above +15% defines a rally. For the other hours the sign of mean funding across the two assets over at most 168 observations divides the range. These annualized figures compound disjoint sets of hours. The portfolio never switches strategy by regime.

## Reproducing V1 and isolating revisions

The new environment reproduced {sizing['original_files']} of {sizing['original_files']} archived artifacts byte for byte. Original annualized growth was {pct(o['strategy']['annualized'],5)} through the split. Rerunning that same interval with the new vintage gave {pct(ov['strategy']['annualized'],5)}. The change in ending strategy equity was {cash(w['change_in_overlap_usd']['strategy'])}. The full-period change is driven by the added calendar, with a much smaller contribution from revised inputs.

The first equity difference occurs at {read(v/'vintage_fields.json')['nav']['first']}. The refreshed feed supplies {old_misses} previously absent USD closes per asset. The final overlap label also uses revised stETH and Aave observations because a September intraday record is missing from each new series. Restoring the original panel entries reproduces all V1 balances, counters, postings and terminal states. The [input comparison](validation/vintage_fields.json), [hourly comparison](validation/vintage_hourly.csv.gz) and [truncation tests](validation/prefix_tests.json) expose the differences and timing checks.

## Capital and execution

{capacity}

The model paid 4.5 basis points on perp execution, 10 basis points on spot, dated slippage and $1.50 per route operation. The mean deployment ratio compares short notional to the 45% target using V1's capped reporting ratio. Slippage is annualized against mean marked equity. The following counts are measured at the decision branches, separately from the older approximation in [base runs](tables/capacity_base_runs.csv).

{active}

Counts can overlap. “either” is the union across assets, and the per-asset rows expose simultaneous limits. The open-interest test compares desired exposure with the 1% cap before later limits. Ordinary clips are capped at $100,000 per asset per hour. Funding room and cash can restrict increases. A later risk trim can still reduce the position. [Hourly constraint trace](checks/updated/capacity_hourly.csv.gz) · [Constraint counts](checks/updated/capacity_summary.csv).

At $2 million the instrumented code shows {observed:,} hours in which at least one asset's planned exposure exceeded its open-interest limit. V1's aggregate approximation counts {legacy:,} hours. Those quantities use different definitions. Deployment and annualized growth fall across the tested sizes. Under the carried values, open interest constrained ETH in {oi_ext['ETH']} added hours and BTC in {oi_ext['BTC']}. At {capital(int(large))}, the ordinary execution clip constrained ETH in {clips[0]} added hours and BTC in {clips[1]}. See [limits in the extension](validation/extension_limits.json). There is no measured live capacity breakpoint. {risk}

## Resampling and alternative returns

{paths}

The baseline's fifth percentile exceeded the reserve's fifth percentile by {ref['strategy_minus_floor_bootstrap_p5_bps']:.2f} bp. The fifth percentile of the paired differences was {boot['excess_p5']*10000:.2f} bp. Subtracting separate quantiles and taking a quantile of pairwise differences answer different questions.

In {int(round(boot['beats_floor_share']*boot['paths'])):,} of {boot['paths']:,} paired paths the baseline finished ahead. {boot['paths_with_halt']} paths triggered a halt and {boot['paths_with_liquidation']} had a liquidation. This sample frequency cannot forecast the chance of beating the reserve. [Draws and path checks](checks/updated/f7_paths.csv).

{roll_note}

### Repeated trading before the simulated halts

{mechanism}

{repeated}

In {halt['with_buy_trim_below']} halted paths, at least one same-hour purchase and trim occurred at an end-of-hour unhedged share below 5% during the drawdown interval. Conversely, {halt['over_five_without_paired_trim']} paths had at least one hour above 5% without a paired trim. The 5% observation alone cannot identify a trigger. The actual decision drawdowns ranged from {halt['decision_drawdown_pct'][0]:.4f}% to {halt['decision_drawdown_pct'][1]:.4f}%. The close after exiting can show a different loss. Among the ten lowest-return paths, {halt['bottom_10_halts']} halted. Among the fifty lowest, {halt['bottom_50_halts']} halted. Isolating the effect of this sequence would require a separate test. [Path evidence](validation/exposure_halts.csv) · [Trace method](../code/checks/exposure.py).

### Matched comparisons

{comparisons}

The model trails sUSDe over their shared history. The comparators cover different risks, maturities and access constraints. All rows end at 23:00 UTC on 14 December 2026. A positive gap favors the baseline. The Treasury proxy rolls a modeled 91-day discount return. The stETH rows describe unit growth and exclude changes in ETH price. [Exact windows](validation/source_clock.json).

### Sensitivities

{variants}

Only the listed input changes were run. Removing reserve yield leaves the ETH accrual intact. The double-cost test is F6 and is counted once.

## What failed under stress

{shocks}

The {total_rows} rows above are conditional scenarios. Trough change is measured from the immediately preceding account state. The largest loss came from a 30-day venue outage with zero recovery. It reached {pct(abs(worst['worst']))} below the anchor. All outage cases halted. The re-arm counter can resume after the specified fresh observations. A modeled re-arm during a permanent outage does not restore a failed venue.

All reported scenario horizons fit. The {len(read(t/'stress_anchors.json'))} selected states include the median, three lows and historical extremes. There were {sum(q['shifts'] for q in fam.values())} shifts. All F1–F3 cases avoided liquidation. The smallest F4 gap between loss and the actual anchor bound was {100*fam['F4']['smallest_bound_slack']:.2f} percentage points. The largest F5 amplification above proportional exposure was {100*fam['F5']['highest_depeg_amplification']:.3f} percentage points against a one-point limit. A combined depeg and yield shutdown remains untested. F6 and F7 are full-window analyses reported separately. See [anchor states](validation/anchor_states.csv), [stress rows](tables/stress_battery.csv) and [family checks](validation/family_checks.json).

{shock_note}

The {down['F1']['runs']} downward F1 cases include {down['F1']['eth_overlay_runs']} that shock ETH. In these ETH cases the unhedged price contribution ranged from {cash(down['F1']['eth_overlay_event_unhedged_usd'][0])} to {cash(down['F1']['eth_overlay_event_unhedged_usd'][1])} in the event hour. The other downward F1 cases shock BTC alone and retain underlying ETH moves. In {down['F3']['event_negative']} of {down['F3']['runs']} downward F3 replays, the unmatched ETH contribution was negative over the event, ranging from {cash(down['F3']['event_unhedged_usd'][0])} to {cash(down['F3']['event_unhedged_usd'][1])}. These are components of the recorded scenarios, including underlying price changes. Over each full test, the loss limit triggered a trim in {down['F1']['trim_runs']} of the F1 cases and {down['F3']['trim_runs']} of the F3 cases. [Every downward case](validation/exposure_down.csv).

{depeg_note}

### How quickly margin could arrive

{route}

Only the credit interval has a matched on-chain start and a ledger endpoint. The submission allowance is five seconds for each of the first two legs. The model uses individual block intervals as proxies for their inclusion times. The independent sum convolves these empirical distributions.

V1 uses linear interpolation even in the dependence calculation. For a finite empirical distribution that can put the claimed upper bound below its required order statistic. The additional check uses the first observation reaching each required cumulative probability. At p99 the discrete sum is {tm['99']['discrete_dependence_bound']:.3f} seconds against V1's {tm['99']['v1_interpolated_sum']:.3f}. Both are conditional on the proxies and the observed sample. Neither can guarantee a live waiting time. The same-hour and two-hour modeling rules are unchanged.

The normal $2 million path recorded {int(normal['requests']):,} requests. With a fixed two-hour delay, the separate route check recorded {int(slow['requests']):,} requests, {int(slow['capped_landings']):,} capped landings and {int(slow['overflows'])} overflows. Across failure scenarios, {sum(int(z['actual_failures']) for z in failed)} actual attempts failed. Failed transfers refund at the attempted landing and still consume gas. Across those distinct stress runs the refunds totaled {cash(sum(float(z['failed_refunds_usdc']) for z in failed))}. The model recorded {sum(int(z['retries_same_hour_as_failure']) for z in failed)} same-hour resubmissions. Reserve funds are fungible, so actual reuse is uncertain. Separately, {sum(int(z['overflows']) for z in runs)} attempted queue entries overflowed in the eight-hour stress runs and refunded {cash(sum(float(z['overflow_refunds_usdc']) for z in runs))} immediately. These sums aggregate independent cases and are not losses on one portfolio. [Per-run reconciliation](checks/updated/transfer_runs.csv) · [Event records](checks/updated/transfer_events.csv.gz).

### What the event tests cover

{notice_note}

Of the {notices['registered']} registered dates, {notices['eligible']} qualified for both delay scenarios. The 12 December notice left {notices['last_hours']} hours after its anchor. Scheduled or degraded service does not establish an individual credit failure. The shock starts in the next modeled hour.

## Conclusion and review status

The policy cleared the two predeclared economic comparisons for these inputs. The added period underperformed the reserve, and the outage stress exceeded the drawdown trigger. The known data gaps and unchanged assumptions limit claims about trading today. No protocol comparison or live performance claim follows.

Round 1 ended in FAIL. The [first response](../audit/RESPONSE.md) addresses all seven findings. [Round 2](../audit/ROUND_2.md) passed all nine criteria on `66b4549`. The two later clarifications concern funding counts and the scope of the reserve and notice records. The [source appendix](DATA_APPENDIX.md), [assumption register](ASSUMPTIONS.md), [claim index](CLAIMS.md) and [run instructions](../README.md) give the evidence for review.
""")
def daily():
    return grid(['Asset','Matched hourly closes','Signed hourly mean, bp','Hourly RMSE, bp','Largest absolute error, bp','Daily mids','Daily RMSE, bp','Largest absolute error, bp'],
       [[coin,p['n_overlap'],f"{p['mean_bps']:+.2f}",f"{p['rmse_bps']:.2f}",f"{p['max_abs_bps']:.2f}",m['n'],f"{m['rmse_bp']:.2f}",f"{m['max_abs_bp']:.2f}"] for coin in ('ETH','BTC') for p,m in [(clock['perp_reconstruction_validation'][coin],checks['daily'][coin+'_mid'])]])
def rate_history():
    return grid(['Input','Generic APY differs from base, snapshots','Nonzero reward snapshots','Available age over 24h, hours'],
            [[k,q['generic_differs_from_base'],q['nonzero_reward_snapshots'],q['available_age_over_24h']] for k,q in checks['yields'].items()])
md('DATA_APPENDIX.md',f"""# Sources and coverage

{note}

All dates use UTC. See the [request registry](../inputs/registry/sources.json), [capture manifest](../inputs/inputs.json), [overlap and missing dates](../inputs/checks/capture.json) and [full timing checks](validation/source_clock.json). The {len(segments)} main December 15 collection logs contain {success_n} responses and {failed_n} Treasury timeouts. The {first_attempts} earlier unsuccessful attempts have a [separate log](../inputs/checks/first-attempt/blocked_requests.jsonl). The [18 November incident receipt](../inputs/evidence/additional/requests.jsonl) is additional to those {request_n} requests. Raw source bytes include records beyond the cutoff where a vendor supplies its current history. Only cropped or correctly lagged records enter calculations.

### Hourly settlement and price data

D1 supplies {fund['payment_count']:,} ETH and {checks['funding']['BTC']['payment_count']:,} BTC funding records for {clock['T_hours']:,} labels. Funding is absent on 2 July 2023 at 20:00, 23 August 2023 at 20:00 and 15 August 2024 at 13:00 for both. The modeled cash flow is zero on missing hours and the premium carries. The first stale observation blocks ordinary choices. No funding gap lasts two consecutive hours. Settlement times lag the floored hour by up to {checks['funding']['ETH']['max_jitter_ms']/1000:.3f} seconds. {fund['over_minute']} records per asset lag by more than a minute. Subhour execution remains unknown. Study 0 uses the compensated interval, one hour earlier than the V1 settlement label.

D2 supplies the preceding Coinbase USD close for every in-study label. The historical control lacked 25 October 2025 at 17:00–21:00 and 8 May 2026 at 03:00–07:00. The revised ETH volume left the close unchanged. From May 12, 2023, each asset has {warm_funding:,} pre-entry funding records and {warm_spot:,} pre-entry closes. Funding switched from eight-hour to hourly observations on June 8. The expanding funding classifier begins at entry.

### Price proxy and venue capacity

V1 approximates the venue price with USD spot times one plus the reported premium. D3 validation uses the closing price of each matched prior hour and excludes stale rows. D4 compares the mean of 24 hourly proxy marks to the reported daily mid on the candle-start date. Require complete, fresh UTC dates. Errors equal modeled price divided by reference price, less one, in basis points. Daily aggregation conventions may differ.

{daily()}

The negative hourly means show that the modeled marks were lower on average over the matched sample. The comparison alone cannot isolate the cause. The largest daily deviations occur on {checks['daily']['ETH_mid']['worst_day']} for ETH and {checks['daily']['BTC_mid']['worst_day']} for BTC. [ETH details](validation/daily_mid_ETH.csv) and [BTC details](validation/daily_mid_BTC.csv). D3 covers only the last part of the window. Neither series validates the earlier mark or any actual liquidation level.

D4 has {depth['dates']:,} depth dates and D5 has {oi['dates']:,} USD open-interest dates per asset. Both stop on 3 April 2026. A dated row first applies the following midnight. For {clock['depth_oi_stale_hours']:,} hours the original flag indicates more than 48 hours since the final timestamp. The prior day is absent for {missing_oi:,} open-interest hours including the hour exactly on that boundary, and {missing_depth:,} depth hours including {early:,} hours from {depth['internal_calendar_gaps']} earlier missing dates. The groups overlap. The original control similarly flags {control_clock['depth_oi_stale_hours']:,} hours. Slippage fields used for execution agree on shared dates. The reason these feeds stopped is unverified. No delisted series was padded with zero.

### Reserve and benchmark rates

D6, D7 and D9 use the last non-null DefiLlama generic APY snapshot strictly before each label. The following counts describe available observations across their captured histories. Age counts use the study clock irrespective of whether the source was active. USDC.e is used only until native USDC first becomes eligible on 29 June 2023 at 00:00. The inactive USDC.e history is included for inspection.

{rate_history()}

The model converts the generic annual percentage yield to an hourly rate using 8,760 hours per year. Study 0 used simple base APR with a limited observation age. Incentives, availability and whether returns compound this way remain unverified. USDC.e and native USDC switch at face value without a conversion cost. The reserve comparison includes {first['passive_accrual_intervals']:,} credits. Its first credit is {cash(first['reserve_first_interest'])}. The strategy has {first['strategy_accrual_intervals']:,} accrual intervals with an initial equity change of {cash(first['strategy_first_change'])}.

{rate_note}

{liquidity_note}

D8 uses FRED DTB3. A fractional 360-day discount d gives a 91-day holding-period return of 91d / (360 − 91d), compounded over 91 × 24 hours. Nonobservations are skipped, with a one-calendar-day lag. December 11 is the last used date. The legacy table calls the row tbill_bey. The calculation uses holding-period growth. None of the comparison series includes investor-specific access costs or taxes.

### Transfer, event and rule evidence

D10 keeps the supplied {len(credits_old)} historical deposit links and {sum(len(z['consecutive_gaps_s']) for z in gaps_old)} consecutive block gaps across {len(gaps_old)} windows, ending {gaps_old[-1]['window']}. All historical credit identifiers match distinct transaction hashes. This check uses the inherited data. It cannot verify the completeness of older attempts. The original sweep concerns the sampled contract starting December 2, 2023. It cannot describe the service of another contract.

The October 15 extension took the final Arbitrum block at or before 00:00 and the next 3,000 blocks. All {len(joined["samples"])} matching transfer logs had unique credits with identical transaction hashes and amounts. The [join file](../inputs/registry/october_joins.json) and [request log](../inputs/evidence/route/requests.jsonl) preserve the matches and {credit_stats["queried"]} ledger queries. Add {len(joined["block_stamps"])-1} gaps from consecutive timestamps with one-second granularity. These observations can miss slow or unmatched deposits. The sample has no measured Aave redemption-submission delay.

[Incident register](../inputs/registry/census.json) and [eligibility](validation/event_selection.csv) preserve event types, the floor-hour anchors, and the next modeled shock hour. Arbitrum's [November 18 notice](https://status.arbitrum.io/cmwmb4jwp01yx13ntullyvg70) records degraded performance. Arbiscan-only alerts are excluded. [Hyperliquid notices](../inputs/evidence/documents/F8_HL_maintenance.json) describe maintenance. Neither page is a complete trade or credit history.

{notice_note}

The [full source clock](validation/source_clock.json) separates reported feed timestamps from when the model used them. The 12 December notice leaves {notices['last_hours']} hours, outside the registered horizon rule. No source entry was used to add a new scenario during this review.

D11 uses [venue metadata](../inputs/evidence/route/normalized/hyperliquid/meta.json) and [public rules captured at retrieval](../inputs/evidence/documents/). Initial maximum leverage in the lowest notional tier was 25× ETH and 40× BTC in the snapshot. V1 uses 2% maintenance on both instruments and a fixed 4.5 bp taker fee. The formulas simplify actual tiering, oracle behavior and account terms. No continuous historical fee verification is claimed.
""")
md('ASSUMPTIONS.md',f"""# What the simulation assumes

{note}

| Choice | Effect on interpretation |
| --- | --- |
| Long spot and short perps | Each ordinary paired purchase matches units. Staking subsequently adds ETH without increasing the short. Falling ETH can therefore produce an unhedged loss even when the matched basis changes little. |
| Reserve and collateral | USDC is modeled at par except in specified shocks. Redemptions depend on liquidity that is not established by the posted rate. |
| Valuation | A single exchange close stands in for spot. A reconstructed mark stands in for the perp. There is no intrahour path. |
| Execution | Entry and rebalancing incur fees. Risk reductions can exceed normal clips. Depth nodes use historical interpolation or extrapolation. April depth and size assumptions persist throughout the added period. |
| Capital | NAV includes pending transfers at the applicable USDC mark. The 15% cap controls posted capital. Marked venue equity may exceed it. The 40% loss measure is a policy test on fresh states, without a guarantee of capital preservation. |
| Withdrawals and credits | Inclusion uses block intervals as proxies. Observed bridge times condition on matched deposits. Same-hour and delayed settlement are assumptions. Refunds do not reverse gas. |
| Stale data | A missing hourly spot or funding observation blocks ordinary choices. Daily capacity staleness has a separate flag and cannot block the policy. |
| Stress | Finite scenarios use actual cloned states. The 168-hour short cases include the event. The venue freezes after the first outage mark. Re-arming requires 168 fresh observations with pauses. No combined depeg-and-zero-floor scenario was run. |
| Returns | Annualization uses 8,760 hours and includes the initial label. Closing NAV marks open inventory without exit trades. Partial years and resampled paths do not predict future returns. |

## Exposure, stress and timing

{mechanism}

{repeated} See [the halted paths](validation/exposure_halts.csv).

{shock_note}

{depeg_note}

{roll_note}

The [inherited route calculation](tables/route_latency.json) retains the interpolated sum of {tm['99']['v1_interpolated_sum']:.3f} seconds at p99. For a finite empirical bound use the [discrete calculation](validation/timing_seconds.json) of {tm['99']['discrete_dependence_bound']:.3f} seconds. Both depend on sampling and submission assumptions. Neither guarantees live timing.

## Selected verification results

The [control](validation/control.json) rebuilt the original manifest exactly with the same locked package versions on a different CPython distribution. [Instrumented control](checks/control/summary.json) and [instrumented refresh](checks/updated/summary.json) compare decision traces with the untouched engine. They include a synthetic overflow case. The refresh compared {technical['equality']['runs_including_fixture']:,} pairs, with {technical['equality']['differing_hashes']} different trajectory hashes. Maximum absolute balance reconciliation error was {technical['equality']['max_ledger_error_usd']:.3e} USD. On resampled paths the maximum fresh-state excess over the loss limit was {max_fresh:.6f} USD, inside the one-cent reporting tolerance. The largest signed excess on stale rows was {max_stale:.2f} USD. A negative value indicates headroom. Maximum principal error was {technical['equality']['max_principal_error_usd']:.3e} USD.

[Raw truncations](validation/prefix_tests.json) cut the history at {', '.join(format(q['hours'],',') for q in pre)} labels. Each rebuild physically shortens the source series including registry-loaded yields. The panel, regimes, benchmark clocks, state and earnings must match the prefix of the longer run.

[Historical rule file](method/rules.json) preserves the legacy descriptions, including shorthand. The [director's implementation decisions](../inputs/protocol/DECISIONS.md) and [sealed design](../DESIGN.md) state the literal margin coefficient, mismatch formula, timing and test coverage. Only the reporting metadata in the copied [driver](method/run_all.py) changed. The [review record](../audit/ROUND_2.md) distinguishes the reviewed version from the later wording changes.
""")
md('CLAIMS.md',"""# Evidence by review criterion

Use [the sealed tests](../DESIGN.md) and examine the actual submission. All links point inside this private repository.

| Test | Inspection path |
| --- | --- |
| S1 · Data | [Registry](../inputs/registry/sources.json), [pinned bytes](../inputs/inputs.json), [clock checks](validation/source_clock.json), [vintage changes](validation/vintage_fields.json), [coverage](DATA_APPENDIX.md), [native observations](validation/reserve_native_observations.csv), [top-ups](validation/reserve_extension_requests.csv) |
| S2 · Mechanics | [Operating ledger](tables/operating_ledger.csv.gz), [accounting](../inputs/control/study/engine/accounting.py), [truncations](validation/prefix_tests.json), [bit comparisons](checks/updated/equality.csv), [snapshot inventory](validation/windows.json) |
| S3 · Transfers | [Source links](../inputs/registry/october_joins.json), [timing](validation/timing_seconds.json), [legacy estimator](tables/route_latency.json), [attempts](checks/updated/transfer_events.csv.gz), [refunds](checks/updated/transfer_runs.csv) |
| S4 · Stress | [Catalog](../inputs/control/study/engine/scenarios.py), [extremes](validation/extreme_dates.csv), [case register](tables/stress_battery.csv), [violations](tables/mandated_tail_violations.csv), [events](validation/event_selection.csv), [Hyperliquid notices](validation/notice_reconciliation.csv), [Arbitrum records](../inputs/registry/census.json), [down shocks](validation/exposure_down.csv) |
| S5 · Economics | [Balances](validation/windows.json), [components](tables/decomposition_2m.json), [years](tables/per_year_2m.csv), [regimes](tables/per_regime_2m.csv), [reserve](tables/floor_baseline.json), [paths](checks/updated/f7_paths.csv), [draws](checks/updated/f7_block_starts.csv), [price split](validation/exposure.json), [hourly trace](validation/exposure_hourly.csv.gz), [halts](validation/exposure_halts.csv) |
| S6 · Capacity | [Base grid](tables/capacity_base_runs.csv), [actual decisions](checks/updated/capacity_summary.csv), [hourly trace](checks/updated/capacity_hourly.csv.gz), [field definitions](checks/updated/observation_map.json) |
| S7 · Comparisons | [Signed gaps](tables/benchmarks.csv), [exact support](validation/source_clock.json) |
| S8 · Sensitivities | [Variants](tables/sensitivities.csv), [F6 scope](../DESIGN.md) |
| S9 · Reproduction | [Root seal](../SEAL.md), [instructions](../README.md), [environment](../inputs/checks/environment.json), [result hashes](../result_hashes.json), [control](validation/control.json), [review draft](PUBLICATION.md), [first response](../audit/RESPONSE.md), [second verdict and corrections](../audit/ROUND_2.md), [revision checks](validation/revision.json) |

The two graphs come from [figures.py](../code/figures.py) and the two hourly NAV series. The [builder's checks](../code/checks/supplementary.py) instrument a copy in memory. All source and output files remain available for separate review.

The [exposure replay](../code/checks/exposure.py) observes the existing paths. The [source checks](../code/checks/sources.py) reconcile the two feeds and compare reserve fields. The [revision test](../code/checks/revision.py) rejects changes to original trading evidence.
""")
