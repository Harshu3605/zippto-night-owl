"""Metric definitions shared by the dashboard and its tests. No Streamlit code here."""
from math import erfc, sqrt

import pandas as pd

COSTS = ["net_revenue", "rider", "packaging", "store_cost"]


def repeat_rate(night: pd.DataFrame) -> float:
    """Share of customers with a night order who placed 2 or more."""
    n = night.customer.value_counts()
    return (n >= 2).mean() if len(n) else float("nan")


def summary(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return dict(orders=0)
    gmv = df.gmv.sum()
    rev, rider, pack, store = (df[c].sum() / n for c in COSTS)
    return dict(orders=n, gmv=gmv, net_gmv=gmv - df.refund.sum(), aov=gmv / n, revenue=rev, rider=rider, packaging=pack, store_cost=store,
                margin=rev - rider - pack - store, on_time=df.on_time.mean(), refund_rate=df.refund.sum() / gmv)


def full_summary(df: pd.DataFrame) -> dict:
    """Summary plus the night-only figures."""
    night = df[df.day_night == "Night"]
    s, m = summary(df), summary(night)
    s.update(night_orders=m["orders"], night_share=m["orders"] / s["orders"] if s["orders"] else float("nan"),
             night_margin=m.get("margin", float("nan")), night_repeat=repeat_rate(night), night_customers=night.customer.nunique())
    return s


def by(df: pd.DataFrame, key: str) -> pd.DataFrame:
    return pd.DataFrame([{key: k, **full_summary(g)} for k, g in df.groupby(key, observed=True)])


def break_even(night: pd.DataFrame) -> tuple[float, float]:
    """Night orders per store-night, and the number at which margin before store cost covers the store cost."""
    if night.empty:
        return float("nan"), float("nan")
    store_nights = night.groupby(["store", "order_date"], observed=True).ngroups
    m = summary(night)
    return len(night) / store_nights, night.store_cost.sum() / store_nights / (m["margin"] + m["store_cost"])


def _ratio(x: pd.Series, y: pd.Series | None):
    """Mean of x, or ratio of sums x/y with a delta-method variance. One row per assigned user."""
    x = x.astype(float)
    y = pd.Series(1.0, index=x.index) if y is None else y.astype(float)
    if len(x) < 2 or y.sum() == 0:
        return float("nan"), float("nan")
    r = x.sum() / y.sum()
    return r, (x - r * y).var(ddof=1) / len(x) / y.mean() ** 2


def compare(users: pd.DataFrame, num: str, den: str | None = None) -> dict:
    """Free delivery vs control: lift with a 95% interval and a two-sided p-value."""
    (a, va), (b, vb) = (_ratio(g[num], g[den] if den else None) for g in (users[users.grp == "Free delivery"], users[users.grp == "Control"]))
    nan = float("nan")
    if not (b == b and a == a) or b == 0:
        return dict(control=b, free=a, diff=nan, lift=nan, low=nan, high=nan, p=nan)
    se, rse = sqrt(va + vb), sqrt(va / b**2 + vb * a**2 / b**4)
    lift = a / b - 1
    return dict(control=b, free=a, diff=a - b, lift=lift, low=lift - 1.96 * rse, high=lift + 1.96 * rse, p=erfc(abs(a - b) / se / sqrt(2)) if se else nan)


def experiment_users(customers: pd.DataFrame, post: pd.DataFrame, pre: pd.DataFrame) -> pd.DataFrame:
    """One row per assigned user, including users who never ordered."""
    post = post.assign(cm=post.net_revenue - post.rider - post.packaging)
    night, day = post[post.day_night == "Night"], post[post.day_night == "Day"]
    cols = dict(night=night.groupby("customer").size(), night_gmv=night.groupby("customer").gmv.sum(), night_cm=night.groupby("customer").cm.sum(),
                day=day.groupby("customer").size(), all_cm=post.groupby("customer").cm.sum(),
                pre=pre.groupby("customer").size(), pre_gmv=pre.groupby("customer").gmv.sum())
    u = customers.set_index("customer").join(pd.DataFrame(cols)).fillna(dict.fromkeys(cols, 0))
    u["converted"] = (u.night > 0).astype(int)
    return u


READOUT = [
    ("Pre-launch orders per user (balance check)", "pre", None), ("Pre-launch GMV per user (balance check)", "pre_gmv", None),
    ("Night conversion", "converted", None), ("Night orders per user", "night", None), ("Night orders per night customer", "night", "converted"),
    ("Night AOV", "night_gmv", "night"), ("Night margin per order, before store cost", "night_cm", "night"),
    ("Night margin per user, before store cost", "night_cm", None), ("Day orders per user", "day", None),
    ("Total margin per user, before store cost", "all_cm", None),
]


def readout(users: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([dict(metric=m, **compare(users, n, d)) for m, n, d in READOUT])


def weekly_lift(customers: pd.DataFrame, night: pd.DataFrame, weeks: list[int]) -> pd.DataFrame:
    base = customers.set_index("customer")
    counts = night.groupby(["week", "customer"]).size()
    out = []
    for w in weeks:
        n = counts.loc[w] if w in counts.index.get_level_values(0) else pd.Series(dtype=float)
        out.append(dict(week=w, **compare(base.assign(n=n.reindex(base.index).fillna(0)), "n")))
    return pd.DataFrame(out)
