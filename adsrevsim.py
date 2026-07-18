#!/usr/bin/env python3
# ═══════════════════════════════════════════════════════════════════════════
#  Ads Revenue Recognition Simulator  (v0.1)
#  synthetic impressions → delivery validation → revenue recognition
#  → invoicing → DSP report exchange
#
#  How streaming-ads money actually flows, as a runnable pipeline.
#  Informed by building collectors reporting for Pandora Media Ads (SiriusXM).
#
#  Author : Bless Hotor  ·  https://blesshotor.github.io
#  License: MIT
#
#  Quickstart:
#      pip install pandas numpy
#      python adsrevsim.py demo
# ═══════════════════════════════════════════════════════════════════════════
import argparse
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")

DSPS = ["TradeDeskish", "DV360ish", "Amazonish"]
IVT_RATE = 0.012          # background invalid-traffic rate
VIEWABILITY = 0.97        # measurable+viewable share billed
DISCREPANCY_TOL = 0.05    # 5% industry billing discrepancy tolerance


# ═══════════════════ STAGE 0 · SYNTHGEN (scenarios planted) ════════════════
def make_universe(n_campaigns=24, months=3, seed=42):
    rng = np.random.default_rng(seed)
    periods = pd.period_range(end=pd.Period(dt.date.today(), "M") - 1,
                              periods=months, freq="M")
    ios = pd.DataFrame({
        "io_id": [f"IO{i:04d}" for i in range(1, n_campaigns + 1)],
        "advertiser": [f"Advertiser {chr(65 + i % 12)}" for i in range(n_campaigns)],
        "dsp": rng.choice(DSPS, n_campaigns, p=[.4, .35, .25]),
        "contracted_impressions": rng.integers(300_000, 4_000_000, n_campaigns),
        "cpm": np.round(rng.uniform(9, 32, n_campaigns), 2),
        "billing_source": rng.choice(["server", "dsp"], n_campaigns, p=[.7, .3]),
    })
    scenarios = {
        "under_delivery": "IO0003",   # pacing collapse → makegood
        "high_ivt": "IO0007",         # bot traffic spike → filtered
        "dsp_discrepancy": "IO0011",  # DSP counts 8% under server
        "over_delivery": "IO0015",    # over-serves → revenue capped at contract
    }

    logs = []
    for io in ios.itertuples(index=False):
        # goal pacing per month
        share = rng.dirichlet(np.ones(len(periods)) * 4)
        for p, sh in zip(periods, share):
            days = pd.date_range(p.start_time, p.end_time, freq="D")
            base = io.contracted_impressions * sh / len(days) * 1.07  # pace to slight overshoot
            for d in days:
                raw = max(0, rng.normal(base, base * 0.18))
                if io.io_id == scenarios["under_delivery"]:
                    raw *= 0.55
                if io.io_id == scenarios["over_delivery"]:
                    raw *= 1.35
                ivt = IVT_RATE * (9.0 if io.io_id == scenarios["high_ivt"] else 1.0)
                gross = int(raw)
                invalid = int(gross * min(ivt, 0.5))
                measurable = int((gross - invalid) * VIEWABILITY)
                dsp_gap = 0.98 if io.io_id != scenarios["dsp_discrepancy"] else 0.92
                logs.append(dict(io_id=io.io_id, date=d, period=str(p),
                                 gross_impressions=gross, invalid_traffic=invalid,
                                 billable_impressions=measurable,
                                 dsp_reported=int(measurable * rng.normal(dsp_gap, 0.005))))
    return ios, pd.DataFrame(logs), [str(p) for p in periods], scenarios


# ═══════════════════ STAGE 1 · DELIVERY VALIDATION ═════════════════════════
def validate_delivery(ios, logs):
    v = logs.groupby(["io_id", "period"]).agg(
        gross=("gross_impressions", "sum"),
        invalid=("invalid_traffic", "sum"),
        billable=("billable_impressions", "sum"),
        dsp_reported=("dsp_reported", "sum")).reset_index()
    v["ivt_rate"] = (v["invalid"] / v["gross"]).round(4)
    v = v.merge(ios[["io_id", "dsp", "cpm", "contracted_impressions",
                     "billing_source", "advertiser"]], on="io_id")
    v["discrepancy_pct"] = ((v["billable"] - v["dsp_reported"])
                            / v["billable"] * 100).round(2)
    return v


