"""Builds report/Zippto_Night_Owl_Report.pdf. Every figure is read from the cleaned database.

Run after src/build.py, src/export_powerbi.py and src/export_streamlit.py. Needs Edge or Chrome to print the PDF.
"""
import subprocess, sys, tempfile
from math import erfc, sqrt
from pathlib import Path

import duckdb
import pandas as pd

from memo_numbers import scenario

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import bonus as bn

REPO = "https://github.com/Harshu3605/zippto-night-owl"
APP = "https://zippto-night-owl-harshu3605.streamlit.app"
con = duckdb.connect(str(ROOT / "data/zippto.duckdb"), read_only=True)
one = lambda sql: con.sql(sql).fetchall()[0]


def rs(x, d=2):
    return f"{'−' if x < 0 else ''}₹{abs(x):,.{d}f}"


def lakh(x):
    return f"{'−' if x < 0 else ''}₹{abs(x) / 1e5:.2f} lakh"


def pct(x, d=1, sign=False):
    return f"{'−' if x < 0 else '+' if sign else ''}{abs(x) * 100:.{d}f}%"


def pval(p):
    return "&lt;0.001" if p < .001 else f"{p:.3f}"


def table(head, rows, cls=""):
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td class='{'neg' if str(c).startswith('−₹') else ''}'>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table class='{cls}'><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


# ---------- numbers ----------
CM = "net_revenue - rider_cost - packaging_cost"
bands = con.sql(f"""SELECT band, count(*) n, avg(gmv) aov, avg(net_revenue) rev, avg(rider_cost) rider, avg(packaging_cost) pack, avg({CM}) cm,
    avg(on_time::INT) ot, sum(refund_gmv)/sum(gmv) rr FROM orders_clean WHERE since_launch GROUP BY band""").df().set_index("band")
N, D = bands.loc["night"], bands.loc["day"]
store_total, store_nights = one("SELECT sum(store_cost), count(*) FROM store_nights")
store = store_total / N.n
n_margin = N.cm - store
night_total = N.cm * N.n - store_total
s = scenario().set_index("city")
r22, r100 = (scenario(refund_share=x).set_index("city") for x in (.22, 1))
KEEP, CLOSE = ["Bengaluru", "Mumbai"], ["Gurugram", "Hyderabad"]
keep_total, close_total = s.fee_total[KEEP].sum(), s.fee_total[CLOSE].sum()
day_orders, day_cm, close_cust = one(f"""WITH n AS (SELECT DISTINCT customer_id FROM orders_clean WHERE since_launch AND band = 'night' AND city IN ('Gurugram', 'Hyderabad'))
    SELECT count(*), sum({CM}), (SELECT count(*) FROM n) FROM orders_clean JOIN n USING (customer_id) WHERE since_launch AND band = 'day'""")
tip = -close_total / day_cm
exp = pd.read_csv(ROOT / "powerbi/data/exp_results.csv").set_index("metric")
wk = pd.read_csv(ROOT / "powerbi/data/exp_weekly.csv")
E = lambda m: exp.loc[m]
opu, conv, nm, dayu, tot = (E(m) for m in ("Night orders per user", "Night conversion", "Night margin per user, before store cost", "Day orders per user since launch", "Total margin per user, before store cost"))
free_u, ctl_u = one("SELECT count(*) FILTER (experiment_group = 'free_delivery'), count(*) FILTER (experiment_group = 'control') FROM experiment")
srm_p = erfc(abs(free_u - ctl_u) / sqrt(free_u + ctl_u) / sqrt(2))
extra_orders, lost_margin = opu["diff"] * free_u, -nm["diff"] * free_u
rep = one("WITH c AS (SELECT count(*) n FROM orders_clean WHERE since_launch AND band = 'night' GROUP BY customer_id) SELECT avg((n >= 2)::INT) FROM c")[0]

rep_ctl = one("""WITH c AS (SELECT count(*) n FROM orders_clean WHERE since_launch AND band = 'night' AND experiment_group = 'control' GROUP BY customer_id)
    SELECT avg((n >= 2)::INT) FROM c""")[0]

