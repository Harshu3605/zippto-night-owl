"""Zippto Night Owl dashboard. Run: streamlit run streamlit_app.py"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ask as aq
import bonus as bn
import metrics as mt

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")

# Palette: 0A1A1A, 174D4D and C9C0B3. Chart teals are lighter tints of 174D4D so they read on the dark cards.
CARD, LINE, INK, MUTED = "#102626", "#1f4545", "#f4f1ec", "#a9b8b6"
DAY, NIGHT, FREE, RED, GREY = "#4f9a97", "#C9C0B3", "#86d1c9", "#e0705f", "#6b7b7a"
BANDS = ["00-04 Night", "04-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late evening"]
DATA = Path(__file__).parent / "app_data"

st.markdown(f"""<style>
.block-container {{padding: 3.2rem 2.5rem 2rem; max-width: 1500px;}}
.headline {{background:#174D4D; border-left:4px solid {NIGHT}; border-radius:8px; padding:12px 18px; font-size:1.1rem; font-weight:600; margin-bottom:14px;}}
.kpis {{display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:16px;}}
.kpi {{background:{CARD}; border:1px solid {LINE}; border-top:3px solid var(--accent); border-radius:10px; padding:12px 14px; text-align:center;}}
.kpi .label {{color:{MUTED}; font-size:.85rem; font-weight:600;}}
.kpi .value {{font-size:1.65rem; font-weight:700; line-height:1.35;}}
.kpi .note {{color:{MUTED}; font-size:.78rem;}}
[class*="st-key-card"] {{background:{CARD}; border-radius:10px;}}
[data-testid="stMultiSelect"]:not(:has(input:disabled)) [data-tag], [data-testid="stMultiSelect"]:not(:has(input:disabled)) [data-tag] * {{color:#0A1A1A !important;}}
.brand {{margin-bottom:14px; font-size:1.7rem; font-weight:700; line-height:1.1;}} .brand span {{display:block; color:{NIGHT}; font-size:.8rem; letter-spacing:.08em;}}
</style>""", unsafe_allow_html=True)


@st.cache_data
def load():
    return tuple(pd.read_parquet(DATA / f"{f}.parquet") for f in ("orders", "customers", "cancelled"))


# ---------------------------------------------------------------- formatting
def group_in(n: float) -> str:
    """Indian digit grouping: 1234567 -> 12,34,567."""
    s = f"{abs(round(n)):d}"
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        head, tail = head[:-2], head[-2:] + "," + tail
    return ("-" if round(n) < 0 else "") + (f"{head},{tail}" if head else tail)


ok = lambda v: v is not None and v == v
rs = lambda v, d=2: f"{'-' if v < 0 else ''}₹{abs(v):,.{d}f}" if ok(v) else "–"
rs_in = lambda v: ("-" if v < 0 else "") + "₹" + group_in(abs(v)) if ok(v) else "–"
pct = lambda v, d=1: f"{v:.{d}%}" if ok(v) else "–"
n1 = lambda v: f"{v:.1f}" if ok(v) else "–"


def kpis(items):
    """items: (label, value, note, accent[, value colour])"""
    st.markdown('<div class="kpis">' + "".join(
        f'<div class="kpi" style="--accent:{i[3]}"><div class="label">{i[0]}</div><div class="value" style="color:{i[4] if len(i) > 4 else INK}">{i[1]}</div><div class="note">{i[2]}</div></div>'
        for i in items) + "</div>", unsafe_allow_html=True)


headline = lambda s: st.markdown(f'<div class="headline">{s}</div>', unsafe_allow_html=True)


def chart(fig, title, note=None, height=330):
    with st.container(border=True, key="card " + title):
        st.markdown(f"**{title}**")
        if note:
            st.caption(note)
        fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED, size=12),
                          legend=dict(orientation="h", y=1.12, x=0, title=None), hoverlabel=dict(bgcolor=CARD, font_color=INK), bargap=.28)
        fig.update_xaxes(gridcolor=LINE, zerolinecolor=LINE)
        fig.update_yaxes(gridcolor=LINE, zerolinecolor=LINE)
        return st.plotly_chart(fig, config=dict(displayModeBar=False))


sign_colors = lambda v: [RED if x < 0 else DAY for x in v]
red_if_negative = lambda v: "color: #ff9a8a" if isinstance(v, (int, float)) and v < 0 else ""


def margin_bars(d, x, categorical=True):
    f = go.Figure(go.Bar(x=[str(v).replace(" ", "<br>", 1) for v in d[x]] if categorical else d[x], y=d.margin, marker_color=sign_colors(d.margin), text=[rs(v) for v in d.margin] if categorical else None,
                         textposition="outside", textfont_color=INK, cliponaxis=False, hovertemplate="%{x}<br>₹%{y:.2f} per order<extra></extra>"))
    f.update_yaxes(visible=not categorical, tickprefix="₹")
    return f


DETAIL = {"orders": ("Orders", group_in), "gmv": ("GMV", rs_in), "net_gmv": ("Net GMV", rs_in), "aov": ("AOV", rs), "margin": ("Margin", rs),
          "night_orders": ("Night orders", group_in), "night_share": ("Night share", pct), "night_margin": ("Night margin", rs),
          "night_repeat": ("Night repeat", pct), "on_time": ("On-time", pct), "refund_rate": ("Refund rate", lambda v: pct(v, 2))}
BUILD = {"orders": ("Orders", group_in), "aov": ("AOV", rs), "revenue": ("Net revenue", rs), "rider": ("Rider", rs), "packaging": ("Packaging", rs),
         "store_cost": ("Store cost", rs), "margin": ("Margin", rs)}


def styled(d, key, label, spec):
    t = d[[key, *spec]].rename(columns={key: label, **{k: v[0] for k, v in spec.items()}})
    neg = [v[0] for k, v in spec.items() if "margin" in k]
    return t.style.format({v[0]: v[1] for v in spec.values()}).map(red_if_negative, subset=neg)


# ---------------------------------------------------------------- filters
orders, customers, cancelled = load()
CITIES = sorted(customers.city.unique())
with st.sidebar:
    st.markdown('<div class="brand">Zippto<span>NIGHT OWL</span></div>', unsafe_allow_html=True)
    page = st.radio("Page", ["Overview", "Unit economics", "Experiment", "Day orders", "Forecast", "Ask the data"], label_visibility="collapsed")
    fixed = page in ("Day orders", "Forecast", "Ask the data")
    st.divider()
    period = st.selectbox("Period", ["Since launch", "Before launch", "All 16 weeks"], disabled=fixed)
    cities = st.multiselect("City", CITIES, placeholder="All", disabled=page == "Ask the data")
    bands = st.multiselect("Hour band", BANDS, placeholder="All", disabled=fixed)
    allowed = {"Since launch": range(9, 17), "Before launch": range(1, 9), "All 16 weeks": range(1, 17)}[period]
    weeks = st.multiselect("Week", list(allowed), placeholder="All", disabled=fixed)
    group = st.selectbox("Experiment group", ["All", "Free delivery", "Control"], disabled=fixed)
    st.caption("Clean delivered orders. Night = 00:00 to 04:00 IST. Launched 28 Sep 2026 (week 9).")

# Store-night volume ignores the hour and group filters: a store-night is one unit of fixed cost.
base = orders[orders.week.isin(weeks or allowed)]
if cities:
    base = base[base.city.isin(cities)]
df = base[base.hour_band.isin(bands)] if bands else base
if group != "All":
    df = df[df.grp == group]
store_night = base[base.day_night == "Night"]


def overview():
    s = mt.full_summary(df)
    night, day = mt.summary(df[df.day_night == "Night"]), mt.summary(df[df.day_night == "Day"])
    both = lambda k, f: f"Night {f(night.get(k))} | Day {f(day.get(k))}"
    if night["orders"]:
        actual, need = mt.break_even(store_night)
        m = night["margin"]
        headline(f"Each night order {'loses' if m < 0 else 'earns'} {rs(abs(m))}. Stores get {actual:.0f} orders a night and need {need:.0f} to break even.")
    else:
        headline("No night orders in this selection.")
    kpis([("Orders", group_in(s["orders"]), f"Night share {pct(s['night_share'])}", DAY), ("GMV", f"₹{s['gmv'] / 1e7:.2f} Cr", f"₹{s['net_gmv'] / 1e7:.2f} Cr after refunds", DAY),
          ("Average order value", rs(s["aov"]), both("aov", lambda v: rs(v, 0)), DAY), ("Margin per order", rs(s["margin"]), both("margin", lambda v: rs(v, 0)), RED),
          ("Night repeat rate", pct(s["night_repeat"]), f"{group_in(s['night_customers'])} night customers", NIGHT), ("On-time", pct(s["on_time"]), both("on_time", lambda v: pct(v, 0)), FREE)])
    a, b = st.columns(2)
    with a:
        grain = st.segmented_control("Orders by", ["Week", "Day"], default="Week", key="grain") or "Week"
        col = "week" if grain == "Week" else "order_date"
        g = df.groupby([col, "day_night"], observed=True).size().unstack(fill_value=0)
        f = go.Figure([go.Bar(x=g.index, y=g[k], name=k, marker_color=c, hovertemplate="%{x}<br>%{y:,} orders<extra>" + k + "</extra>") for k, c in (("Day", DAY), ("Night", NIGHT)) if k in g])
        f.update_layout(barmode="stack")
        f.update_xaxes(title=grain, dtick=1 if grain == "Week" else None)
        chart(f, f"Orders by {grain.lower()}", "Night orders sit on top of day orders")
    with b:
        grain = st.segmented_control("Margin by", ["Hour band", "Hour"], default="Hour band", key="mgrain") or "Hour band"
        col = "hour_band" if grain == "Hour band" else "hour"
        d = pd.DataFrame([{col: k, **mt.summary(g)} for k, g in df.groupby(col, observed=True)])
        chart(margin_bars(d, col, grain == "Hour band"), f"Margin per order by {grain.lower()}", "₹ per order. Red loses money")
    with st.container(border=True, key="card cities"):
        st.markdown("**City and store detail**")
        st.caption("Click the box at the left of a city to see its stores. Margins are ₹ per order")
        c = mt.by(df, "city")
        pick = st.dataframe(styled(c, "city", "City", DETAIL), hide_index=True, on_select="rerun", selection_mode="single-row", key="city_table", height=35 * (len(c) + 1) + 18).selection.rows
        if pick and pick[0] < len(c):
            city = c.city[pick[0]]
            st.markdown(f"**Stores in {city}**")
            st.caption("A store's repeat rate counts repeat orders at that same store, so it is lower than the city's")
            st.dataframe(styled(mt.by(df[df.city == city], "store"), "store", "Store", DETAIL), hide_index=True, key="store_table")


def unit_economics():
    s, night = mt.summary(df), mt.summary(df[df.day_night == "Night"])
    day = mt.summary(df[df.day_night == "Day"])
    actual, need = mt.break_even(store_night)
    if night["orders"]:
        headline(f"A night order makes {rs(night['margin'] + night['store_cost'])} before store cost, then store cost takes {rs(night['store_cost'])}.")
    else:
        headline("No night orders in this selection.")
    nm = night.get("margin")
    kpis([("Margin per order", rs(s["margin"]), f"Night {rs(nm, 0)} | Day {rs(day.get('margin'), 0)}", DAY),
          ("Night margin per order", rs(nm), "After rider, packaging and store cost", RED, "#ff9a8a" if ok(nm) and nm < 0 else INK),
          ("Night orders per store", n1(actual), "Average per store per night", NIGHT), ("Needed to break even", n1(need), "Orders per store per night", FREE)])
    a, b = st.columns(2)
    if night["orders"]:
        with a:
            steps = [night["revenue"], -night["rider"], -night["packaging"], -night["store_cost"], night["margin"]]
            f = go.Figure(go.Waterfall(x=["Net revenue", "Rider", "Packaging", "Store cost", "Margin"], y=steps, measure=["relative"] * 4 + ["total"], text=[rs(v) for v in steps],
                                       textposition="outside", textfont_color=INK, cliponaxis=False, connector_line_color=GREY, increasing_marker_color=DAY,
                                       decreasing_marker_color=RED, totals_marker_color=NIGHT, hovertemplate="%{x}<br>%{text}<extra></extra>"))
            f.update_yaxes(visible=False, range=[min(0, night["margin"]) - 25, night["revenue"] + 18])
            chart(f, "Where the money goes on a night order", "₹ per night order")
        with b:
            one = cities[0] if len(cities) == 1 else None
            key = "store" if one else "city"
            rows = [(k, *mt.break_even(g)) for k, g in store_night.groupby(key, observed=True)]
            d = pd.DataFrame(rows, columns=[key, "actual", "need"]).sort_values("actual")
            f = go.Figure([go.Bar(y=d[key], x=d[c], name=n, orientation="h", marker_color=k, text=[n1(v) for v in d[c]], textposition="outside", textfont_color=INK, cliponaxis=False,
                                  hovertemplate="%{y}<br>%{x:.1f} orders<extra>" + n + "</extra>") for c, n, k in (("need", "Needed to break even", GREY), ("actual", "Actual", NIGHT))])
            f.update_layout(legend_traceorder="reversed")
            f.update_xaxes(visible=False)
            chart(f, "Night orders per store vs break-even", f"Per store per night, stores in {one}" if one else "Per store per night. Filter to one city to see its stores")
    a, b = st.columns([2, 3])
    with a:
        d = pd.DataFrame([dict(hour=k, **mt.summary(g)) for k, g in df.groupby("hour")])
        f = margin_bars(d, "hour", False)
        f.update_xaxes(title="Hour (IST)", dtick=4)
        chart(f, "Margin per order by hour", "₹ per order. No orders from 04:00 to 06:00")
    with b, st.container(border=True, key="card build"):
        st.markdown("**Margin build-up**")
        st.caption("₹ per order. Refunds are not deducted")
        level = st.segmented_control("Break down by", ["Hour band", "City", "Hour band and city", "Store"], default="Hour band", key="build") or "Hour band"
        src = df.assign(both=df.hour_band.astype(str) + " · " + df.city.astype(str)) if level == "Hour band and city" else df
        key = {"Hour band": "hour_band", "City": "city", "Hour band and city": "both", "Store": "store"}[level]
        st.dataframe(styled(mt.by(src, key), key, level, BUILD), hide_index=True, height=230)


def experiment():
    # The test only exists after launch and always needs both groups, so those two filters do not apply here.
    wk = [w for w in (weeks or range(9, 17)) if w >= 9]
    if not wk:
        headline("The experiment started in week 9. Choose weeks 9 to 16.")
        return
    cust = customers[customers.city.isin(cities)] if cities else customers
    pool = orders[orders.city.isin(cities)] if cities else orders
    post = pool[pool.week.isin(wk)]
    if bands:
        post = post[post.hour_band.isin(bands)]
    night = post[post.day_night == "Night"]
    if night.empty:
        headline("No night orders in this selection. Clear the hour band filter.")
        return
    users = mt.experiment_users(cust, post, pool[pool.week < 9])
    r, w = mt.readout(users), mt.weekly_lift(cust, night, wk)
    first, last = w.iloc[0], w.iloc[-1]
    where = " and ".join(cities) if cities else "all cities"
    if len(w) > 1:
        headline(f"Free delivery changed night orders by {first.lift:+.0%} in week {first.week:.0f} and {round(last.lift, 2) + 0:+.0%} in week {last.week:.0f} ({where}).".replace("+0%", "0%"))
    else:
        headline(f"Free delivery changed night orders by {first.lift:+.0%} in week {first.week:.0f} ({where}).")
    n = r[r.metric == "Night orders per user"].iloc[0]
    m = r[r.metric == "Night margin per user, before store cost"].iloc[0]
    sizes = users.grp.value_counts()
    kpis([("Assigned users", group_in(len(users)), f"Free {group_in(sizes.get('Free delivery', 0))} | Control {group_in(sizes.get('Control', 0))}", DAY),
          ("Night orders per user", f"{n.free:.3f}", f"Control {n.control:.3f}", GREY),
          ("Lift in night orders", f"{n.lift:+.1%}", f"95% range {n.low:+.1%} to {n.high:+.1%}", FREE),
          ("Change in night margin per user", f"{m.lift:+.1%}", f"95% range {m.low:+.1%} to {m.high:+.1%}", RED, "#ff9a8a" if m.lift < 0 else INK)])
    st.caption("Follows the City, Week and Hour band filters. Period and Experiment group do not apply: the test always compares both groups after launch.")
    a, b = st.columns(2)
    with a:
        f = go.Figure([go.Scatter(x=w.week, y=w[c], name=k, mode="lines+markers", line=dict(color=col, width=2.5), marker_size=8,
                                  hovertemplate="Week %{x}<br>%{y:.4f} orders per user<extra>" + k + "</extra>") for c, k, col in (("control", "Control", GREY), ("free", "Free delivery", FREE))])
        f.update_yaxes(rangemode="tozero")
        f.update_xaxes(title="Week", dtick=1)
        chart(f, "Night orders per user, by week", "All assigned users, including those who never ordered at night")
    with b:
        f = go.Figure([go.Scatter(x=[*w.week, *w.week[::-1]], y=[*w.high, *w.low[::-1]], mode="lines", fill="toself", fillcolor="rgba(134,209,201,.18)", line_width=0, name="95% range", hoverinfo="skip"),
                       go.Scatter(x=w.week, y=w.lift, name="Lift", mode="lines+markers", line=dict(color=FREE, width=2.5), marker_size=8, customdata=w[["low", "high"]],
                                  hovertemplate="Week %{x}<br>%{y:.1%} (%{customdata[0]:.1%} to %{customdata[1]:.1%})<extra></extra>")])
        f.add_hline(y=0, line_color=MUTED, line_width=1)
        f.update_yaxes(tickformat=".0%")
        f.update_xaxes(title="Week", dtick=1)
        chart(f, "Weekly lift with 95% range", "If the band touches 0%, that week's lift may be chance")
    with st.container(border=True, key="card readout"):
        st.markdown("**Full experiment readout**")
        st.caption("Margins in ₹, before the fixed store cost. Result needs p below 0.05. Ten metrics are tested, so treat p-values near 0.05 with care")
        r.insert(1, "Result", ["No clear change" if not p < .05 else "▲ Higher" if x > 0 else "▼ Lower" for p, x in zip(r.p, r.lift)])
        t = r.rename(columns=dict(metric="Metric", control="Control", free="Free delivery", diff="Difference", lift="Lift", low="95% low", high="95% high", p="p-value"))
        tint = lambda v: {"▲": "color: #86d1c9", "▼": "color: #ff9a8a"}.get(v[0], f"color: {MUTED}")
        st.dataframe(t.style.format({**dict.fromkeys(["Control", "Free delivery", "Difference"], "{:,.3f}"), **dict.fromkeys(["Lift", "95% low", "95% high"], "{:+.1%}"),
                                     "p-value": lambda v: "<0.001" if v < .001 else f"{v:.3f}"}).map(tint, subset=["Result"]), hide_index=True, height=388)


def day_orders():
    pool = orders[orders.city.isin(cities)] if cities else orders
    u = bn.day_users(pool, customers[customers.city.isin(cities)] if cities else customers)
    e, w, fr = bn.day_effect(u), bn.day_weekly(pool, u), bn.day_by_frequency(u)
    x = mt.compare(u, "post")
    clear = not e["low"] < 0 < e["high"]
    headline(("Night customers changed their day orders compared with everyone else." if clear else "No sign that nights lift day orders. Night customers order as much by day as they did before launch.") + (f" ({' and '.join(cities)})" if cities else ""))
    kpis([("Night customers", group_in(e["night_n"]), f"{group_in(e['other_n'])} never ordered at night", NIGHT),
          ("Day orders before launch", f"{e['night_pre']:.2f}", "Per night customer, 8 weeks", DAY), ("Day orders after launch", f"{e['night_post']:.2f}", "Per night customer, 8 weeks", DAY),
          ("Change against others", f"{e['diff']:+.3f}", f"95% range {e['low']:+.3f} to {e['high']:+.3f}", GREY),
          ("Free delivery test", f"{x['lift']:+.1%}", f"Day orders, 95% range {x['low']:+.1%} to {x['high']:+.1%}", FREE)])
    st.caption("Only the City filter applies on this page.")
    a, b = st.columns(2)
    with a:
        f = go.Figure([go.Scatter(x=w.week, y=w[c], name=k, mode="lines+markers", line=dict(color=col, width=2.5), marker_size=7, hovertemplate="Week %{x}<br>%{y:.3f} day orders<extra>" + k + "</extra>")
                       for c, k, col in (("other", "Never ordered at night", GREY), ("night", "Ordered at night", NIGHT))])
        f.add_vline(x=8.5, line_color=MUTED, line_dash="dot", annotation_text="Nights launch", annotation_font_color=MUTED, annotation_position="bottom right")
        f.update_yaxes(rangemode="tozero")
        f.update_xaxes(title="Week", dtick=1, range=[.5, 16.5])
        chart(f, "Day orders per customer, by week", "Both groups stay level after nights launch")
    with b:
        f = go.Figure(go.Scatter(x=fr.freq.astype(str), y=fr.change, mode="markers", marker=dict(color=NIGHT, size=11), error_y=dict(array=1.96 * fr.se, color=MUTED, thickness=1.5, width=6),
                                 customdata=fr.customers, hovertemplate="%{x} night orders<br>%{y:+.3f} day orders<br>%{customdata:,} customers<extra></extra>"))
        f.add_hline(y=0, line_color=MUTED, line_width=1)
        f.update_xaxes(title="Night orders since launch", type="category")
        chart(f, "Change in day orders, by number of night orders", "Per customer, 8 weeks after launch minus 8 weeks before, with 95% range")
    st.caption("Customers chose for themselves whether to order at night, so this comparison alone cannot prove cause. The free delivery test was random, and it also shows no clear change in day orders.")


def forecast_page():
    f, sc, best = bn.forecast(orders, customers, cities or None)
    hist = bn.weekly_nights(orders)
    hist = (hist[hist.city.isin(cities)] if cities else hist).groupby("week").n.sum()
    where = " and ".join(cities) if cities else "all cities"
    scen = st.segmented_control("Free delivery", ["Nothing changes", "Fee charged to everyone"], default="Nothing changes", key="scenario") or "Nothing changes"
    scale = 2.0 if scen != "Nothing changes" else 1.0
    t = f[f.scenario == scen].groupby("week").n.sum()
    lo, hi = bn.with_range(t, best.rmse, scale)
    headline(f"Expect about {group_in(t.iloc[0])} night orders a week from 23 November to 20 December ({where}).")
    stores = bn.STORES * (len(cities) or len(CITIES))
    kpis([("Next 4 weeks", group_in(t.sum()), f"Range {group_in(lo.sum())} to {group_in(hi.sum())}", NIGHT), ("Last 4 weeks", group_in(hist.loc[13:16].sum()), "Actual night orders", DAY),
          ("Per store per night", n1(t.iloc[0] / 7 / stores), f"{stores} night stores", FREE), ("Typical forecast error", pct(best.mape), "When tested on past weeks", GREY)])
    st.caption("Only the City filter applies on this page. “Fee charged to everyone” scales up the customers who already pay the ₹25 night fee.")
    a, b = st.columns([3, 2])
    with a:
        x = [16, *t.index]
        g = go.Figure([go.Scatter(x=[*x, *x[::-1]], y=[hist[16], *hi, *lo[::-1], hist[16]], mode="lines", fill="toself", fillcolor="rgba(201,192,179,.18)", line_width=0, name="Likely range", hoverinfo="skip"),
                       go.Scatter(x=hist.index, y=hist, name="Actual", mode="lines+markers", line=dict(color=DAY, width=2.5), marker_size=8, hovertemplate="Week %{x}<br>%{y:,.0f} night orders<extra>Actual</extra>"),
                       go.Scatter(x=x, y=[hist[16], *t], name="Forecast", mode="lines+markers", line=dict(color=NIGHT, width=2.5, dash="dot"), marker_size=8, hovertemplate="Week %{x}<br>%{y:,.0f} night orders<extra>Forecast</extra>")])
        g.update_yaxes(rangemode="tozero")
        g.update_xaxes(title="Week", dtick=1)
        chart(g, "Night orders by week", "Weeks 17 to 20 are the forecast")
    with b, st.container(border=True, key="card methods"):
        st.markdown("**How the method was chosen**")
        st.caption("Later weeks were hidden and forecast from earlier ones, using all cities. The smallest error wins")
        m = sc[["method", "mape", "worst"]].rename(columns=dict(method="Method", mape="Average error", worst="Largest error"))
        st.dataframe(m.style.format({"Average error": "{:.1%}", "Largest error": "{:.1%}"}), hide_index=True)
        st.caption("Only 8 weeks of night orders exist. The forecast cannot know about festivals, holidays or new offers.")
    with st.container(border=True, key="card plan"):
        st.markdown("**Weekly plan by city**")
        st.caption("Night orders per week in weeks 17 to 20. No weekday pattern was found, so spread each week evenly")
        p = f[f.week == 17].pivot(index="city", columns="scenario", values="n").reset_index()
        p["per"] = p["Fee charged to everyone"] / 7 / bn.STORES
        post = orders[(orders.week >= 9) & (orders.day_night == "Night") & (orders.grp == "Control")]
        cm = post.assign(cm=post.net_revenue - post.rider - post.packaging).groupby("city").cm.mean()
        p["need"] = [2300 / cm[c] for c in p.city]
        p = p[["city", "Nothing changes", "Fee charged to everyone", "per", "need"]].rename(columns=dict(city="City", per="Orders per store per night, with fee", need="Needed to break even, with fee"))
        st.dataframe(p.style.format({"Nothing changes": group_in, "Fee charged to everyone": group_in, "Orders per store per night, with fee": n1, "Needed to break even, with fee": n1}), hide_index=True)


def ask_page():
    st.caption("Ask in English or Hinglish. This chat follows fixed rules and does not use an AI model. If it does not understand a question, it says so. The sidebar filters do not apply here.")
    log = st.session_state.setdefault("log", [])
    cols = st.columns(4)
    for i, q in enumerate(aq.EXAMPLES):
        if cols[i % 4].button(q, key=f"ex{i}", width="stretch"):
            log.append((q, aq.ask(q, orders, customers, cancelled)))
    if typed := st.chat_input("For example: AOV by city at night", max_chars=200):
        log.append((typed, aq.ask(typed, orders, customers, cancelled)))
    del log[:-20]
    for i, (q, a) in reversed(list(enumerate(log))):
        with st.container(border=True, key=f"card answer {i}"):
            st.markdown("**You asked**")
            st.text(q)
            st.markdown(a.text)
            if a.read_as:
                st.caption("Read as: " + a.read_as)
            if a.table is not None:
                st.dataframe(a.table.style.format(a.fmt), hide_index=True, key=f"answer table {i}")


st.title({"Experiment": "Free delivery test", "Day orders": "Do nights lift day orders?", "Forecast": "Night forecast: next 4 weeks"}.get(page, page), anchor=False)
if page != "Experiment" and not fixed and df.empty:
    st.info("No orders match these filters. Clear a filter in the sidebar.")
else:
    {"Overview": overview, "Unit economics": unit_economics, "Experiment": experiment, "Day orders": day_orders, "Forecast": forecast_page, "Ask the data": ask_page}[page]()