# ═══════════════════ STAGE 2 · REVENUE RECOGNITION (ASC 606) ═══════════════
def recognize_revenue(v):
    """Output method: recognize as impressions are delivered, capped at contract."""
    rows = []
    for io_id, g in v.sort_values("period").groupby("io_id"):
        contracted = g["contracted_impressions"].iloc[0]
        cpm = g["cpm"].iloc[0]
        cum = 0
        for r in g.itertuples(index=False):
            billable_cum = min(cum + r.billable, contracted)   # cap at contract
            recognized_units = billable_cum - cum
            capped_units = r.billable - recognized_units
            cum = billable_cum
            rows.append(dict(
                io_id=io_id, period=r.period, advertiser=r.advertiser,
                delivered=r.billable,
                recognized_impressions=recognized_units,
                capped_impressions=capped_units,
                recognized_revenue=round(recognized_units / 1000 * cpm, 2),
                capped_value=round(capped_units / 1000 * cpm, 2),
                pct_of_contract=round(billable_cum / contracted * 100, 1)))
    rev = pd.DataFrame(rows)
    # makegood liability: flights < 95% delivered at end of horizon
    final = rev.groupby("io_id").agg(pct=("pct_of_contract", "max")).reset_index()
    final = final.merge(v.groupby("io_id").first().reset_index()
                        [["io_id", "cpm", "contracted_impressions", "advertiser"]])
    final["makegood_impressions"] = np.where(
        final["pct"] < 95,
        ((95 - final["pct"]) / 100 * final["contracted_impressions"]).astype(int), 0)
    final["makegood_value"] = (final["makegood_impressions"] / 1000
                               * final["cpm"]).round(2)
    return rev, final[final["makegood_value"] > 0]


# ═══════════════════ STAGE 3 · INVOICING ═══════════════════════════════════
def build_invoices(v, rev):
    """Bill per contract terms: server counts or DSP counts as billing source."""
    m = v.merge(rev[["io_id", "period", "recognized_impressions",
                     "recognized_revenue"]], on=["io_id", "period"])
    m["billed_impressions"] = np.where(m["billing_source"] == "dsp",
                                       np.minimum(m["dsp_reported"],
                                                  m["recognized_impressions"]),
                                       m["recognized_impressions"])
    m["invoice_amount"] = (m["billed_impressions"] / 1000 * m["cpm"]).round(2)
    m["unbilled_revenue"] = (m["recognized_revenue"] - m["invoice_amount"]).round(2)
    m["invoice_id"] = ["ADV-" + r.io_id + "-" + r.period
                       for r in m.itertuples(index=False)]
    return m[["invoice_id", "io_id", "advertiser", "period", "dsp",
              "billing_source", "billed_impressions", "invoice_amount",
              "recognized_revenue", "unbilled_revenue"]]


# ═══════════════════ STAGE 4 · DSP REPORT EXCHANGE ═════════════════════════
def dsp_exchange(v, outdir):
    os.makedirs(outdir, exist_ok=True)
    disc = v[v["discrepancy_pct"].abs() > DISCREPANCY_TOL * 100].copy()
    for dsp, g in v.groupby("dsp"):
        rep = g[["io_id", "period", "billable", "dsp_reported",
                 "discrepancy_pct"]].rename(columns={"billable": "server_counted"})
        rep.to_csv(os.path.join(outdir, f"report_{dsp}.csv"), index=False)
    disc[["io_id", "dsp", "period", "billable", "dsp_reported",
          "discrepancy_pct"]].to_csv(os.path.join(outdir, "discrepancy_report.csv"),
                                     index=False)
    return disc


# ═══════════════════ CLOSE PACK (evidence) ═════════════════════════════════
CSS = """body{background:#0b0f1a;color:#e8ecf7;font-family:'Segoe UI',system-ui,sans-serif;
margin:40px auto;max-width:1020px;padding:0 20px}h1 span{color:#f5c15c}
.sub{color:#8b96b8}table{border-collapse:collapse;width:100%;margin:16px 0;font-size:13.5px}
th,td{border:1px solid #1e2947;padding:7px 11px;text-align:left}
th{background:#10162a;color:#f5c15c;text-transform:uppercase;font-size:11px;letter-spacing:1px}
tr:nth-child(even){background:#0d1322}.warn{color:#ff6b8b;font-weight:700}
.card{background:#10162a;border:1px solid #1e2947;border-radius:12px;padding:16px 22px;margin:12px 0}
h2{color:#39d3bb;font-size:1.05rem;margin-top:26px}footer{color:#8b96b8;font-size:12px;margin-top:36px}"""


def close_pack(waterfall, makegoods, disc, invoices, path):
    def table(df, cols=None):
        d = df[cols] if cols else df
        head = "".join(f"<th>{c}</th>" for c in d.columns)
        body = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>"
                       for r in d.astype(str).values)
        return f"<table><tr>{head}</tr>{body}</table>"
    html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<title>Ads Revenue Close Pack</title><style>{CSS}</style></head><body>
<h1>📺 Ads Revenue <span>Month-End Close Pack</span></h1>
<p class='sub'>Generated {dt.datetime.now():%Y-%m-%d %H:%M} · Ads Revenue Recognition
Simulator v0.1 · ASC 606 output method</p>
<h2>Revenue waterfall (per period)</h2>{table(waterfall)}
<h2>Makegood liabilities (under-delivered flights)</h2>
{table(makegoods, ['io_id','advertiser','pct','makegood_impressions','makegood_value'])
 if len(makegoods) else "<div class='card'>none</div>"}
<h2>DSP billing discrepancies (&gt;{DISCREPANCY_TOL:.0%} tolerance)</h2>
{table(disc[['io_id','dsp','period','billable','dsp_reported','discrepancy_pct']])
 if len(disc) else "<div class='card'>none</div>"}
