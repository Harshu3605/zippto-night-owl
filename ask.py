"""Ask the data: turns a plain question (English or Hinglish) into a query on the clean orders.

Rules, not an AI model: every answer comes from metrics.py or bonus.py. Words it does not know are reported, never guessed.
"""
import re
from dataclasses import dataclass, field

import pandas as pd

import bonus as bn
import metrics as mt

CITY = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
BAND = {"morning": "04-12 Morning", "subah": "04-12 Morning", "afternoon": "12-17 Afternoon", "dopahar": "12-17 Afternoon", "late evening": "22-24 Late evening",
        "evening": "17-22 Evening", "shaam": "17-22 Evening"}
# metric key: (pattern, label, format). The first match wins, so specific ones come first.
METRICS = {
    "cancel_rate": (r"cancel\w* (orders? )?(rate|share|%|percent|percentage)|(rate|share|percent|percentage|%) (of )?(orders? )?(are |were |got )?cancel\w*", "Cancellation rate", "pct"),
    "cancelled": (r"cancel\w*", "Cancelled orders", "int"),
    "effect": (r"(night|raat)\b.*\b(more|zyada|increase|affect|effect|asar)\b.*\b(day|din)\b|(day|din)\b.*\b(effect|asar|impact)\b", "Effect of nights on day orders", ""),
    "forecast": (r"forecast|predict\w*|next (4|four)? ?weeks?|agle|aage|future", "Forecast night orders", ""),
    "lift": (r"lift|experiment|free delivery (work\w*|help\w*|effect|impact|asar)|(effect|impact|asar) (of|ka) free delivery", "Free delivery test", ""),
    "break_even": (r"break ?even|orders? per store( per night)?", "Night orders per store per night", "n1"),
    "refund_rate": (r"refund\w* ?(rate|share|%|percent)?", "Refund rate", "pct"),
    "repeat": (r"repeat\w*|come back|wapas|dobara|retention", "Repeat rate", "pct"),
    "on_time": (r"on ?time|late deliver\w*|late orders?|samay|time par", "On-time", "pct"),
    "total_margin": (r"total (contribution )?(margin|profit|loss)|kul (margin|profit|munafa|loss|nuksan)", "Total margin", "inr"),
    "margin": (r"(contribution )?margins?|profit\w*|loss(es)?|loses?|losing|munafa|nuksan|ghata|ghaate|kamai|earns?|make money|burn\w*( cash)?", "Margin per order", "rs"),
    "aov": (r"aov|gmv per order|(average|avg|mean) gmv|average order( value)?|avg order( value)?|basket( size)?|order value", "Average order value", "rs"),
    "net_gmv": (r"net gmv|net sales|sales after refunds?", "Net GMV", "inr"),
    "gmv": (r"gmv|sales|bikri|revenue", "GMV", "inr"),
    "share": (r"(night )?share( of orders)?|hissa", "Night share of orders", "pct"),
    "customers": (r"customers?|users?|grahak", "Customers who ordered", "int"),
    "orders": (r"orders?|demand|volume", "Orders", "int"),
}
GROUP = {"city": (r"cit(y|ies)|shehar|shahar", "City"), "week": (r"(by|per|each|every|which|har|kis|kaunse|highest|lowest) (week|hafte|hafta)|weekly|week ?wise|trend|week by week", "Week"),
         "store": (r"stores?", "Store"), "hour_band": (r"hour ?bands?|time of day", "Hour band"), "hour": (r"hours?|hourly|ghante|ghanta", "Hour"),
         "grp": (r"(by|each|both) (experiment )?groups?|groups", "Experiment group")}