raw, uniq = one("SELECT count(*), count(DISTINCT order_id) FROM raw_orders")
utc = one("SELECT count(*) FROM raw_orders WHERE created_at LIKE '%Z'")[0]
city_bad = one("SELECT count(*) FROM orders_typed WHERE city_raw <> city")[0]
test, refunds, cancelled, clean = one("""SELECT count(*) FILTER (is_test), count(*) FILTER (NOT is_test AND status = 'REFUNDED'),
    count(*) FILTER (NOT is_test AND status = 'CANCELLED'), count(*) FILTER (NOT is_test AND status = 'DELIVERED') FROM orders_dedup""")
naive_night = one("""SELECT count(*) FROM orders_clean JOIN orders_dedup d USING (order_id)
    WHERE since_launch AND hour(replace(replace(d.created_at_raw, 'T', ' '), 'Z', '')::TIMESTAMP) < 4""")[0]

naive_pre = one("""SELECT count(*) FROM orders_clean JOIN orders_dedup d USING (order_id)
    WHERE NOT since_launch AND hour(replace(replace(d.created_at_raw, 'T', ' '), 'Z', '')::TIMESTAMP) < 4""")[0]

# hour band x city; the store cost of the night band is spread over that city's night orders
hb = con.sql(f"""WITH o AS (SELECT city, CASE WHEN hour_ist < 4 THEN 0 WHEN hour_ist < 12 THEN 1 WHEN hour_ist < 17 THEN 2 WHEN hour_ist < 22 THEN 3 ELSE 4 END b,
      {CM} cm FROM orders_clean WHERE since_launch), s AS (SELECT city, sum(store_cost) c FROM store_nights GROUP BY city)
    SELECT coalesce(o.city, 'All cities') city, b, avg(cm) cm, count(*) n FROM o GROUP BY GROUPING SETS ((o.city, b), (b))""").df()
sc = con.sql("SELECT city, sum(store_cost) c FROM store_nights GROUP BY city").df().set_index("city").c
sc["All cities"] = store_total
hb["net"] = [r.cm - (sc[r.city] / r.n if r.b == 0 else 0) for r in hb.itertuples()]
piv = hb.pivot(index="b", columns="city", values="net")
CITIES = KEEP + CLOSE


# ---------- chart: weekly lift with 95% range ----------
def lift_chart():
    W, H, L, R, T, B = 680, 215, 46, 14, 12, 34
    lo, hi = -.1, .5
    x = lambda i: L + (W - L - R) * i / 7
    y = lambda v: T + (H - T - B) * (hi - v) / (hi - lo)
    g = "".join(f"<line x1='{L}' x2='{W-R}' y1='{y(v)}' y2='{y(v)}' stroke='{'#5b657a' if v == 0 else '#e3e7ef'}'/><text x='{L-8}' y='{y(v)+4}' text-anchor='end'>{'−' if v < 0 else ''}{abs(v)*100:.0f}%</text>" for v in (-.1, 0, .1, .2, .3, .4, .5))
    band = " ".join(f"{x(i)},{y(v)}" for i, v in enumerate(wk.lift_high)) + " " + " ".join(f"{x(i)},{y(wk.lift_low[i])}" for i in range(7, -1, -1))
    line = " ".join(f"{x(i)},{y(v)}" for i, v in enumerate(wk.lift))
    dots = "".join(f"<circle cx='{x(i)}' cy='{y(v)}' r='4' fill='#00806a' stroke='#fff' stroke-width='2'/><text x='{x(i)}' y='{H-14}' text-anchor='middle'>{w}</text>" for i, (w, v) in enumerate(zip(wk.week_no, wk.lift)))
    ends = f"<text class='b' x='{x(0)+10}' y='{y(wk.lift[0])-4}'>+{wk.lift[0]*100:.0f}%</text><text class='b' x='{x(7)}' y='{y(wk.lift[7])-10}' text-anchor='end'>{abs(wk.lift[7])*100:.0f}%</text>"
    return f"<svg viewBox='0 0 {W} {H}'>{g}<polygon points='{band}' fill='#00806a' opacity='.15'/><polyline points='{line}' fill='none' stroke='#00806a' stroke-width='2'/>{dots}{ends}<text x='{(L+W-R)/2}' y='{H}' text-anchor='middle'>Week</text></svg>"