<h2>Invoice register (top 15 by amount)</h2>
{table(invoices.sort_values('invoice_amount', ascending=False).head(15))}
<footer>github.com/blesshotor/ads-rev-sim · how streaming-ads money actually flows</footer>
</body></html>"""
    with open(path, "w") as f:
        f.write(html)


# ═══════════════════════════════ PIPELINE ══════════════════════════════════
def run(campaigns=24, months=3, seed=42):
    os.makedirs(OUT, exist_ok=True)
    print("┌──────────────────────────────────────────────────────┐")
    print("│  📺 Ads Revenue Recognition Simulator v0.1            │")
    print("└──────────────────────────────────────────────────────┘")
    print(f"[0/5] SynthGen: {campaigns} insertion orders × {months} months "
          f"(4 scenarios planted)…")
    ios, logs, periods, scenarios = make_universe(campaigns, months, seed)
    print(f"      {len(logs):,} daily delivery rows · {len(ios)} IOs · {len(DSPS)} DSPs")

    print("[1/5] Delivery validation: IVT filtering + viewability…")
    v = validate_delivery(ios, logs)
    hot = v[v["ivt_rate"] > 0.05]
    print(f"      {v['invalid'].sum():,} invalid impressions filtered "
          f"({v['invalid'].sum()/v['gross'].sum():.1%} of gross)")
    if len(hot):
        print(f"      🚨 IVT spike: {', '.join(hot['io_id'].unique())} "
              f"({hot['ivt_rate'].max():.1%} invalid traffic)")

    print("[2/5] Revenue recognition (ASC 606, output method)…")
    rev, makegoods = recognize_revenue(v)
    capped = rev[rev["capped_value"] > 0]
    print(f"      ${rev['recognized_revenue'].sum():,.0f} recognized across "
          f"{len(periods)} periods")
    if len(capped):
        top = capped.groupby("io_id")["capped_value"].sum().idxmax()
        print(f"      ⛔ ${capped['capped_value'].sum():,.0f} over-delivery NOT "
              f"recognized — capped at contract across "
              f"{capped['io_id'].nunique()} IOs (largest: {top})")
    if len(makegoods):
        print(f"      ⚠️  ${makegoods['makegood_value'].sum():,.0f} makegood "
              f"liability: {', '.join(makegoods['io_id'])}")

    print("[3/5] Invoicing per billing source (server vs DSP counts)…")
    invoices = build_invoices(v, rev)
    print(f"      {len(invoices)} invoices · ${invoices['invoice_amount'].sum():,.0f} "
          f"billed · ${invoices['unbilled_revenue'].clip(lower=0).sum():,.0f} "
          f"unbilled revenue (timing)")

    print("[4/5] DSP report exchange…")
    disc = dsp_exchange(v, os.path.join(OUT, "dsp_reports"))
    if len(disc):
        worst = disc.loc[disc["discrepancy_pct"].abs().idxmax()]
        print(f"      📤 {len(DSPS)} DSP reports written · "
              f"🚨 {disc['io_id'].nunique()} IO(s) breach {DISCREPANCY_TOL:.0%} "
              f"tolerance (worst: {worst['io_id']} @ {worst['discrepancy_pct']:.1f}%)")

    print("[5/5] Month-end close pack…")
    waterfall = rev.groupby("period").agg(
        delivered_impressions=("delivered", "sum"),
        recognized_revenue=("recognized_revenue", "sum"),
        capped_value=("capped_value", "sum")).round(0).reset_index()
    waterfall = waterfall.merge(
        invoices.groupby("period").agg(invoiced=("invoice_amount", "sum"),
                                       unbilled=("unbilled_revenue", "sum"))
        .round(0).reset_index())
    rev.to_csv(f"{OUT}/revenue_schedule.csv", index=False)
    invoices.to_csv(f"{OUT}/invoice_register.csv", index=False)
    makegoods.to_csv(f"{OUT}/makegood_liabilities.csv", index=False)
    close_pack(waterfall, makegoods, disc, invoices, f"{OUT}/close_pack.html")
    with open(f"{OUT}/run_meta.json", "w") as f:
        json.dump(dict(recognized=float(rev["recognized_revenue"].sum()),
                       invoiced=float(invoices["invoice_amount"].sum()),
                       makegood=float(makegoods["makegood_value"].sum()),
                       scenarios=scenarios), f, indent=2)

    print(f"\n  Recognized ${rev['recognized_revenue'].sum():,.0f} · "
          f"Invoiced ${invoices['invoice_amount'].sum():,.0f} · "
          f"Makegoods ${makegoods['makegood_value'].sum():,.0f}")
    print(f"  Close pack → {OUT}/close_pack.html")
    print("  3D pipeline → open pipeline3d.html (or "
          "https://blesshotor.github.io/ads-rev-sim-3d.html)")


def main():
    ap = argparse.ArgumentParser(prog="adsrevsim",
                                 description="Ads Revenue Recognition Simulator")
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("demo", help="run the simulation")
    d.add_argument("--campaigns", type=int, default=24)
    d.add_argument("--months", type=int, default=3)
    d.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.cmd == "demo":
        run(args.campaigns, args.months, args.seed)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