FILLER = set("""a an the is are was were be do did does has have had what whats which who how many much show tell me give of in on at for to from by per and or vs versus with it this that there i we our us
please average avg total number count rate value all each every most least best worst highest lowest top bottom max min maximum minimum biggest largest smallest bada chhota kharab more less zyada kam sabse sab kya kitna kitne kitni kitnaa
kaun kaunsa kaunsi kaunse kis hai hain ho tha the thi ka ki ke ko mein me se par aur ya batao bata dikhao mujhe zyaada compare comparison between across order orders place placed
delivered delivery since after before launch week weeks hafta hafte last pichhle night nights raat day days din daytime free control group experiment paid fee fees waived cities city shehar store stores hour hours
hue hui hua gaye ordered got placed come comes aate aata aati hote hota one single make get got happening big good bad percent percentage data zippto during also too only sirf har had wise""".split())
HARD = r"\b(why|kyun|kyon|except|excluding|without|not|nahi|chhodkar|other than|should|correlat\w*|yesterday|today|kal|aaj|month\w*|mahin\w*|january|february|march|april|may|june|july|august|september|october|november|december|monday|tuesday|wednesday|thursday|friday|saturday|sunday|weekends?|rider\w*|promo\w*|discount\w*)\b"
LOW = r"lowest|least|worst|bottom|minimum|min|smallest|sabse (kam|kharab|chhota)"
HIGH = r"highest|most|best|top|biggest|largest|maximum|max|sabse"
# Everyday words, rewritten into words the rules below know.
SYNONYMS = [(r"times? of (the )?day", "hour band"), (r"quietest|slowest", "lowest"), (r"most expensive|costliest|sabse (mehenga|mehnga|mahanga)", "highest value"), (r"cheapest|least expensive|sabse sasta", "lowest value"),
            (r"peak|busiest|rush|busy", "highest"), (r"(order )?(price|keemat|kimat|daam)( of (an? )?orders?)?", "order value"),
            (r"(highest|lowest) value orders?", r"\1 order value"), (r"(what|which|kis|kaunsa|kaunse) (time|samay)", "which hour"),
            (r"(highest|lowest|sabse zyada|sabse kam) (orders? )?(time|times|samay)", r"\1 orders hour")]
EXAMPLES = ["Margin per night order by city", "Which store loses the most at night?", "On-time % for night vs day", "Hyderabad mein raat ke kitne orders?", "Night orders by week in Mumbai",
            "Did free delivery work?", "Do night users order more by day?", "Forecast the next 4 weeks"]


@dataclass
class Answer:
    text: str
    read_as: str = ""
    table: pd.DataFrame | None = None
    fmt: dict = field(default_factory=dict)
    chart: tuple | None = None  # (x column, y column)
    ok: bool = True


def inr(v):
    a, s = abs(v), "-" if v < 0 else ""
    return f"{s}₹{a / 1e7:.2f} crore" if a >= 1e7 else f"{s}₹{a / 1e5:.2f} lakh" if a >= 1e5 else f"{s}₹{a:,.0f}"


def show(v, kind):
    if v is None or v != v:
        return "–"
    return {"pct": lambda: f"{v:.1%}", "rs": lambda: f"{'-' if v < 0 else ''}₹{abs(v):,.2f}", "inr": lambda: inr(v), "n1": lambda: f"{v:.1f}", "int": lambda: f"{v:,.0f}"}[kind]()


def value(df, key):
    """One metric for one slice of orders."""
    if key == "cancelled":
        return df.cancelled.sum()
    if key == "cancel_rate":
        return df.cancelled.mean()
    night = df[df.day_night == "Night"]
    if key == "break_even":
        return mt.break_even(night)[0]
    if key == "repeat":
        return mt.repeat_rate(df)
    if key == "share":
        return len(night) / len(df) if len(df) else float("nan")
    if key == "customers":
        return df.customer.nunique()
    s = mt.summary(df)
    if key == "total_margin":
        return s["margin"] * s["orders"] if s["orders"] else float("nan")
    return s.get(key, float("nan"))


def sorry(why):
    return Answer(f"{why} You can also try an example question.", ok=False)