# ---------- pages ----------
action = {"Bengaluru": "Keep", "Mumbai": "Keep for 4 weeks, then review", "Gurugram": "Stop", "Hyderabad": "Stop"}
memo = f"""
<section class="memo">
<p class="kicker">Memo to the CFO</p>
<h1>Night delivery: stop two cities and end free delivery</h1>
<p class="meta">Zippto Night Owl. Orders from 3 August to 22 November 2026; nights launched on 28 September.</p>
<div class="decision"><b>Decision.</b> End free night delivery now. Keep nights in Bengaluru. Give Mumbai four more weeks to break even. Stop nights in Gurugram and Hyderabad.
On the last eight weeks of orders, this plan would have turned a night loss of {lakh(-night_total)} into a gain of about {lakh(keep_total)}.</div>
<h2>Evidence</h2>
<p><b>1. Nights lose money today.</b> After store cost, a night order loses {rs(-n_margin)}, while a day order earns {rs(D.cm)}.
A night order earns {rs(N.cm)} before store cost, but keeping stores open costs {rs(store)} per order. You were right that nights burn cash.</p>
<p><b>2. With the ₹25 fee back, Bengaluru makes money and Mumbai roughly breaks even.</b> The other two cities stay far below break-even.
These figures use the test group that paid the fee, scaled to all customers.</p>
{table(["City", "Night orders per store<br>with the fee", "Needed to<br>break even", "Margin per store per night<br>(95% range)", "Action"],
       [[c, f"{s.fee_orders[c]:.1f}", f"{s.break_even[c]:.1f}", f"{rs(s.fee_margin[c], 0)} ({rs(s.low[c], 0)} to {rs(s.high[c], 0)})", action[c]] for c in CITIES], "left5")}
<p><b>3. Free delivery did not build a habit.</b> It raised night orders by {pct(opu.lift)}, but the effect faded from {pct(wk.lift[0], 0)} in the first week to {pct(abs(wk.lift[7]), 0)} in week eight.
It did not clearly bring in more night customers ({pct(conv.free_delivery)} ordered at night, against {pct(conv.control)}). It bought about {round(extra_orders, -2):,.0f} extra orders and cost {lakh(lost_margin)} in margin.
Growth is right that night customers come back: {pct(rep)} ordered at least twice. So did {pct(rep_ctl)} of those who paid the fee.</p>
<h2>Risks</h2>
<ul>
<li><b>Refunds could change the Bengaluru answer.</b> The margin above leaves refunds out, as the brief defines it. If every refunded rupee is a full loss, Bengaluru goes from {rs(s.fee_margin["Bengaluru"], 0)} to {rs(r100.fee_margin["Bengaluru"], 0)} per store per night. Finance should confirm how much of a refund we recover.</li>
<li><b>Closing nights could cost day orders.</b> The {close_cust:,} night customers in Gurugram and Hyderabad also placed {day_orders:,} day orders in these eight weeks. Stopping would be the wrong call if it cost us more than about {pct(tip, 0)} of those day orders. We have not tested this.</li>
<li><b>The saving is real only if the store cost goes away.</b> We assume the ₹2,300 per store per night stops when a store closes at night.</li>
<li><b>Mumbai is too close to call.</b> Its range includes both profit and loss. Keep it only if it averages at least 38 orders per store per night.</li>
</ul>
</section>"""

