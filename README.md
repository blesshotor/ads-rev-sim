<div align="center">

![Ads Revenue Recognition Simulator](banner.png)

# 📺 Ads Revenue Recognition Simulator
### How streaming-ads money actually flows — as a runnable pipeline

[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![ASC 606](https://img.shields.io/badge/rev_rec-ASC_606_output_method-a06bff?style=flat-square)](#)
[![3D Pipeline](https://img.shields.io/badge/interactive-3D_pipeline_map-f5c15c?style=flat-square)](https://blesshotor.github.io/ads-rev-sim-3d.html)
[![License](https://img.shields.io/badge/License-MIT-39d3bb?style=flat-square)](LICENSE)

**impressions → delivery validation → revenue recognition → invoicing → DSP report exchange**

*Built by [Bless Hotor](https://blesshotor.github.io) — informed by building collectors
reporting for Pandora Media Ads (SiriusXM Media).*

</div>

---

## 🌐 Explore the pipeline in 3D first

[![Interactive 3D pipeline](pipeline3d_preview.png)](https://blesshotor.github.io/ads-rev-sim-3d.html)

**▶ [Launch the interactive 3D pipeline map](https://blesshotor.github.io/ads-rev-sim-3d.html)** —
drag to rotate, scroll to zoom, click any node for what happens at that stage. The moving gold
pulses are the money. (Also included in this repo as [`pipeline3d.html`](pipeline3d.html) —
just open it in a browser.)

## 🚀 Run it in 60 seconds

```bash
pip install pandas numpy
python adsrevsim.py demo
```

The simulator generates 24 insertion orders across 3 DSPs with **four industry scenarios
planted** — a pacing collapse, a bot-traffic spike, an 8% DSP count discrepancy, and an
over-serving campaign — then runs the full ads-finance lifecycle:

```text
[1/5] Delivery validation: IVT filtering + viewability…
      889,213 invalid impressions filtered (1.6% of gross)
      🚨 IVT spike: IO0007 (10.8% invalid traffic)
[2/5] Revenue recognition (ASC 606, output method)…
      $996,387 recognized across 3 periods
      ⛔ $30,089 over-delivery NOT recognized — capped at contract
      ⚠️  $19,214 makegood liability: IO0003, IO0007
[3/5] Invoicing per billing source (server vs DSP counts)…
      72 invoices · $992,689 billed · $3,697 unbilled revenue (timing)
[4/5] DSP report exchange…
      📤 3 DSP reports written · 🚨 1 IO breaches 5% tolerance (worst: IO0011 @ 8.0%)
[5/5] Month-end close pack…
```

Outputs land in `outputs/`: a **revenue schedule**, **invoice register**, **makegood
liabilities**, per-DSP **report exchange files**, a **discrepancy report**, and a styled
month-end **ads close pack** ([sample](close_pack_sample.html)).

## 🧠 The five lessons the simulator teaches

1. **Delivered ≠ billable.** Invalid traffic and viewability screens sit between the ad server
   and the invoice. A bot spike quietly destroys a flight's economics.
2. **Delivery ≠ revenue.** ASC 606's output method recognizes revenue *as impressions deliver —
   never beyond contract*. Over-delivery is capped; it's delivery, not revenue.
3. **Under-delivery is a liability.** Flights below ~95% create makegoods — free future
   delivery owed to the advertiser, booked as a liability.
4. **Whose counts win is contractual.** Some IOs bill on server counts, some on DSP counts.
   The gap between recognized and billed is unbilled revenue — pure timing, fully explainable.
5. **Counts must be exchanged and reconciled.** DSP discrepancies within ~5% are industry
   normal; beyond that means investigation and credit memos. This is where ads finance
   engineers earn their keep.

## 🎛️ Options

```bash
python adsrevsim.py demo --campaigns 50 --months 6 --seed 7
```

## 🗺️ Roadmap

- **v0.2** — deferred revenue & prepaid IOs · credit memo generation · pytest suite
- **v0.3** — programmatic guaranteed vs PMP deal types · currency support
- **v0.4** — Databricks notebook edition with Delta tables + DLT expectations

## 🔗 Related work

| Project | What it is |
|---|---|
| ⚡ **[RevGuard](https://github.com/blesshotor/revguard)** | Data assurance engine — reconcile, detect, prove |
| 🛡️ **[SOX-as-Code](https://github.com/blesshotor/sox-as-code)** | ICFR controls as executable pipeline checks |

---

<div align="center">

**Bless Hotor** · [Portfolio](https://blesshotor.github.io) · [LinkedIn](https://www.linkedin.com/in/bless-hotor-bsc-cisa-069a1b29/) · [GitHub](https://github.com/blesshotor)

*MIT licensed.*

</div>
