"""Bonus analysis: the effect of nights on day orders, and a 4-week forecast of night orders. No Streamlit code here."""
from math import erfc, sqrt

import numpy as np
import pandas as pd

POST = range(9, 17)
STORES = 4  # night stores in each city
FUTURE = [17, 18, 19, 20]


# ---------------------------------------------------------------- 1. day orders
def day_users(orders, customers):
    """One row per customer: day orders in the 8 weeks before and after launch, and night orders since launch."""
    day, night = orders[orders.day_night == "Day"], orders[orders.day_night == "Night"]
    u = customers.set_index("customer").join(pd.DataFrame(dict(
        pre=day[day.week < 9].groupby("customer").size(), post=day[day.week >= 9].groupby("customer").size(), night=night.groupby("customer").size())))
    u = u.fillna({"pre": 0, "post": 0, "night": 0})
    u["change"], u["night_user"] = u.post - u.pre, u.night > 0
    return u


def day_effect(u):
    """Change in day orders per customer: night customers against the rest."""
    a, b = u[u.night_user], u[~u.night_user]
    diff = a.change.mean() - b.change.mean()
    se = sqrt(a.change.var() / len(a) + b.change.var() / len(b))
    return dict(night_pre=a.pre.mean(), night_post=a.post.mean(), other_pre=b.pre.mean(), other_post=b.post.mean(), night_n=len(a), other_n=len(b),
                diff=diff, low=diff - 1.96 * se, high=diff + 1.96 * se, p=erfc(abs(diff) / se / sqrt(2)))


def day_by_frequency(u):
    g = u.assign(freq=pd.cut(u.night, [-1, 0, 1, 3, 6, 999], labels=["None", "1", "2 to 3", "4 to 6", "7 or more"])).groupby("freq", observed=True)
    return g.agg(customers=("pre", "size"), before=("pre", "mean"), after=("post", "mean"), change=("change", "mean"), se=("change", "sem")).reset_index()


def day_weekly(orders, u):
    """Day orders per customer each week for night customers and the rest."""
    d = orders[orders.day_night == "Day"]
    flag = d.customer.map(u.night_user)
    t = d.groupby(["week", flag]).size().unstack()
    return pd.DataFrame(dict(week=t.index, night=t[True].values / u.night_user.sum(), other=t[False].values / (~u.night_user).sum()))


# ---------------------------------------------------------------- 2. forecast
def weekly_nights(orders):
    n = orders[orders.day_night == "Night"]
    return n.groupby(["week", "city", "grp"]).size().rename("n").reset_index()


def _mean(k):
    return lambda y, h: np.full(h, np.mean(y[-k:]))


def _trend(y, h):
    x = np.arange(len(y))
    b, a = np.polyfit(x, np.log(y), 1)
    return np.exp(a + b * np.arange(len(y), len(y) + h))


METHODS = {"Last week repeated": _mean(1), "Average of last 2 weeks": _mean(2), "Average of last 4 weeks": _mean(4), "Average of all weeks": _mean(99), "Trend line": _trend}


def backtest(w):
    """Hide the later weeks, forecast up to 4 weeks ahead, compare. Cut-offs: weeks 11 to 15. Each test group is forecast on its own."""
    series = w.groupby(["grp", "week"]).n.sum().unstack("week")
    rows = []
    for name, f in METHODS.items():
        for cut in range(11, 16):
            h = min(4, 16 - cut)
            pred = sum(f(series.loc[g, range(9, cut + 1)].to_numpy(float), h) for g in series.index)
            real = series[list(range(cut + 1, cut + h + 1))].sum().to_numpy()
            rows += [dict(method=name, cut=cut, week=cut + i + 1, pred=p, real=r, err=p / r - 1) for i, (p, r) in enumerate(zip(pred, real))]
    return pd.DataFrame(rows)


def scores(bt):
    return bt.groupby("method").err.agg(mape=lambda e: e.abs().mean(), rmse=lambda e: sqrt((e**2).mean()), worst=lambda e: e.abs().max()).sort_values("mape").reset_index()


def forecast(orders, customers, cities=None):
    """Weekly night orders for weeks 17 to 20 under two choices. The range is 1.96 x the typical backtest error, plus counting noise (see with_range)."""
    w = weekly_nights(orders)
    sc = scores(backtest(w))
    best = sc.iloc[0]
    f = METHODS[best.method]
    users = customers.groupby(["city", "grp"]).size()
    out = []
    for city in cities or sorted(customers.city.unique()):
        t = w[w.city == city].pivot(index="week", columns="grp", values="n")
        ctl, free = (f(t[g].to_numpy(float), 4) for g in ("Control", "Free delivery"))
        for scen, y in (("Nothing changes", ctl + free), ("Fee charged to everyone", ctl * users[city].sum() / users[city]["Control"])):
            out += [dict(city=city, scenario=scen, week=k, n=v) for k, v in zip(FUTURE, y)]
    return pd.DataFrame(out), sc, best


def with_range(n, rmse, scale=1.0):
    """scale: how far the counted orders were scaled up (about 2 when only the control group is used)."""
    half = 1.96 * np.sqrt((rmse * n) ** 2 + 2 * scale * n)
    return n - half, n + half
