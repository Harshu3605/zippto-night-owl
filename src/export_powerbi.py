"""Export the star schema used by the Power BI model, plus the experiment readout with 95% CIs."""
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

con = duckdb.connect("data/zippto.duckdb", read_only=True)
OUT = "powerbi/data/"

BAND = """CASE WHEN h < 4 THEN '00-04 Night' WHEN h < 12 THEN '04-12 Morning' WHEN h < 17 THEN '12-17 Afternoon'
          WHEN h < 22 THEN '17-22 Evening' ELSE '22-24 Late evening' END"""
# Night store cost is spread over that store-night's orders (cost sheet rule).
fact = con.sql("""
SELECT o.order_date, o.hour_ist, o.store_id, o.customer_id, o.gmv, o.discount, o.delivery_fee, o.refund_gmv,
       round(o.net_revenue, 4) AS net_revenue, o.rider_cost, o.packaging_cost,
       coalesce(n.store_cost / n.night_orders, 0) AS night_store_cost, o.on_time::INT AS on_time
FROM orders_clean o LEFT JOIN store_nights n
  ON o.band = 'night' AND n.store_id = o.store_id AND n.night_date = o.order_date
ORDER BY o.order_date, o.hour_ist""").df()
total = con.sql("SELECT sum(store_cost) FROM store_nights").fetchall()[0][0]
# Allocation only works while no store-night is empty; fail loudly if that changes.
assert abs(fact.night_store_cost.sum() - total) < 0.01, (fact.night_store_cost.sum(), total)
fact.to_csv(OUT + "fact_orders.csv", index=False, date_format="%Y-%m-%d")
con.sql(f"SELECT h AS hour_ist, CASE WHEN h < 4 THEN 'Night' ELSE 'Day' END AS day_night, {BAND} AS hour_band FROM range(24) t(h)").df().to_csv(OUT + "dim_hour.csv", index=False)
con.sql("SELECT store_id, city AS store_city, CASE WHEN night_enabled THEN 'Yes' ELSE 'No' END AS night_enabled FROM stores").df().to_csv(OUT + "dim_store.csv", index=False)
con.sql("SELECT customer_id, c.city, CASE experiment_group WHEN 'control' THEN 'Control' ELSE 'Free delivery' END AS experiment_group FROM customers c JOIN experiment USING (customer_id)").df().to_csv(OUT + "dim_customer.csv", index=False)
con.sql("""SELECT d::DATE AS order_date, date_diff('day', DATE '2026-08-03', d::DATE) // 7 + 1 AS week_no,
  CASE WHEN d >= DATE '2026-09-28' THEN 'Since launch' ELSE 'Before launch' END AS period
  FROM generate_series(DATE '2026-08-03', DATE '2026-11-22', INTERVAL 1 DAY) t(d)""").df().to_csv(OUT + "dim_date.csv", index=False, date_format="%Y-%m-%d")

pd.DataFrame({"sort": [1, 2, 3, 4], "step": ["Net revenue", "Rider", "Packaging", "Store cost"]}).to_csv(OUT + "dim_margin_step.csv", index=False)

# ---------- experiment ----------
u = con.sql("""
SELECT e.customer_id, e.experiment_group AS grp, c.city,
  count(*) FILTER (o.since_launch AND band='night') AS night,
  coalesce(sum(o.gmv) FILTER (o.since_launch AND band='night'), 0) AS night_gmv,
  coalesce(sum(net_revenue - rider_cost - packaging_cost) FILTER (o.since_launch AND band='night'), 0) AS night_cm,
  count(*) FILTER (o.since_launch AND band='day') AS day_post,
  coalesce(sum(net_revenue - rider_cost - packaging_cost) FILTER (o.since_launch), 0) AS all_cm,
  count(*) FILTER (NOT o.since_launch) AS pre_orders,
  coalesce(sum(o.gmv) FILTER (NOT o.since_launch), 0) AS pre_gmv
FROM experiment e JOIN customers c USING (customer_id) LEFT JOIN orders_clean o USING (customer_id)
GROUP BY 1, 2, 3""").df()
u["conv"] = (u.night > 0).astype(float)
T, C = u[u.grp == "free_delivery"], u[u.grp == "control"]