def ask(q, orders, customers, cancelled=None):
    """cancelled: cancelled orders, which are not part of the clean orders. Used only for cancellation questions."""
    t = " " + re.sub(r"\s+", " ", re.sub(r"[^\w%\s]", " ", q.lower().replace("on-time", "on time").replace("break-even", "break even"))).strip() + " "
    for a, b in SYNONYMS:
        t = re.sub(rf"\b(?:{a})(?!\w)", b, t)
    has = lambda p: re.search(rf"\b(?:{p})(?!\w)", t)
    if not t.strip():
        return sorry("Please type a question.")
    key = next((k for k, v in METRICS.items() if has(v[0])), None)

    # Anything the rules cannot express must stop the answer, not be dropped quietly.
    hard = re.search(HARD, t)
    if hard:
        return sorry(f"I cannot handle “{hard[1]}” questions. I can only look up numbers, not explain causes or use fields outside this dashboard.")
    crowd = re.search(r"\b(peak|busiest|rush|busy|quietest)\b", q.lower())
    if key is None and has(f"{HIGH}|{LOW}") and (has(GROUP["hour"][0]) or crowd and has("|".join(GROUP[g][0] for g in ("hour_band", "store", "city")) + "|weeks?")):
        key = "orders"
    if key is None:
        return sorry("I could not find a metric in that question.")
    # Phrases that would otherwise be read as something else.
    if key not in ("effect", "forecast", "lift"):
        if has(r"(per|a|each|every|by|which) day(?! orders?)|daily|har din"):
            return sorry("I cannot split by calendar day. The Overview page has a chart by day.")
        if has(r"per (customer|user)"):
            return sorry("I cannot work out figures per customer. The Experiment page has orders per user.")
        if key in ("cancelled", "cancel_rate"):
            if cancelled is None:
                return sorry("I do not have cancelled orders here.")
            if has("value|aov|average|avg|mean|refund\\w*"):
                return sorry("For cancelled orders I only have the count and the rate.")
            if key == "cancelled" and ("%" in t or has("rate|percent|percentage|share")):
                key = "cancel_rate"
            orders = pd.concat([orders.assign(cancelled=False), cancelled.assign(cancelled=True)], ignore_index=True)
        if key == "refund_rate" and has(r"how many|count|number|amount|kitne"):
            return sorry("I only have refunds as a share of GMV. Ask for the refund rate.")
        if key == "customers" and has(METRICS["orders"][0]):
            return sorry("I see both orders and customers. Please ask about one of them.")
        if key in ("orders", "customers", "net_gmv") and has("average|avg|mean"):
            return sorry("I can give totals for that, not averages.")
        if key in ("orders", "customers") and ("%" in t or has("percent|percentage")):
            if key == "customers" or not has("nights?|raat"):
                return sorry("The only share of orders I know is the night share.")
            key = "share"
    rest = t
    for p in [METRICS[key][0], *([r"cancel\w*"] if key == "cancel_rate" else []), *(v[0] for v in GROUP.values()), *CITY, *BAND]:
        rest = re.sub(rf"\b(?:{p})(?!\w)", " ", rest)
    unknown = [w for w in re.findall(r"[a-z_]+", rest) if w not in FILLER]
    if unknown:
        return sorry(f"I do not know the word{'s' if len(unknown) > 1 else ''} “{', '.join(unknown)}”, so I will not guess.")

    cities = sorted({v for k, v in CITY.items() if has(k)})
    if key == "effect":
        return effect(orders, customers, cities)
    if key == "forecast":
        return forecast(orders, customers, cities)
    if key == "lift":
        return lift(orders, customers, cities)

    # ---- filters
    df, parts, groups = orders, [], []
    both_periods = has(r"before (and|vs|versus) after")
    nums = [int(x) for x in re.findall(r"\d+", t)]
    m = re.search(r"\b(?:weeks?|hafte|hafta) (\d+)(?: ?(to|and|aur|se|vs) ?(\d+))?", t)
    if both_periods:
        groups.append("period")
        parts.append("before and since launch")
    elif m:
        a, b = int(m[1]), int(m[3] or m[1])
        wk = [a, b] if m[2] in ("and", "aur", "vs") else list(range(min(a, b), max(a, b) + 1))
        if min(wk) < 1 or max(wk) > 16:
            return sorry("The data covers weeks 1 to 16.")
        nums = [x for x in nums if x not in (a, b)]
        df = df[df.week.isin(wk)]
        parts.append(f"week {a}" if a == b else f"weeks {a} {'and' if len(wk) == 2 and m[2] in ('and', 'aur', 'vs') else 'to'} {b}")
        if m[2] in ("and", "aur", "vs"):
            groups.append("week")
    elif has(r"last week|pichhle (hafte|hafta)"):
        df = df[df.week == 16]
        parts.append("week 16, the last in the data")
    elif has(r"before( the)? launch|launch se pehle"):
        df = df[df.week < 9]
        parts.append("before launch")
    elif has(r"all 16 weeks|all weeks|overall period|16 weeks"):
        nums = [x for x in nums if x != 16]
        parts.append("all 16 weeks")
    else:
        df = df[df.week >= 9]
        parts.append("since launch")
    if nums:
        return sorry(f"I am not sure what “{nums[0]}” means here. I understand week numbers, such as “week 12”.")

    if cities:
        df = df[df.city.isin(cities)]
        parts.append(" and ".join(cities))
    is_night, is_day = has("nights?|raat|midnight"), has("day|days|din|daytime")
    band = next((v for k, v in BAND.items() if has(k)), None)
    if band and (is_night or is_day):
        return sorry("Please ask for one time of day at a time.")
    if key in ("share", "break_even"):
        parts.append("night compared with all orders" if key == "share" else "night orders")
    elif band:
        df = df[df.hour_band == band]
        parts.append(f"{band} hours")
    elif is_night and is_day:
        groups.append("day_night")
        parts.append("night and day")
    elif is_night or is_day or key == "repeat":
        w = "Day" if is_day else "Night"
        df = df[df.day_night == w]
        parts.append(f"{w.lower()} orders")
    else:
        parts.append("day and night together")
    is_free, is_ctl = has("free delivery|free|waived"), has("control|paid (the )?fee")
    if is_free and is_ctl:
        groups.append("grp")
    elif is_free or is_ctl:
        g = "Free delivery" if is_free else "Control"
        df = df[df.grp == g]
        parts.append(f"{g} group")

    # ---- breakdown
    picked = next((k for k, v in GROUP.items() if k != "city" and has(v[0]) and not (k == "store" and key == "break_even" and not has("which store|by store|each store"))), None)
    if m and picked == "week":
        picked = None if len(set(df.week)) < 3 else picked
    if picked:
        groups.append(picked)
    if (has(GROUP["city"][0]) and len(cities) != 1) or len(cities) > 1:
        groups.append("city")
    groups = list(dict.fromkeys(groups))[:2]
    if df.empty:
        return Answer("No orders match that question.", " · ".join(parts), ok=False)

    label, kind = METRICS[key][1:]
    label = {("repeat", False): "Repeat rate", ("orders", True): "Night orders"}.get((key, bool(is_night and not is_day)), label)
    read = f"{label} · " + " · ".join(parts)
    if not groups:
        if has(f"{LOW}|{HIGH}"):
            # "Highest order value" means one order. For anything else, highest needs something to compare.
            if key in ("aov", "gmv") and has("order") and not has("average|avg|aov|mean"):
                least = has(LOW)
                x = df.loc[df.gmv.idxmin() if least else df.gmv.idxmax()]
                return Answer(f"The {'smallest' if least else 'largest'} single order was **{show(x.gmv, 'rs')}** ({x.city}, week {x.week}). The average order is **{show(df.gmv.mean(), 'rs')}**.",
                              f"{'Smallest' if least else 'Largest'} single order by GMV · " + " · ".join(parts))
            return sorry("Highest or lowest by what? Add “by city”, “by store”, “by week” or “by hour”.")
        v = value(df, key)
        text = f"{label}: **{show(v, kind)}**"
        if key == "cancelled":
            text += f", which is **{df.cancelled.mean():.1%}** of orders placed."
            if parts == ["since launch", "day and night together"]:
                text += f" Over all 16 weeks, including before launch, there were **{len(cancelled):,}**."
        if key == "cancel_rate":
            text += f" of orders placed ({df.cancelled.sum():,} of {len(df):,})."
        if key == "break_even":
            text = f"Stores get **{v:.1f}** night orders a night and need **{mt.break_even(df[df.day_night == 'Night'])[1]:.1f}** to break even."
        return Answer(text, read)

    names = {**{k: v[1] for k, v in GROUP.items()}, "day_night": "Time", "period": "Period"}
    rows = []
    for g, d in df.groupby(groups, observed=True):
        rows.append({**dict(zip([names[x] for x in groups], g)), label: value(d, key), **({"Needed to break even": mt.break_even(d[d.day_night == "Night"])[1]} if key == "break_even" else {})})
    tab = pd.DataFrame(rows).dropna(subset=[label])
    if tab.empty:
        return Answer("No orders match that question.", read, ok=False)
    first = names[groups[0]]
    timeline = groups[0] in ("week", "hour", "hour_band")
    low = has(LOW) or (key in ("margin", "total_margin") and has(r"los\w+|nuksan|ghata|ghaate|burn\w*"))
    if key == "refund_rate" and has("worst|sabse kharab"):
        low = None
    if not timeline or has(f"{LOW}|{HIGH}"):
        order = tab.sort_values(label, ascending=bool(low))
        tab = tab if timeline else order
        lead = order.iloc[0]
        name = ", ".join(f"Week {lead['Week']}" if x == "week" else f"{lead['Hour']:02d}:00 to {lead['Hour'] + 1:02d}:00" if x == "hour" else str(lead[names[x]]) for x in groups)
        text = f"**{name}** is {'lowest' if low else 'highest'} at **{show(lead[label], kind)}**."
        if key in ("margin", "total_margin") and lead[label] < 0:
            text = f"**{name}** has the {'biggest' if low else 'smallest'} loss: **{show(abs(lead[label]), kind)}**{' per order' if key == 'margin' else ''}." + ("" if low else " Every one of them loses money.")
    else:
        text = f"{label}: from **{show(tab[label].iloc[0], kind)}** ({first.lower()} {tab[first].iloc[0]}) to **{show(tab[label].iloc[-1], kind)}** ({first.lower()} {tab[first].iloc[-1]})."
    fmt = {label: lambda v: show(v, kind)}
    if key == "break_even":
        fmt["Needed to break even"] = lambda v: show(v, "n1")
    return Answer(text, read + " · by " + " and ".join(names[g].lower() for g in groups), tab.reset_index(drop=True), fmt, (first, label) if len(groups) == 1 else None)