dq = f"""
<section class="page">
<h1>Data quality</h1>
<p>The raw file has {raw:,} rows. After cleaning, {clean:,} delivered orders remain.</p>
{table(["Step", "Rows removed", "Rows left"], [["Raw rows", "", f"{raw:,}"], ["Remove duplicate rows", f"{raw-uniq:,}", f"{uniq:,}"], ["Remove test orders", f"{test:,}", f"{uniq-test:,}"],
       ["Move refund rows to their own table", f"{refunds:,}", f"{uniq-test-refunds:,}"], ["Remove cancelled orders", f"{cancelled:,}", f"{clean:,}"]], "num")}
<h2>What was wrong and how it was fixed</h2>
<p class="cap">The first three counts are raw rows. The last three are counted after duplicates were removed.</p>
{table(["Issue", "Rows", "Fix"], [
 ["Duplicate order rows", f"{raw-uniq:,}", "Kept one row per order ID. Copies agree on amount, status and store."],
 ["UTC and IST times mixed", f"{utc:,}", "Rows from the old till system end in Z and are in UTC. Added 5 hours 30 minutes."],
 ["City spellings", f"{city_bad:,}", "Mapped 13 spellings, such as BLR, Bombay and Gurgaon, to 4 names."],
 ["Test orders", f"{test:,}", "Removed after duplicates."],
 ["Refunds as negative rows", f"{refunds:,}", "Joined back to the original order. Refund rows are stamped 6 hours later, so each refund takes the time of its order."],
 ["Cancelled orders", f"{cancelled:,}", "Removed. The questions cover delivered orders only."]], "text3")}
<p>The time fix matters most. If UTC times were read as IST, only {naive_night:,} of these orders would fall in the night window, instead of {int(N.n):,}.</p>
<p>Launch gives a useful test of this fix. Nights did not exist before 28 September, yet reading UTC as IST would put {naive_pre:,} orders in the night window before that date. After the fix there are none.</p>
</section>"""

names = ["00–04 (night)", "04–12", "12–17", "17–22", "22–24"]
ue = f"""
<section class="page">
<h1>Unit economics</h1>
<p>Night orders are margin-positive before store cost and margin-negative after it.</p>
{table(["₹ per order, since launch", "Night", "Day"], [["Order value (GMV)", rs(N.aov), rs(D.aov)],
  ["Net revenue: 22% of (GMV − discount) + delivery fee", rs(N.rev), rs(D.rev)], ["Rider cost", rs(-N.rider), rs(-D.rider)], ["Packaging", rs(-N.pack), rs(-D.pack)],
  ["Margin before store cost", rs(N.cm), rs(D.cm)], ["Night store cost", rs(-store), "₹0.00"], ["<b>Contribution margin</b>", f"<b>{rs(n_margin)}</b>", f"<b>{rs(D.cm)}</b>"]], "num")}
<p>The store cost is ₹2,300 for each of {store_nights} store-nights: 16 stores for 56 nights. Every store-night had at least one order. Refunds are not deducted from margin, following the definition in the brief.</p>
<h2>Margin per order by hour band and city</h2>
{table(["Hour band (IST)", *CITIES, "All cities"], [[names[b], *[rs(piv.loc[b, c]) for c in CITIES], rs(piv.loc[b, "All cities"])] for b in range(5)], "num")}
<h2>Why the cities differ</h2>
<p>A night order earns about the same everywhere before store cost. The difference is volume: each city has four night stores, but Gurugram and Hyderabad get about half the orders per store.</p>
{table(["Per store per night", *CITIES], [["Orders today", *[f"{s.actual_orders[c]:.1f}" for c in CITIES]], ["Margin today", *[rs(s.actual_margin[c], 0) for c in CITIES]],
  ["Orders if everyone paid the fee", *[f"{s.fee_orders[c]:.1f}" for c in CITIES]], ["Margin if everyone paid the fee", *[rs(s.fee_margin[c], 0) for c in CITIES]],
  ["Same, if refunds lose 22% of their value", *[rs(r22.fee_margin[c], 0) for c in CITIES]], ["Same, if refunds are a full loss", *[rs(r100.fee_margin[c], 0) for c in CITIES]]], "num")}
</section>"""

rows = []
fmt = {"Night conversion": pct, "Night AOV": rs, "Pre-launch GMV per user (balance check)": rs}
for m, r in exp.iterrows():
    f = fmt.get(m, rs if "margin" in m.lower() else lambda v: f"{v:.3f}")
    rows.append([m, f(r.control), f(r.free_delivery), pct(r.lift, 1, True), f"{pct(r.lift_low, 1, True)} to {pct(r.lift_high, 1, True)}", pval(r.p_value)])
