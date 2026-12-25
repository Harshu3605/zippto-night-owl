"""Zippto Night Owl dashboard. Run: streamlit run streamlit_app.py"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import metrics as mt

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")

CARD, LINE, INK, MUTED = "#182036", "#2a3552", "#eef2fb", "#9aa6c4"
BLUE, AMBER, TEAL, RED, GREY = "#338ced", "#d28e05", "#00a888", "#eb6263", "#8b95ad"
BANDS = ["00-04 Night", "04-12 Morning", "12-17 Afternoon", "17-22 Evening", "22-24 Late evening"]
DATA = Path(__file__).parent / "app_data"

st.markdown(f"""<style>
.block-container {{padding: 3.2rem 2.5rem 2rem; max-width: 1500px;}}
.headline {{background:#1a2747; border-left:4px solid {AMBER}; border-radius:8px; padding:12px 18px; font-size:1.1rem; font-weight:600; margin-bottom:14px;}}
.kpis {{display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:16px;}}
.kpi {{background:{CARD}; border:1px solid {LINE}; border-top:3px solid var(--accent); border-radius:10px; padding:12px 14px; text-align:center;}}
.kpi .label {{color:{MUTED}; font-size:.85rem; font-weight:600;}}
.kpi .value {{font-size:1.65rem; font-weight:700; line-height:1.35;}}
.kpi .note {{color:{MUTED}; font-size:.78rem;}}
[class*="st-key-card"] {{background:{CARD}; border-radius:10px;}}
.brand {{margin-bottom:14px; font-size:1.7rem; font-weight:700; line-height:1.1;}} .brand span {{display:block; color:{AMBER}; font-size:.8rem; letter-spacing:.08em;}}
</style>""", unsafe_allow_html=True)


@st.cache_data
def load():
    return pd.read_parquet(DATA / "orders.parquet"), pd.read_parquet(DATA / "customers.parquet")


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


sign_colors = lambda v: [RED if x < 0 else BLUE for x in v]
red_if_negative = lambda v: "color: #ff8a8b" if isinstance(v, (int, float)) and v < 0 else ""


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
orders, customers = load()
CITIES = sorted(customers.city.unique())
with st.sidebar:
    st.markdown('<div class="brand">Zippto<span>NIGHT OWL</span></div>', unsafe_allow_html=True)
    page = st.radio("Page", ["Overview", "Unit economics", "Experiment"], label_visibility="collapsed")
    st.divider()
    period = st.selectbox("Period", ["Since launch", "Before launch", "All 16 weeks"])
    cities = st.multiselect("City", CITIES, placeholder="All")
    bands = st.multiselect("Hour band", BANDS, placeholder="All")
    allowed = {"Since launch": range(9, 17), "Before launch": range(1, 9), "All 16 weeks": range(1, 17)}[period]
    weeks = st.multiselect("Week", list(allowed), placeholder="All")
    group = st.selectbox("Experiment group", ["All", "Free delivery", "Control"])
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
    kpis([("Orders", group_in(s["orders"]), f"Night share {pct(s['night_share'])}", BLUE), ("GMV", f"₹{s['gmv'] / 1e7:.2f} Cr", f"₹{s['net_gmv'] / 1e7:.2f} Cr after refunds", BLUE),
          ("Average order value", rs(s["aov"]), both("aov", lambda v: rs(v, 0)), BLUE), ("Margin per order", rs(s["margin"]), both("margin", lambda v: rs(v, 0)), RED),
          ("Night repeat rate", pct(s["night_repeat"]), f"{group_in(s['night_customers'])} night customers", AMBER), ("On-time", pct(s["on_time"]), both("on_time", lambda v: pct(v, 0)), TEAL)])
    a, b = st.columns(2)
    with a:
        grain = st.segmented_control("Orders by", ["Week", "Day"], default="Week", key="grain") or "Week"
        col = "week" if grain == "Week" else "order_date"
        g = df.groupby([col, "day_night"], observed=True).size().unstack(fill_value=0)
        f = go.Figure([go.Bar(x=g.index, y=g[k], name=k, marker_color=c, hovertemplate="%{x}<br>%{y:,} orders<extra>" + k + "</extra>") for k, c in (("Day", BLUE), ("Night", AMBER)) if k in g])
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
    kpis([("Margin per order", rs(s["margin"]), f"Night {rs(nm, 0)} | Day {rs(day.get('margin'), 0)}", BLUE),
          ("Night margin per order", rs(nm), "After rider, packaging and store cost", RED, "#ff8a8b" if ok(nm) and nm < 0 else INK),
          ("Night orders per store", n1(actual), "Average per store per night", AMBER), ("Needed to break even", n1(need), "Orders per store per night", TEAL)])
    a, b = st.columns(2)
    if night["orders"]:
        with a:
            steps = [night["revenue"], -night["rider"], -night["packaging"], -night["store_cost"], night["margin"]]
            f = go.Figure(go.Waterfall(x=["Net revenue", "Rider", "Packaging", "Store cost", "Margin"], y=steps, measure=["relative"] * 4 + ["total"], text=[rs(v) for v in steps],
                                       textposition="outside", textfont_color=INK, cliponaxis=False, connector_line_color=GREY, increasing_marker_color=BLUE,
                                       decreasing_marker_color=RED, totals_marker_color=AMBER, hovertemplate="%{x}<br>%{text}<extra></extra>"))
            f.update_yaxes(visible=False, range=[min(0, night["margin"]) - 25, night["revenue"] + 18])
            chart(f, "Where the money goes on a night order", "₹ per night order")
        with b:
            one = cities[0] if len(cities) == 1 else None
            key = "store" if one else "city"
            rows = [(k, *mt.break_even(g)) for k, g in store_night.groupby(key, observed=True)]
            d = pd.DataFrame(rows, columns=[key, "actual", "need"]).sort_values("actual")
            f = go.Figure([go.Bar(y=d[key], x=d[c], name=n, orientation="h", marker_color=k, text=[n1(v) for v in d[c]], textposition="outside", textfont_color=INK, cliponaxis=False,
                                  hovertemplate="%{y}<br>%{x:.1f} orders<extra>" + n + "</extra>") for c, n, k in (("need", "Needed to break even", GREY), ("actual", "Actual", AMBER))])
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
    kpis([("Assigned users", group_in(len(users)), f"Free {group_in(sizes.get('Free delivery', 0))} | Control {group_in(sizes.get('Control', 0))}", BLUE),
          ("Night orders per user", f"{n.free:.3f}", f"Control {n.control:.3f}", GREY),
          ("Lift in night orders", f"{n.lift:+.1%}", f"95% range {n.low:+.1%} to {n.high:+.1%}", TEAL),
          ("Change in night margin per user", f"{m.lift:+.1%}", f"95% range {m.low:+.1%} to {m.high:+.1%}", RED, "#ff8a8b" if m.lift < 0 else INK)])
    st.caption("Follows the City, Week and Hour band filters. Period and Experiment group do not apply: the test always compares both groups after launch.")
    a, b = st.columns(2)
    with a:
        f = go.Figure([go.Scatter(x=w.week, y=w[c], name=k, mode="lines+markers", line=dict(color=col, width=2.5), marker_size=8,
                                  hovertemplate="Week %{x}<br>%{y:.4f} orders per user<extra>" + k + "</extra>") for c, k, col in (("control", "Control", GREY), ("free", "Free delivery", TEAL))])
        f.update_yaxes(rangemode="tozero")
        f.update_xaxes(title="Week", dtick=1)
        chart(f, "Night orders per user, by week", "All assigned users, including those who never ordered at night")
    with b:
        f = go.Figure([go.Scatter(x=[*w.week, *w.week[::-1]], y=[*w.high, *w.low[::-1]], mode="lines", fill="toself", fillcolor="rgba(0,168,136,.2)", line_width=0, name="95% range", hoverinfo="skip"),
                       go.Scatter(x=w.week, y=w.lift, name="Lift", mode="lines+markers", line=dict(color=TEAL, width=2.5), marker_size=8, customdata=w[["low", "high"]],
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
        tint = lambda v: {"▲": "color: #2fd0ae", "▼": "color: #ff8a8b"}.get(v[0], f"color: {MUTED}")
        st.dataframe(t.style.format({**dict.fromkeys(["Control", "Free delivery", "Difference"], "{:,.3f}"), **dict.fromkeys(["Lift", "95% low", "95% high"], "{:+.1%}"),
                                     "p-value": lambda v: "<0.001" if v < .001 else f"{v:.3f}"}).map(tint, subset=["Result"]), hide_index=True, height=388)


st.title({"Experiment": "Free delivery test"}.get(page, page), anchor=False)
if page != "Experiment" and df.empty:
    st.info("No orders match these filters. Clear a filter in the sidebar.")
else:
    {"Overview": overview, "Unit economics": unit_economics, "Experiment": experiment}[page]()