def effect(orders, customers, cities):
    if cities:
        orders, customers = orders[orders.city.isin(cities)], customers[customers.city.isin(cities)]
    e = bn.day_effect(bn.day_users(orders, customers))
    verdict = "No clear effect." if e["low"] < 0 < e["high"] else "Yes, they order more." if e["low"] > 0 else "No, they order less."
    tab = pd.DataFrame({"Customers": ["Ordered at night", "Did not order at night"], "Day orders before launch": [e["night_pre"], e["other_pre"]], "Day orders after launch": [e["night_post"], e["other_post"]]})
    return Answer(f"**{verdict}** Compared with other customers, day orders per night customer changed by **{e['diff']:+.3f}** over 8 weeks (95% range {e['low']:+.3f} to {e['high']:+.3f}).",
                  f"Day orders per customer, 8 weeks before and after launch · {' and '.join(cities) or 'all cities'}", tab, dict.fromkeys(list(tab)[1:], "{:.3f}"))


def forecast(orders, customers, cities):
    f, _, best = bn.forecast(orders, customers, cities or None)
    t = f[f.scenario == "Nothing changes"].groupby("week").n.sum()
    lo, hi = bn.with_range(t, best.rmse)
    tab = pd.DataFrame({"Week": t.index, "Night orders": t.values, "Low": lo.values, "High": hi.values})
    return Answer(f"About **{t.iloc[0]:,.0f} night orders a week**, or **{t.sum():,.0f}** over weeks 17 to 20, if nothing changes.",
                  f"Forecast for 23 November to 20 December 2026 · {' and '.join(cities) or 'all cities'}", tab, dict.fromkeys(["Night orders", "Low", "High"], "{:,.0f}"))