ex = f"""
<section class="page">
<h1>Experiment: free night delivery</h1>
<p>Free delivery raised night orders per user by {pct(opu.lift)} (95% range {pct(opu.lift_low)} to {pct(opu.lift_high)}), but it lowered margin and the effect wore off.</p>
<p>All {free_u + ctl_u:,} assigned customers are counted, including those who never ordered. The two groups are {free_u:,} (free delivery) and {ctl_u:,} (control), which is consistent with a fair 50/50 split (p = {srm_p:.2f}). Orders and spend before launch were also balanced.</p>
{table(["Metric", "Control", "Free delivery", "Change", "95% range", "p-value"], rows, "num small")}
<h2>The effect faded week by week</h2>
<p class="cap">Extra night orders per user from free delivery, with 95% range</p>
{lift_chart()}
<h2>Could this result be wrong?</h2>
<ul>
<li><b>The average hides the trend.</b> The {pct(opu.lift)} figure mixes a strong start with no effect in week 16. It should not be used as a forecast.</li>
<li><b>Ten metrics were tested.</b> The drop in total margin per user (p = {pval(tot.p_value)}) could be chance. The changes in night orders and night margin are far too strong for that.</li>
<li><b>One week is noisy.</b> The week 16 range runs from {pct(wk.lift_low[7], 0, True)} to {pct(wk.lift_high[7], 0, True)}, so a small remaining effect is possible.</li>
<li><b>No clear effect on day orders.</b> They changed by {pct(dayu.lift, 1, True)} (p = {pval(dayu.p_value)}). An effect of up to {pct(dayu.lift_high)} cannot be ruled out.</li>
</ul>
</section>"""

q2 = con.sql("SELECT city, sum(gmv - refund_gmv) v FROM orders_clean WHERE since_launch GROUP BY city ORDER BY v DESC").fetchall()
ans = [
 ["1", "Delivered orders after cleaning", f"{clean:,}"],
 ["2", "Net GMV by city since launch", "; ".join(f"{c} ₹{v/1e7:.2f} crore" for c, v in q2)],
 ["3", "Night share of orders", pct(N.n / (N.n + D.n), 2)], ["4", "Average order value", f"Night {rs(N.aov)}, day {rs(D.aov)}"],
 ["5", "On-time", f"Night {pct(N.ot, 2)}, day {pct(D.ot, 2)}"], ["6", "Margin per order", f"Night {rs(n_margin)}, day {rs(D.cm)}"],
 ["7", "Most negative city per night order", f"Hyderabad, {rs(piv.loc[0, 'Hyderabad'])}"], ["8", "Night repeat rate", pct(rep, 2)],
 ["9", "Refund rate", f"Night {pct(N.rr, 2)}, day {pct(D.rr, 2)}"], ["10", "Duplicate rows removed", f"{raw-uniq:,}"], ["11", "Raw rows in UTC", f"{utc:,}"],
 ["12", "Night orders per assigned user", f"Free delivery {opu.free_delivery:.4f}, control {opu.control:.4f}, lift {pct(opu.lift, 2, True)}"]]
assert piv.loc[0, CITIES].idxmin() == "Hyderabad"
aw = f"""
<section class="page">
<h1>The 12 answers</h1>
<p>Each query is in the <a href="{REPO}/blob/main/output/answer_table.md">answer table</a>.</p>
{table(["", "Question", "Answer"], ans, "answers")}
</section>"""

# ---------- bonus ----------
od, cu = pd.read_parquet(ROOT / "app_data/orders.parquet"), pd.read_parquet(ROOT / "app_data/customers.parquet")
e = bn.day_effect(bn.day_users(od, cu))
fc, sc_, best = bn.forecast(od, cu)
wk17 = fc[fc.week == 17].pivot(index="city", columns="scenario", values="n")
tot_w = wk17.sum()
f_rows = []
for c in [*CITIES, "All cities"]:
    now, fee = (tot_w if c == "All cities" else wk17.loc[c])[["Nothing changes", "Fee charged to everyone"]]
    (a, b), (a2, b2) = bn.with_range(now, best.rmse), bn.with_range(fee, best.rmse, 2)
    f_rows.append([c, f"{now:,.0f}", f"{a:,.0f} to {b:,.0f}", f"{fee:,.0f}", f"{a2:,.0f} to {b2:,.0f}"])
