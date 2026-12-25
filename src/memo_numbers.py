"""Numbers behind the CFO memo: night margin by city if every customer paid the delivery fee.

Control customers are a random half and paid the fee, so their behaviour estimates everyone's.
Run after src/build.py. Writes output/fee_scenario.csv.
"""
import duckdb

con = duckdb.connect("data/zippto.duckdb", read_only=True)
STORE_COST = 2300


def scenario(first_week=9, refund_share=0.0):
    """refund_share: share of refunded GMV treated as an extra loss (the challenge definition uses 0)."""
    nights = (17 - first_week) * 7
    u = con.sql(f"""
        SELECT c.city, e.experiment_group AS grp, count(o.order_id) AS n,
               coalesce(sum(o.net_revenue - o.rider_cost - o.packaging_cost - {refund_share} * o.refund_gmv), 0) AS cm
        FROM experiment e JOIN customers c USING (customer_id)
        LEFT JOIN orders_clean o ON o.customer_id = e.customer_id AND o.since_launch AND o.band = 'night' AND o.week_no >= {first_week}
        GROUP BY e.customer_id, c.city, e.experiment_group""").df()
    out = []
    for city, g in u.groupby("city"):
        ctl = g[g.grp == "control"]
        sn = 4 * nights                      # 4 night-enabled stores in every city
        scale = len(g) / sn                  # assigned users per store-night
        orders, cm = ctl.n.mean() * scale, ctl.cm.mean() * scale
        half = 1.96 * ctl.cm.std() / len(ctl) ** 0.5 * scale
        out.append(dict(city=city, actual_orders=g.n.sum() / sn, actual_margin=g.cm.sum() / sn - STORE_COST,
                        fee_orders=orders, cm_per_order=ctl.cm.sum() / ctl.n.sum(), break_even=STORE_COST / (ctl.cm.sum() / ctl.n.sum()),
                        fee_margin=cm - STORE_COST, low=cm - half - STORE_COST, high=cm + half - STORE_COST,
                        actual_total=g.cm.sum() - sn * STORE_COST, fee_total=(cm - STORE_COST) * sn))
    import pandas as pd
    return pd.DataFrame(out).sort_values("fee_margin", ascending=False)


if __name__ == "__main__":
    base = scenario()
    base.round(2).to_csv("output/fee_scenario.csv", index=False)
    for name, s in {"All 8 weeks": base, "Last 4 weeks": scenario(13), "Refunds cost 22% of refunded GMV": scenario(refund_share=.22),
                    "Refunds cost 100% of refunded GMV": scenario(refund_share=1)}.items():
        print(f"\n{name}\n{s.round(1).to_string(index=False)}")
    print("\nTotals", base[["actual_total", "fee_total"]].sum().round(0).to_dict())