def lift(orders, customers, cities):
    if cities:
        orders, customers = orders[orders.city.isin(cities)], customers[customers.city.isin(cities)]
    post = orders[orders.week >= 9]
    r = mt.readout(mt.experiment_users(customers, post, orders[orders.week < 9])).set_index("metric")
    w = mt.weekly_lift(customers, post[post.day_night == "Night"], list(range(9, 17)))
    n, m = r.loc["Night orders per user"], r.loc["Night margin per user, before store cost"]
    clear = "" if n.low > 0 else " The range includes zero, so this may be chance."
    tab = pd.DataFrame({"Week": w.week, "Lift": w.lift, "95% low": w.low, "95% high": w.high})
    return Answer(f"Free delivery changed night orders per user by **{n.lift:+.1%}** (95% range {n.low:+.1%} to {n.high:+.1%}).{clear} Night margin per user changed by **{m.lift:+.1%}**. The weekly lift went from {w.lift.iloc[0]:+.0%} in week 9 to {abs(round(w.lift.iloc[-1], 2)) if abs(w.lift.iloc[-1]) < .005 else w.lift.iloc[-1]:.0%} in week 16.",
                  f"Free delivery against control · since launch · {' and '.join(cities) or 'all cities'}", tab, dict.fromkeys(["Lift", "95% low", "95% high"], "{:+.1%}"), ("Week", "Lift"))