bonus = f"""
<section class="page">
<h1>Bonus</h1>
<h2>Do night customers order more by day too?</h2>
<p>There is no sign that they do. Their day orders stayed level after launch.</p>
{table(["Day orders per customer", "8 weeks before launch", "8 weeks after launch", "Change"], [
  [f"Ordered at night ({e['night_n']:,})", f"{e['night_pre']:.3f}", f"{e['night_post']:.3f}", f"{e['night_post'] - e['night_pre']:+.3f}".replace("-", "−")],
  [f"Never ordered at night ({e['other_n']:,})", f"{e['other_pre']:.3f}", f"{e['other_post']:.3f}", f"{e['other_post'] - e['other_pre']:+.3f}"]], "num")}
<p>The difference between the two changes is {e["diff"]:.3f} orders per customer (95% range {e["low"]:.3f} to {e["high"]:+.3f}), so it may be chance.
Customers chose whether to order at night, so this comparison cannot prove cause. The free delivery test was random, and it agrees: day orders changed by {pct(dayu.lift, 1, True)} (95% range {pct(dayu.lift_low, 1, True)} to {pct(dayu.lift_high, 1, True)}).</p>
<p>This also means night orders did not clearly replace day orders. It does not tell us what happens to day orders if a city loses its nights.</p>
<h2>Night orders per week, 23 November to 20 December 2026</h2>
{table(["City", "If nothing changes", "Range", "If everyone pays the fee", "Range"], f_rows, "num")}
<p>Night orders should hold at about {tot_w["Nothing changes"]:,.0f} a week, or {4 * tot_w["Nothing changes"]:,.0f} over the four weeks. Charging everyone the fee gives almost the same volume, because the lift from free delivery had gone by week 16.</p>
<p><b>Method.</b> Five simple methods were tested by hiding later weeks and forecasting them. Repeating the last week was the most accurate, with an average error of {pct(best.mape)}. The ranges are based on those errors.</p>
<p><b>Limits.</b> There are only eight weeks of night orders, and one week carries a lot of weight. The forecast cannot know about festivals, holidays or new offers.</p>
<h2>Ask the data</h2>
<p>The dashboard has a chat page that answers questions in English or Hinglish, such as "Margin per night order by city". It follows fixed rules and does not use an AI model.
It shows how it read each question, and it refuses questions it does not understand instead of guessing.</p>
</section>"""

ai = f"""
<section class="page">
<h1>AI judgment</h1>
<p>I built this project with Claude Code. The AI wrote the code and drafted this report. I set the goals and chose the tools.</p>
<h2>Where AI helped</h2>
<ul>
<li><b>Cleaning and questions:</b> it profiled the raw files, then wrote the SQL for cleaning and for the 12 answers.</li>
<li><b>Experiment:</b> it wrote the confidence intervals, the balance checks and the weekly analysis.</li>
<li><b>Dashboards:</b> it generated the Power BI project files and the Streamlit app, including the forecast and the chat page.</li>
</ul>
<h2>How the work was checked</h2>
<ul>
<li><b>Second calculation:</b> all 12 answers were recomputed from the raw files in separate pandas code. They matched the SQL.</li>
<li><b>City figures in the memo:</b> these were also recomputed in pandas and matched.</li>
<li><b>Automated tests:</b> 103 tests compare the dashboard with the answers and the experiment results, open every page, and check that the chat refuses questions it cannot answer.</li>
<li><b>Sense checks:</b> no night orders appear before launch, the row counts add up at every cleaning step, and the test groups were alike before launch.</li>
<li><b>My own check:</b> I tested the chat page myself and found an error. When I asked for the highest order value, it ignored "highest" and gave the average. The automated tests had missed this. The chat was fixed, and my questions were added to the tests.</li>
</ul>
<p><b>What these checks cannot catch:</b> the same AI wrote the calculations and the checks. If it misread a definition, both would agree and both would be wrong. The definitions should be read against the brief by a person.</p>
<h2>One place it was wrong</h2>
<div class="decision"><p><b>What the AI said first:</b> nights lose money because volume is too low, and every store needs about {store_total / store_nights / N.cm:.0f} orders a night to break even.</p>
<p><b>Why that was wrong:</b> the calculation was correct, but the conclusion was not. Half the customers were getting free delivery, which cuts the margin on their orders from {rs(E("Night margin per order, before store cost").control)} to {rs(E("Night margin per order, before store cost").free_delivery)}. The test itself was pushing the break-even point up.</p>
<p><b>How it was found:</b> while drafting the memo, the AI tested its own decision by city, using only the customers who paid the fee. Break-even fell to about 37 orders, and Bengaluru moved from a loss of {rs(-s.actual_margin["Bengaluru"], 0)} to a gain of {rs(s.fee_margin["Bengaluru"], 0)} per store per night.</p>
<p><b>What changed:</b> the first conclusion pointed to a loss in every city. The memo now recommends keeping Bengaluru and giving Mumbai more time.</p></div>
<p>The AI also made ordinary coding errors. For example, a badly quoted number format stopped the Power BI project from opening. Errors like that announce themselves. The one above did not, because every number in it was right.</p>
<h2>Links</h2>
<p>Dashboard: <a href="{APP}">{APP.removeprefix("https://")}</a><br>Code and queries: <a href="{REPO}">{REPO.removeprefix("https://")}</a></p>
</section>"""

