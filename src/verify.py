"""Recompute the 12 answers in pandas straight from the CSVs, sharing no code with the SQL. Also prints sensitivities."""
import json
import pandas as pd

R = "data/raw/"
raw = pd.read_csv(R + "orders.csv")
cost = json.load(open(R + "cost_sheet.json"))
rider = pd.read_csv(R + "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
stores = pd.read_csv(R + "stores.csv"); ex = pd.read_csv(R + "experiment_assignment.csv")
utc = raw.source_system.eq("legacy_pos")
t = pd.to_datetime(raw.created_at.str.replace("T", " ").str.rstrip("Z"))
raw["ts"] = t.where(~utc, t + pd.Timedelta(hours=5, minutes=30))
d = raw.drop_duplicates("order_id")
print("Q10", len(raw) - len(d), " Q11", int(utc.sum()))
d = d[~d.is_test]
ref = d[d.status == "REFUNDED"].copy(); ref["order_id"] = ref.order_id.str[:-2]
o = d[d.status == "DELIVERED"].merge(stores.rename(columns={"city": "scity"}), on="store_id")
o = o.merge(ref[["order_id", "gmv"]].rename(columns={"gmv": "ref"}), on="order_id", how="left").fillna({"ref": 0})
print("Q1", len(o))
L = pd.Timestamp("2026-09-28"); s = o[o.ts >= L].copy(); s["night"] = s.ts.dt.hour < 4
print("Q2", (s.gmv + s.ref).groupby(s.scity).sum().sort_values(ascending=False).round(2).to_dict())
print("Q3", round(100 * s.night.mean(), 2))
g = s.groupby("night")
print("Q4", g.gmv.mean().round(2).to_dict())
print("Q5", (100 * (s.delivered_minutes <= s.promised_minutes).groupby(s.night).mean()).round(2).to_dict())
s["cm"] = .22 * (s.gmv - s.discount) + s.delivery_fee - s.ts.dt.hour.map(rider) - 7
n = s[s.night]; fixed = 16 * 56 * 2300
print("Q6 day", round(s[~s.night].cm.mean(), 2), "night", round((n.cm.sum() - fixed) / len(n), 2))
print("Q7", ((n.groupby("scity").cm.sum() - fixed / 4) / n.groupby("scity").size()).round(2).to_dict())
k = n.customer_id.value_counts(); print("Q8", round(100 * (k >= 2).mean(), 2))
print("Q9", (-100 * g.ref.sum() / g.gmv.sum()).round(2).to_dict())
u = ex.assign(n=ex.customer_id.map(k).fillna(0)).groupby("experiment_group").n.mean()
print("Q12", u.round(4).to_dict(), round(100 * (u.free_delivery / u.control - 1), 2))
print("-- sensitivities --")
fn = ref.ts.dt.hour < 4; fs = ref.ts >= L
print("Q9 if refunds use own timestamp: night", round(-100 * ref[fn & fs].gmv.sum() / n.gmv.sum(), 2), "day", round(-100 * ref[~fn & fs].gmv.sum() / s[~s.night].gmv.sum(), 2))
print("Q2 total shift if refunds use own timestamp", round(ref[fs].gmv.sum() - s.ref.sum(), 2))
print("Q6 net of refunded margin (22%): day", round((s[~s.night].cm + .22 * s[~s.night].ref).mean(), 2), "night", round(((n.cm + .22 * n.ref).sum() - fixed) / len(n), 2))
naive = o.assign(raw_ts=pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z")))
naive = naive[naive.raw_ts >= L]; print("Q3 if UTC not converted", round(100 * (naive.raw_ts.dt.hour < 4).mean(), 2))