def ratio(df, num, den=None):
    """Mean, or ratio of means with a delta-method variance (users are the unit of randomisation)."""
    x = df[num].astype(float)
    y = df[den].astype(float) if den else pd.Series(1.0, index=df.index)
    r = x.sum() / y.sum()
    return r, np.var(x - r * y, ddof=1) / len(df) / y.mean() ** 2


def compare(label, num, den=None, t=T, c=C):
    (a, va), (b, vb) = ratio(t, num, den), ratio(c, num, den)
    se = (va + vb) ** 0.5
    rel = a / b - 1
    rse = (va / b**2 + vb * a**2 / b**4) ** 0.5
    return dict(metric=label, control=b, free_delivery=a, diff=a - b, diff_low=a - b - 1.96 * se, diff_high=a - b + 1.96 * se,
                lift=rel, lift_low=rel - 1.96 * rse, lift_high=rel + 1.96 * rse, p_value=2 * stats.norm.sf(abs((a - b) / se)))


srm = stats.chisquare([len(T), len(C)]).pvalue
city_p = stats.chi2_contingency(pd.crosstab(u.city, u.grp)).pvalue
print(f"SRM p={srm:.3f}  city balance p={city_p:.3f}  users T={len(T)} C={len(C)}")
res = pd.DataFrame([
    compare("Pre-launch orders per user (balance check)", "pre_orders"),
    compare("Pre-launch GMV per user (balance check)", "pre_gmv"),
    compare("Night conversion", "conv"),
    compare("Night orders per user", "night"),
    compare("Night orders per night customer", "night", "conv"),
    compare("Night AOV", "night_gmv", "night"),
    compare("Night margin per order, before store cost", "night_cm", "night"),
    compare("Night margin per user, before store cost", "night_cm"),
    compare("Day orders per user since launch", "day_post"),
    compare("Total margin per user, before store cost", "all_cm"),
])
res.insert(0, "sort", range(1, len(res) + 1))
print(res.round(4).to_string(index=False))
res.round(6).to_csv(OUT + "exp_results.csv", index=False)

w = con.sql("""SELECT e.customer_id, e.experiment_group AS grp, w.week_no, count(o.order_id) AS night
FROM experiment e CROSS JOIN range(9, 17) w(week_no) LEFT JOIN orders_clean o
  ON o.customer_id = e.customer_id AND o.week_no = w.week_no AND o.band = 'night' GROUP BY 1, 2, 3""").df()
wk = []
for n, g in w.groupby("week_no"):
    r = compare("", "night", t=g[g.grp == "free_delivery"], c=g[g.grp == "control"])
    r.pop("metric"); wk.append(dict(week_no=n, **r))
wk = pd.DataFrame(wk)
print(wk.round(4).to_string(index=False))
wk.round(6).to_csv(OUT + "exp_weekly.csv", index=False)
# Novelty: is the per-user slope of weekly orders different between arms?
w["wslope"] = w.night * (w.week_no - 12.5) / 42.0
sl = w.groupby(["customer_id", "grp"], as_index=False).wslope.sum()
a, b = sl[sl.grp == "free_delivery"].wslope, sl[sl.grp == "control"].wslope
print("slope T/C per week", a.mean(), b.mean(), "diff p", stats.ttest_ind(a, b, equal_var=False).pvalue)
for lab, ws in {"weeks 9-10": (9, 10), "weeks 11-12": (11, 12), "weeks 13-16": (13, 14, 15, 16)}.items():
    g = w[w.week_no.isin(ws)].groupby(["customer_id", "grp"], as_index=False).night.sum()
    r = compare(lab, "night", t=g[g.grp == "free_delivery"], c=g[g.grp == "control"])
    print(lab, {k: round(r[k], 4) for k in ("lift", "lift_low", "lift_high", "p_value")})