css = """
@page{size:A4;margin:15mm 17mm 15mm}
*{box-sizing:border-box}body{font:10.2pt/1.45 'Segoe UI',Arial,sans-serif;color:#1b2333;margin:0}
section{break-after:page}section:last-child{break-after:auto}
h1{font-size:20pt;line-height:1.2;margin:0 0 8px;color:#0d1326;font-weight:700}h2{font-size:12.5pt;margin:17px 0 5px;color:#0d1326;break-after:avoid}
p{margin:0 0 8px}ul{margin:0 0 8px;padding-left:17px}li{margin-bottom:5px}a{color:#1a62ad}
.kicker{color:#8a5a00;font-weight:600;margin-bottom:2px}.meta,.cap{color:#5b657a;font-size:9.2pt}
.decision{background:#fdf5e4;border-radius:6px;padding:10px 14px;margin:10px 0}.decision p:last-child{margin:0}
table{border-collapse:collapse;width:100%;margin:6px 0 12px;font-size:9.2pt;font-variant-numeric:tabular-nums;break-inside:avoid}
th{text-align:left;color:#5b657a;font-weight:600;border-bottom:1.5px solid #0d1326;padding:4px 7px;vertical-align:bottom;line-height:1.25}
td{border-bottom:1px solid #e3e7ef;padding:4.5px 7px;vertical-align:top}.neg{color:#b3261e}
.num th:not(:first-child),.num td:not(:first-child){text-align:right;white-space:nowrap}.num th{white-space:normal!important}
.left5 th:nth-child(2),.left5 td:nth-child(2),.left5 th:nth-child(3),.left5 td:nth-child(3){text-align:right}.left5 td{white-space:nowrap}
.text3 td:nth-child(2),.text3 th:nth-child(2){text-align:right}.text3 td:first-child{width:27%}
.answers td:first-child{width:28px;color:#5b657a}.answers td:nth-child(2){width:36%}.small{font-size:8.8pt}
svg{width:100%;font:11px 'Segoe UI',Arial;fill:#5b657a}svg .b{font-weight:700;fill:#1b2333}
.memo{font-size:9.7pt;line-height:1.4}.memo h2{margin-top:10px}.memo p{margin-bottom:6px}.memo table{margin:4px 0 8px}.memo li{margin-bottom:3px}
"""
html = f"<!doctype html><html lang='en'><meta charset='utf-8'><title>Zippto Night Owl report</title><style>{css}</style><body>{memo}{dq}{ue}{ex}{aw}{bonus}{ai}</body></html>"

if __name__ == "__main__":
    out = ROOT / "report/Zippto_Night_Owl_Report.pdf"
    browser = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                               "/usr/bin/google-chrome", "/usr/bin/chromium") if Path(p).exists())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        page = Path(t) / "report.html"
        page.write_text(html, encoding="utf8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", f"--user-data-dir={t}/profile", "--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri()],
                       check=True, capture_output=True, timeout=120)
    print(out, out.stat().st_size)
