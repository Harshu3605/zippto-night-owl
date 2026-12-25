"""Generate the Power BI project (PBIP: TMDL model + PBIR report) in powerbi/.

Overwrites powerbi/ZipptoNightOwl.*, including edits saved from Power BI Desktop.
Run from the repo root after src/export_powerbi.py, with Power BI Desktop closed.
"""
import json
import os
import shutil
import uuid

NAME = "ZipptoNightOwl"
ROOT = "powerbi"
MODEL, REPORT = f"{ROOT}/{NAME}.SemanticModel", f"{ROOT}/{NAME}.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
DATA = os.path.abspath(f"{ROOT}/data") + os.sep
tag = lambda s: str(uuid.uuid5(uuid.NAMESPACE_URL, "zippto/" + s))


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content if isinstance(content, str) else json.dumps(content, indent=2, ensure_ascii=False))


for p in (MODEL, REPORT):
    shutil.rmtree(p, ignore_errors=True)

# ------------------------------------------------------------------ model
M_TYPE = {"int64": "Int64.Type", "double": "type number", "string": "type text", "dateTime": "type date"}
INR0, INR2, PCT1 = '"₹"#,0', '"₹"#,0.00;-"₹"#,0.00', "0.0%"
# table -> (csv, [(column, source, type, format, hidden)])
TABLES = {
    "Orders": ("fact_orders", [
        ("Order date", "order_date", "dateTime", "dd mmm yyyy", True), ("Hour", "hour_ist", "int64", "0", True),
        ("Store ID", "store_id", "string", None, True), ("Customer ID", "customer_id", "string", None, True),
        ("GMV amount", "gmv", "double", INR2, True), ("Discount amount", "discount", "double", INR2, True),
        ("Delivery fee amount", "delivery_fee", "double", INR2, True), ("Refund amount", "refund_gmv", "double", INR2, True),
        ("Net revenue amount", "net_revenue", "double", INR2, True), ("Rider cost amount", "rider_cost", "double", INR2, True),
        ("Packaging cost amount", "packaging_cost", "double", INR2, True),
        ("Night store cost amount", "night_store_cost", "double", INR2, True), ("On time flag", "on_time", "int64", "0", True)]),
    "Dates": ("dim_date", [("Date", "order_date", "dateTime", "dd mmm yyyy", False), ("Week", "week_no", "int64", "0", False),
                           ("Period", "period", "string", None, False)]),
    "Hours": ("dim_hour", [("Hour", "hour_ist", "int64", "0", False), ("Day or night", "day_night", "string", None, False),
                           ("Hour band", "hour_band", "string", None, False)]),
    "Stores": ("dim_store", [("Store", "store_id", "string", None, False), ("Store city", "store_city", "string", None, False),
                             ("Night enabled", "night_enabled", "string", None, False)]),
    "Customers": ("dim_customer", [("Customer ID", "customer_id", "string", None, True), ("City", "city", "string", None, False),
                                   ("Experiment group", "experiment_group", "string", None, False)]),
    "Experiment results": ("exp_results", [("Sort", "sort", "int64", "0", True), ("Metric", "metric", "string", None, False)] + [
        (c, s, "double", f, False) for c, s, f in [
            ("Control", "control", "#,0.000"), ("Free delivery", "free_delivery", "#,0.000"), ("Difference", "diff", "#,0.000"),
            ("Diff low", "diff_low", "#,0.000"), ("Diff high", "diff_high", "#,0.000"), ("Lift", "lift", PCT1),
            ("Lift low", "lift_low", PCT1), ("Lift high", "lift_high", PCT1), ("p-value", "p_value", "0.000")]]),
    "Experiment weekly": ("exp_weekly", [("Week", "week_no", "int64", "0", False)] + [
        (c, s, "double", PCT1, True) for c, s in [("Lift raw", "lift"), ("Lift low raw", "lift_low"), ("Lift high raw", "lift_high")]]),
}
TABLES["Margin steps"] = ("dim_margin_step", [("Sort", "sort", "int64", "0", True), ("Step", "step", "string", None, False)])
NIGHT = "'Hours'[Day or night] = \"Night\""
DAY = NIGHT.replace('"Night"', '"Day"')


def split_caption(measure, fmt):
    part = lambda name, f: f'"{name} " & FORMAT ( CALCULATE ( [{measure}], KEEPFILTERS ( {f} ) ), "{fmt}" )'
    return part("Night", NIGHT) + ' & "  |  " & ' + part("Day", DAY)


MEASURES = {
    "Orders": [
        ("Order count", "COUNTROWS ( 'Orders' )", "#,0"),
        ("GMV", "SUM ( 'Orders'[GMV amount] )", INR0),
        ("GMV in crore", "DIVIDE ( [GMV], 10000000 )", '\\₹0.00" Cr"'),
        ("Net GMV", "[GMV] - SUM ( 'Orders'[Refund amount] )", INR0),
        ("AOV", "DIVIDE ( [GMV], [Order count] )", INR2),
        ("Net revenue per order", "DIVIDE ( SUM ( 'Orders'[Net revenue amount] ), [Order count] )", INR2),
        ("Rider cost per order", "DIVIDE ( SUM ( 'Orders'[Rider cost amount] ), [Order count] )", INR2),
        ("Packaging per order", "DIVIDE ( SUM ( 'Orders'[Packaging cost amount] ), [Order count] )", INR2),
        ("Night store cost per order", "DIVIDE ( SUM ( 'Orders'[Night store cost amount] ), [Order count] )", INR2),
        ("Margin", "SUM ( 'Orders'[Net revenue amount] ) - SUM ( 'Orders'[Rider cost amount] ) - SUM ( 'Orders'[Packaging cost amount] ) - SUM ( 'Orders'[Night store cost amount] )", INR0),
        ("Margin per order", "DIVIDE ( [Margin], [Order count] )", INR2),
        ("Margin colour", 'IF ( [Margin per order] < 0, "#eb6263", "#338ced" )', None),
        ("On-time %", "DIVIDE ( SUM ( 'Orders'[On time flag] ), [Order count] )", PCT1),
        ("Refund rate", "DIVIDE ( SUM ( 'Orders'[Refund amount] ), [GMV] )", "0.00%"),
        ("Night orders", f"CALCULATE ( [Order count], KEEPFILTERS ( {NIGHT} ) )", "#,0"),
        ("Night share", "DIVIDE ( [Night orders], [Order count] )", PCT1),
        ("Night margin per order", f"CALCULATE ( [Margin per order], KEEPFILTERS ( {NIGHT} ) )", INR2),
        ("Night margin colour", 'IF ( [Night margin per order] < 0, "#eb6263", "#338ced" )', None),
        # Captions under the KPI values, and the headline sentences. All follow the filters.
        ("Margin text colour", 'IF ( [Margin per order] < 0, "#ff8a8b", "#eef2fb" )', None),
        ("Night text colour", 'IF ( [Night margin per order] < 0, "#ff8a8b", "#eef2fb" )', None),
        ("Orders caption", '"Night share " & FORMAT ( [Night share], "0.0%" )', None),
        ("GMV caption", '"₹" & FORMAT ( DIVIDE ( [Net GMV], 10000000 ), "0.00" ) & " Cr after refunds"', None),
        ("AOV caption", split_caption("AOV", "₹#,0"), None),
        ("Margin caption", split_caption("Margin per order", "₹#,0;-₹#,0"), None),
        ("Repeat caption", f'FORMAT ( CALCULATE ( DISTINCTCOUNT ( \'Orders\'[Customer ID] ), KEEPFILTERS ( {NIGHT} ) ), "#,0" ) & " night customers"', None),
        ("On-time caption", '"Night " & FORMAT ( CALCULATE ( [On-time %], KEEPFILTERS ( ' + NIGHT + ' ) ), "0%" ) & "  |  Day " & FORMAT ( CALCULATE ( [On-time %], KEEPFILTERS ( ' + DAY + ' ) ), "0%" )', None),
        ("Overview headline", 'VAR m = [Night margin per order] RETURN IF ( ISBLANK ( m ), "No night orders in this selection", "Each night order " & IF ( m < 0, "loses ₹", "earns ₹" ) & FORMAT ( ABS ( m ), "0.00" ) & ". Stores get " & FORMAT ( [Orders per store-night], "0" ) & " orders a night and need " & FORMAT ( [Break-even orders per store-night], "0" ) & " to break even." )', None),
        ("Economics headline", 'VAR b = [Night margin per order] + CALCULATE ( [Night store cost per order], KEEPFILTERS ( ' + NIGHT + ' ) ) RETURN IF ( ISBLANK ( b ), "No night orders in this selection", "A night order makes ₹" & FORMAT ( b, "0.00" ) & " before store cost, then store cost takes ₹" & FORMAT ( CALCULATE ( [Night store cost per order], KEEPFILTERS ( ' + NIGHT + ' ) ), "0.00" ) & "." )', None),
        ("Night step value", "VAR s = SELECTEDVALUE ( 'Margin steps'[Step] ) RETURN CALCULATE ( SWITCH ( s, \"Net revenue\", [Net revenue per order], \"Rider\", - [Rider cost per order], \"Packaging\", - [Packaging per order], \"Store cost\", - [Night store cost per order], [Margin per order] ), KEEPFILTERS ( " + NIGHT + " ) )", INR2),
        ("Night repeat rate", f"VAR PerCustomer = CALCULATETABLE ( ADDCOLUMNS ( VALUES ( 'Orders'[Customer ID] ), \"@n\", [Order count] ), KEEPFILTERS ( {NIGHT} ) ) RETURN DIVIDE ( COUNTROWS ( FILTER ( PerCustomer, [@n] >= 2 ) ), COUNTROWS ( PerCustomer ) )", PCT1),
        # Store-night volume ignores hour and experiment filters: a store-night is one unit of fixed cost.
        ("Orders per store-night", f"CALCULATE ( DIVIDE ( COUNTROWS ( 'Orders' ), COUNTROWS ( SUMMARIZE ( 'Orders', 'Orders'[Store ID], 'Orders'[Order date] ) ) ), REMOVEFILTERS ( 'Hours' ), REMOVEFILTERS ( 'Customers'[Experiment group] ), {NIGHT} )", "0.0"),
        ("Break-even orders per store-night", f"CALCULATE ( DIVIDE ( SUM ( 'Orders'[Night store cost amount] ), COUNTROWS ( SUMMARIZE ( 'Orders', 'Orders'[Store ID], 'Orders'[Order date] ) ) ) / ( [Margin per order] + [Night store cost per order] ), REMOVEFILTERS ( 'Hours' ), REMOVEFILTERS ( 'Customers'[Experiment group] ), {NIGHT} )", "0.0"),
    ],
    "Customers": [
        ("Assigned users", "COUNTROWS ( 'Customers' )", "#,0"),
        ("Night orders per assigned user", "DIVIDE ( [Night orders], [Assigned users] )", "0.0000"),
        ("Night order lift", "VAR T = CALCULATE ( [Night orders per assigned user], 'Customers'[Experiment group] = \"Free delivery\" ) VAR C = CALCULATE ( [Night orders per assigned user], 'Customers'[Experiment group] = \"Control\" ) RETURN DIVIDE ( T - C, C )", PCT1),
        ("Lift caption", '"Free " & FORMAT ( CALCULATE ( [Night orders per assigned user], \'Customers\'[Experiment group] = "Free delivery" ), "0.000" ) & "  |  Control " & FORMAT ( CALCULATE ( [Night orders per assigned user], \'Customers\'[Experiment group] = "Control" ), "0.000" )', None),
    ],
    "Experiment results": [
        ("Result", "VAR p = SUM ( 'Experiment results'[p-value] ) VAR l = SUM ( 'Experiment results'[Lift] ) RETURN IF ( HASONEVALUE ( 'Experiment results'[Metric] ), IF ( p >= 0.05, \"No clear change\", IF ( l > 0, \"▲ Higher\", \"▼ Lower\" ) ) )", None),
        ("Result colour", "VAR p = SUM ( 'Experiment results'[p-value] ) VAR l = SUM ( 'Experiment results'[Lift] ) RETURN IF ( p >= 0.05, \"#9aa6c4\", IF ( l > 0, \"#2fd0ae\", \"#ff8a8b\" ) )", None),
        ("Lift from", "FORMAT ( MINX ( 'Experiment weekly', IF ( 'Experiment weekly'[Week] = 9, 'Experiment weekly'[Lift raw] ) ), \"0%\" )", None),
        ("Experiment headline", "\"Free delivery lifted night orders \" & [Lift from] & \" in week 9, but \" & FORMAT ( ROUND ( CALCULATE ( SUM ( 'Experiment weekly'[Lift raw] ), 'Experiment weekly'[Week] = 16 ), 2 ) + 0, \"0%\" ) & \" by week 16.\"", None),
    ],
    "Experiment weekly": [
        ("Weekly lift", "SUM ( 'Experiment weekly'[Lift raw] )", PCT1),
        ("95% CI low", "SUM ( 'Experiment weekly'[Lift low raw] )", PCT1),
        ("95% CI high", "SUM ( 'Experiment weekly'[Lift high raw] )", PCT1),
    ],
}


def table_tmdl(t):
    csv, cols = TABLES[t]
    L = [f"table '{t}'", f"\tlineageTag: {tag(t)}", ""]
    for n, dax, fmt in MEASURES.get(t, []):
        L.append(f"\tmeasure '{n}' = {dax}")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        if n.endswith(("colour", "caption", "headline", "Lift from")):
            L.append("\t\tisHidden")
        L += [f"\t\tlineageTag: {tag(t + '/m/' + n)}", ""]
    for n, src, typ, fmt, hidden in cols:
        L += [f"\tcolumn '{n}'", f"\t\tdataType: {typ}"]
        if hidden:
            L.append("\t\tisHidden")
        if fmt:
            L.append(f"\t\tformatString: {fmt}")
        L += [f"\t\tlineageTag: {tag(t + '/c/' + n)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {n}"]
        if (t, n) in (("Experiment results", "Metric"), ("Margin steps", "Step")):
            L.append("\t\tsortByColumn: Sort")
        L.append("")
    types = ", ".join(f'{{"{s}", {M_TYPE[ty]}}}' for _, s, ty, _, _ in cols)
    names = ", ".join(f'{{"{s}", "{n}"}}' for n, s, *_ in cols)
    keep = ", ".join(f'"{s}"' for _, s, *_ in cols)
    L += [f"\tpartition '{t}' = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
          f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "{csv}.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
          "\t\t\t\t    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
          f"\t\t\t\t    Kept = Table.SelectColumns(Headers, {{{keep}}}),",
          f'\t\t\t\t    Typed = Table.TransformColumnTypes(Kept, {{{types}}}, "en-US"),',
          f"\t\t\t\t    Renamed = Table.RenameColumns(Typed, {{{names}}})",
          "\t\t\t\tin", "\t\t\t\t    Renamed", ""]
    return "\n".join(L)


write(f"{MODEL}/definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {}})
write(f"{MODEL}/definition/database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
write(f"{MODEL}/definition/model.tmdl", "\n".join([
    "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US", "",
    "annotation __PBI_TimeIntelligenceEnabled = 0", "", *[f"ref table '{t}'" for t in TABLES], ""]))
write(f"{MODEL}/definition/expressions.tmdl",
      f'/// Folder holding the exported CSVs, with a trailing backslash. Change it after cloning the repo.\nexpression DataFolder = "{DATA}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {tag("DataFolder")}\n')
write(f"{MODEL}/definition/relationships.tmdl", "\n".join(
    f"relationship {tag('rel/' + a)}\n\tfromColumn: 'Orders'.'{a}'\n\ttoColumn: '{t}'.'{b}'\n"
    for a, t, b in [("Order date", "Dates", "Date"), ("Hour", "Hours", "Hour"), ("Store ID", "Stores", "Store"), ("Customer ID", "Customers", "Customer ID")]))
for t in TABLES:
    write(f"{MODEL}/definition/tables/{t}.tmdl", table_tmdl(t))

# ------------------------------------------------------------------ report
BG, RAIL, CARD, LINE = "#0d1326", "#121a31", "#182036", "#2a3552"
INK, MUTED = "#eef2fb", "#9aa6c4"
BLUE, AMBER, TEAL, RED, GREY = "#338ced", "#d28e05", "#00a888", "#eb6263", "#8b95ad"
COLORS = {"Day": BLUE, "Night": AMBER, "Control": GREY, "Free delivery": TEAL}
is_measure = lambda t, n: any(n == m[0] for m in MEASURES.get(t, []))
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
txt = lambda s: lit("'" + s.replace("'", "''") + "'")
num = lambda n: lit(f"{n}D")
yes, no = lit("true"), lit("false")
color = lambda c: {"solid": {"color": txt(c)}}
FONT = txt("Segoe UI")
SEMI = txt("Segoe UI Semibold")


def field(t, n):
    return {"Measure" if is_measure(t, n) else "Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": n}}


bound = lambda t, n: {"expr": field(t, n)}
bound_color = lambda t, n: {"solid": {"color": bound(t, n)}}
EACH = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}


def proj(t, n, label=None, active=None):
    p = {"field": field(t, n), "queryRef": f"{t}.{n}", "nativeQueryRef": n}
    if label:
        p["displayName"] = label
    if active is not None:
        p["active"] = active
    return p


def container(title=None, sub=None, fill=CARD, size=12):
    """Dark card. `sub` may be a string or a bound measure expression."""
    o = {"background": [{"properties": {"show": yes, "color": color(fill), "transparency": num(0)}}],
         "border": [{"properties": {"show": yes, "color": color(LINE), "radius": num(10)}}],
         "padding": [{"properties": {k: num(v) for k, v in (("top", 8), ("bottom", 6), ("left", 12), ("right", 12))}}],
         "visualHeader": [{"properties": {"foreground": color(MUTED), "background": color(CARD), "border": color(LINE)}}],
         "title": [{"properties": {"show": yes, "text": txt(title), "fontSize": num(size), "fontFamily": SEMI, "fontColor": color(INK)} if title else {"show": no}}]}
    if sub:
        o["subTitle"] = [{"properties": {"show": yes, "text": txt(sub) if isinstance(sub, str) else sub, "fontSize": num(9), "fontFamily": FONT, "fontColor": color(MUTED)}}]
    return o


def visual(kind, roles, objects=None, title=None, sub=None, sort=None):
    q = {"queryState": {r: {"projections": ps} for r, ps in roles.items()}}
    if sort:
        q["sortDefinition"] = {"sort": [{"field": field(*sort[0]), "direction": sort[1]}], "isDefaultSort": False}
    return {"visualType": kind, "query": q, "objects": objects or {}, "visualContainerObjects": container(title, sub), "drillFilterOtherVisuals": True}


def axes(y_title=None, x_title=None, from_zero=False, value_axis=True, x_extra=None):
    def ax(title, **extra):
        return [{"properties": {"show": yes, "labelColor": color(MUTED), "fontSize": num(9), "showAxisTitle": yes if title else no,
                                **({"titleText": txt(title), "titleColor": color(MUTED), "titleFontSize": num(9)} if title else {}), **extra}}]
    v = ax(y_title, gridlineColor=color(LINE), gridlineShow=yes, **({"start": num(0)} if from_zero else {}))
    if not value_axis:
        v = [{"properties": {"show": no, "gridlineShow": no}}]
    return {"categoryAxis": ax(x_title, **{"axisType": txt("Categorical"), "gridlineShow": no, **(x_extra or {})}), "valueAxis": v}


def series_colors(t, n, names):
    return [{"properties": {"fill": color(COLORS[v])}, "selector": {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": field(t, n), "Right": {"Literal": {"Value": f"'{v}'"}}}}}]}} for v in names]


measure_colors = lambda t, pairs: [{"properties": {"fill": color(c)}, "selector": {"metadata": f"{t}.{n}"}} for n, c in pairs]
by_measure = lambda n: [{"properties": {"fill": bound_color("Orders", n)}, "selector": EACH}]
LEGEND = [{"properties": {"show": yes, "position": txt("Top"), "showTitle": no, "labelColor": color(MUTED), "fontSize": num(9)}}]
LABELS = [{"properties": {"show": yes, "color": color(INK), "fontSize": num(9), "labelDisplayUnits": num(1)}}]


def panel(fill, paragraphs=(), radius=0, border=False):
    """A textbox used as a plain coloured block or as text."""
    runs = [{"textRuns": [{"value": v, "textStyle": {"fontFamily": f, "fontSize": f"{s}pt", "color": c}}]} for v, s, c, f in paragraphs] or [{"textRuns": [{"value": ""}]}]
    bg = {"show": yes, "color": color(fill), "transparency": num(0)} if fill else {"show": no}
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": runs}}]},
            "visualContainerObjects": {"title": [{"properties": {"show": no}}], "background": [{"properties": bg}],
                                       "border": [{"properties": {"show": yes if border else no, "color": color(LINE), "radius": num(radius)}}],
                                       "visualHeader": [{"properties": {"show": no}}]}}


def slicer(t, n, label, default=None):
    o = {"data": [{"properties": {"mode": txt("Dropdown")}}],
         "header": [{"properties": {"show": yes, "text": txt(label), "fontColor": color(MUTED), "textSize": num(9)}}],
         "items": [{"properties": {"fontColor": color(INK), "background": color(CARD), "textSize": num(9)}}],
         "selection": [{"properties": {"singleSelect": no, "selectAllCheckboxEnabled": yes}}]}
    if default:
        o["general"] = [{"properties": {"filter": {"filter": {"Version": 2, "From": [{"Name": "s", "Entity": t, "Type": 0}], "Where": [{"Condition": {"In": {
            "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": n}}],
            "Values": [[{"Literal": {"Value": f"'{default}'"}}]]}}}]}}}}]
    v = visual("slicer", {"Values": [proj(t, n, active=True)]}, o)
    v["visualContainerObjects"] = {**container(fill=RAIL), "border": [{"properties": {"show": no}}],
                                   "padding": [{"properties": {k: num(2) for k in ("top", "bottom", "left", "right")}}]}
    v["syncGroup"] = {"groupName": n, "fieldChanges": True, "filterChanges": True}
    return v


def navigator():
    state = lambda s, **p: {"properties": p, "selector": {"id": s}}
    return {"visualType": "pageNavigator", "objects": {
        "layout": [{"properties": {"orientation": num(1), "cellPadding": num(4)}}],
        "shape": [state("default", tileShape=txt("rectangleRounded"), rectangleRoundedCurve=lit("8L"))],
        "outline": [{"properties": {"show": no}}, *[state(s, show=no, lineColor=color(RAIL), transparency=num(100)) for s in ("default", "hover", "selected", "press")]],
        "fill": [state("default", show=yes, fillColor=color(RAIL), transparency=num(0)), state("hover", show=yes, fillColor=color(LINE), transparency=num(0)),
                 state("selected", show=yes, fillColor=color(BLUE), transparency=num(0))],
        "text": [state("default", show=yes, fontColor=color(MUTED), fontSize=num(10), fontFamily=SEMI, horizontalAlignment=txt("left"), leftMargin=num(12)),
                 state("hover", show=yes, fontColor=color(INK)), state("selected", show=yes, fontColor=color("#ffffff"))]},
        "visualContainerObjects": {"title": [{"properties": {"show": no}}], "background": [{"properties": {"show": no}}]}}


def big_text(t, n, size, c, fill=None):
    """A sentence or value from a measure, drawn as a card."""
    v = visual("card", {"Values": [proj(t, n)]}, {
        "labels": [{"properties": {"fontSize": num(size), "fontFamily": SEMI, "color": color(c), "labelDisplayUnits": num(1)}}],
        "categoryLabels": [{"properties": {"show": no}}], "wordWrap": [{"properties": {"show": yes}}]})
    return v


def kpi(box, t, n, label, caption, accent, value_color=None):
    x, y, w, h = box
    v = big_text(t, n, 21, INK)
    if value_color:
        v["objects"]["labels"][0]["properties"]["color"] = bound_color(*value_color)
    v["visualContainerObjects"] = container(label, caption, size=10)
    c = v["visualContainerObjects"]
    c["title"][0]["properties"].update(fontColor=color(MUTED), alignment=txt("center"))
    c["subTitle"][0]["properties"]["alignment"] = txt("center")
    c["padding"][0]["properties"]["top"] = num(15)
    return [(f"kpi_{n}", box, v), (f"accent_{n}", (x + 10, y, w - 20, 3), panel(accent))]


def table(kind, roles, title, sub=None, sort=None, extra_values=()):
    head = {"fontColor": color(MUTED), "backColor": color(CARD), "fontSize": num(9)}
    return visual(kind, roles, {
        "columnHeaders": [{"properties": {**head, "bold": yes, "wordWrap": yes, "outlineStyle": num(1), "columnAdjustment": txt("growToFit")}}],
        "values": [{"properties": {"fontSize": num(9), "fontColorPrimary": color(INK), "fontColorSecondary": color(INK),
                                   "backColorPrimary": color(CARD), "backColorSecondary": color("#1d2743")}}, *extra_values],
        "grid": [{"properties": {"gridHorizontal": yes, "gridHorizontalColor": color(LINE), "gridVertical": no, "outlineColor": color(LINE),
                                 "rowPadding": num(1 if kind == "tableEx" else 3)}}],
        **({"total": [{"properties": {"totals": no}}]} if kind == "tableEx" else {
            "rowHeaders": [{"properties": {**head, "fontColor": color(INK), "showExpandCollapseButtons": yes, "expandCollapseButtonsColor": color(MUTED)}}],
            "subTotals": [{"properties": {"rowSubtotals": yes}}],
            "rowTotal": [{"properties": {"fontColor": color(INK), "backColor": color(LINE), "applyToHeaders": yes}}]})}, title, sub, sort)


text_color = lambda q, t, m: {"properties": {"fontColor": bound_color(t, m)}, "selector": {**EACH, "metadata": q}}

X0, W = 212, 1052  # content area, right of the side menu


def frame(title, headline):
    f = [("Period", "Dates", "Since launch"), ("City", "Customers", None), ("Hour band", "Hours", None), ("Week", "Dates", None), ("Experiment group", "Customers", None)]
    head = big_text(*headline, 13, INK)
    head["visualContainerObjects"] = container(fill="#1a2747")
    return [("rail", (0, 0, 196, 720), panel(RAIL)),
            ("logo", (12, 14, 176, 66), panel(None, [("Zippto", 20, INK, "Segoe UI Semibold"), ("NIGHT OWL", 9, AMBER, "Segoe UI Semibold")])),
            ("nav", (12, 88, 172, 126), navigator()),
            ("filters_label", (12, 216, 172, 38), panel(None, [("FILTERS", 8, MUTED, "Segoe UI Semibold")])),
            *[(f"slicer_{n.replace(' ', '_').lower()}", (12, 254 + i * 68, 172, 62), slicer(t, n, n, d)) for i, (n, t, d) in enumerate(f)],
            ("rail_note", (12, 640, 176, 70), panel(None, [("Clean delivered orders", 8, MUTED, "Segoe UI"), ("Night = 00:00 to 04:00 IST", 8, MUTED, "Segoe UI"), ("Launched 28 Sep 2026", 8, MUTED, "Segoe UI")])),
            ("heading", (X0 - 6, 10, 330, 48), panel(None, [(title, 18, INK, "Segoe UI Semibold")])),
            ("headline", (X0 + 330, 12, W - 330, 46), head), ("headline_accent", (X0 + 330, 20, 3, 30), panel(AMBER))]


def row(y, h, n, gap=12, x=X0, w=W):
    s = (w - gap * (n - 1)) / n
    return [(round(x + i * (s + gap)), y, round(s), h) for i in range(n)]


O = lambda n, label=None: proj("Orders", n, label)
STORES = [proj("Stores", "Store city", "City", True), proj("Stores", "Store", active=False)]
BANDS = [proj("Hours", "Hour band", active=True), proj("Hours", "Hour", active=False)]
cap = lambda n, t="Orders": bound(t, n)
k6, k4 = row(64, 102, 6), row(64, 102, 4)
R1, R2 = (174, 256), (442, 266)
night_margin = ("Orders", "Night margin colour")

PAGES = [
    ("overview", "Overview", frame("Overview", ("Orders", "Overview headline")) + [
        *kpi(k6[0], "Orders", "Order count", "Orders", cap("Orders caption"), BLUE),
        *kpi(k6[1], "Orders", "GMV in crore", "GMV", cap("GMV caption"), BLUE),
        *kpi(k6[2], "Orders", "AOV", "Average order value", cap("AOV caption"), BLUE),
        *kpi(k6[3], "Orders", "Margin per order", "Margin per order", cap("Margin caption"), RED),
        *kpi(k6[4], "Orders", "Night repeat rate", "Night repeat rate", cap("Repeat caption"), AMBER),
        *kpi(k6[5], "Orders", "On-time %", "On-time", cap("On-time caption"), TEAL),
        ("orders_by_week", (X0, R1[0], 520, R1[1]), visual("columnChart", {
            "Category": [proj("Dates", "Week", active=True), proj("Dates", "Date", active=False)], "Series": [proj("Hours", "Day or night")], "Y": [O("Order count", "Orders")]},
            {**axes(None, "Week"), "legend": LEGEND, "dataPoint": series_colors("Hours", "Day or night", ["Day", "Night"])},
            "Orders by week", "Drill down for days", (("Dates", "Week"), "Ascending"))),
        ("margin_by_band", (X0 + 532, R1[0], 520, R1[1]), visual("clusteredColumnChart", {"Category": BANDS, "Y": [O("Margin per order")]},
            {**axes(value_axis=False), "labels": LABELS, "dataPoint": by_measure("Margin colour")},
            "Margin per order by time of day", "₹ per order. Red loses money. Drill down for single hours", (("Hours", "Hour band"), "Ascending"))),
        ("city_store", (X0, R2[0], W, R2[1]), table("pivotTable", {"Rows": STORES, "Values": [
            O("Order count", "Orders"), O("GMV"), O("Net GMV"), O("AOV"), O("Margin per order"), O("Night orders"), O("Night share"),
            O("Night margin per order", "Night margin"), O("Night repeat rate", "Night repeat"), O("On-time %"), O("Refund rate")]},
            "City and store detail", "Click + to see stores. A store's repeat rate counts repeat orders at that same store",
            extra_values=[text_color("Orders.Night margin per order", "Orders", "Night text colour"), text_color("Orders.Margin per order", "Orders", "Margin text colour")]))]),
    ("unit_economics", "Unit economics", frame("Unit economics", ("Orders", "Economics headline")) + [
        *kpi(k4[0], "Orders", "Margin per order", "Margin per order", cap("Margin caption"), BLUE),
        *kpi(k4[1], "Orders", "Night margin per order", "Night margin per order", "After rider, packaging and store cost", RED, ("Orders", "Night text colour")),
        *kpi(k4[2], "Orders", "Orders per store-night", "Night orders per store", "Average per store per night", AMBER),
        *kpi(k4[3], "Orders", "Break-even orders per store-night", "Needed to break even", "Orders per store per night", TEAL),
        ("waterfall", (X0, R1[0], 520, R1[1]), visual("waterfallChart", {"Category": [proj("Margin steps", "Step")], "Y": [O("Night step value", "₹ per night order")]},
            {**axes(value_axis=False), "labels": LABELS, "legend": [{"properties": {"show": no}}],
             "sentimentColors": [{"properties": {"increaseFill": color(BLUE), "decreaseFill": color(RED), "totalFill": color(AMBER)}}]},
            "Where the money goes on a night order", "₹ per night order. Total = margin after all costs", (("Margin steps", "Step"), "Ascending"))),
        ("break_even_city", (X0 + 532, R1[0], 520, R1[1]), visual("clusteredBarChart", {"Category": STORES, "Y": [
            O("Orders per store-night", "Actual"), O("Break-even orders per store-night", "Needed to break even")]},
            {**axes(value_axis=False), "legend": LEGEND, "labels": LABELS,
             "dataPoint": measure_colors("Orders", [("Orders per store-night", AMBER), ("Break-even orders per store-night", GREY)])},
            "Night orders per store vs break-even", "Per store per night. Drill down for stores", (("Orders", "Orders per store-night"), "Descending"))),
        ("margin_by_hour", (X0, R2[0], 420, R2[1]), visual("clusteredColumnChart", {"Category": [proj("Hours", "Hour")], "Y": [O("Margin per order")]},
            {**axes(None, "Hour (IST)", x_extra={"axisType": txt("Scalar")}), "dataPoint": by_measure("Margin colour")}, "Margin per order by hour", "₹ per order. No orders from 04:00 to 06:00", (("Hours", "Hour"), "Ascending"))),
        ("build_up", (X0 + 432, R2[0], 620, R2[1]), table("pivotTable", {"Rows": [proj("Hours", "Hour band", active=True), proj("Stores", "Store city", "City", False)], "Values": [
            O("Order count", "Orders"), O("AOV"), O("Net revenue per order", "Net revenue"), O("Rider cost per order", "Rider"), O("Packaging per order", "Packaging"),
            O("Night store cost per order", "Store cost"), O("Margin per order", "Margin")]}, "Margin build-up", "₹ per order. Click + to see cities. Refunds are not deducted",
            extra_values=[text_color("Orders.Margin per order", "Orders", "Margin text colour")]))]),
    ("experiment", "Experiment", frame("Free delivery test", ("Experiment results", "Experiment headline")) + [
        *kpi(k4[0], "Customers", "Assigned users", "Assigned users", "Random split, about 50 : 50", BLUE),
        *kpi(k4[1], "Orders", "Night orders", "Night orders", cap("Orders caption"), AMBER),
        *kpi(k4[2], "Customers", "Night orders per assigned user", "Night orders per user", "Every assigned user counted", GREY),
        *kpi(k4[3], "Customers", "Night order lift", "Lift, free delivery vs control", cap("Lift caption", "Customers"), TEAL),
        ("orders_per_user", (X0, R1[0], 520, 232), visual("lineChart", {"Category": [proj("Dates", "Week")], "Series": [proj("Customers", "Experiment group")],
            "Y": [proj("Customers", "Night orders per assigned user")]}, {**axes(None, "Week", from_zero=True), "legend": LEGEND,
            "dataPoint": series_colors("Customers", "Experiment group", ["Control", "Free delivery"]), "lineStyles": [{"properties": {"strokeWidth": num(3), "showMarker": yes, "markerSize": num(6)}}]},
            "Night orders per user, by week", "Follows the filters", (("Dates", "Week"), "Ascending"))),
        ("weekly_lift", (X0 + 532, R1[0], 520, 232), visual("lineChart", {"Category": [proj("Experiment weekly", "Week")], "Y": [
            proj("Experiment weekly", n) for n in ("Weekly lift", "95% CI low", "95% CI high")]}, {**axes(None, "Week"), "legend": LEGEND,
            "dataPoint": measure_colors("Experiment weekly", [("Weekly lift", TEAL), ("95% CI low", GREY), ("95% CI high", GREY)]),
            "lineStyles": [{"properties": {"strokeWidth": num(3), "showMarker": yes, "markerSize": num(6)}}] + [
                {"properties": {"strokeWidth": num(1), "showMarker": no, "lineStyle": txt("dashed")}, "selector": {"metadata": f"Experiment weekly.{n}"}} for n in ("95% CI low", "95% CI high")]},
            "Weekly lift with 95% confidence range", "All cities, not affected by filters", (("Experiment weekly", "Week"), "Ascending"))),
        ("results", (X0, 418, W, 292), table("tableEx", {"Values": [proj("Experiment results", c, l) for c, l in (
            ("Metric", None), ("Result", None), ("Control", None), ("Free delivery", None), ("Difference", None), ("Lift", None), ("Lift low", "95% low"), ("Lift high", "95% high"), ("p-value", None))]},
            "Full experiment readout", "Since launch, all cities, not affected by filters. Margins in ₹", (("Experiment results", "Metric"), "Ascending"),
            [text_color("Experiment results.Result", "Experiment results", "Result colour")]))]),
]

THEME = {"name": "ZipptoNight", "dataColors": [BLUE, AMBER, TEAL, RED, "#9887ef", "#0aac23", "#e24d8b", "#e76624"],
         "background": CARD, "foreground": INK, "tableAccent": BLUE, "foregroundNeutralSecondary": MUTED, "foregroundNeutralTertiary": MUTED,
         "backgroundLight": "#1d2743", "backgroundNeutral": LINE,
         "visualStyles": {"*": {"*": {"outspacePane": [{"backgroundColor": {"solid": {"color": RAIL}}, "foregroundColor": {"solid": {"color": INK}}}]}}}}
D = f"{SCHEMA}/item/report/definition"
write(f"{ROOT}/{NAME}.pbip", {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
write(f"{REPORT}/definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
write(f"{REPORT}/StaticResources/RegisteredResources/ZipptoTheme.json", THEME)
write(f"{REPORT}/definition/version.json", {"$schema": f"{D}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
write(f"{REPORT}/definition/report.json", {"$schema": f"{D}/report/3.0.0/schema.json",
      "themeCollection": {"customTheme": {"name": "ZipptoTheme.json", "reportVersionAtImport": {"visual": "2.0.0", "report": "3.0.0", "page": "2.0.0"}, "type": "RegisteredResources"}},
      "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "ZipptoTheme.json", "path": "ZipptoTheme.json", "type": "CustomTheme"}]}]})
write(f"{REPORT}/definition/pages/pages.json", {"$schema": f"{D}/pagesMetadata/1.0.0/schema.json", "pageOrder": [p[0] for p in PAGES], "activePageName": PAGES[0][0]})
for pid, label, visuals in PAGES:
    write(f"{REPORT}/definition/pages/{pid}/page.json", {"$schema": f"{D}/page/2.0.0/schema.json", "name": pid, "displayName": label, "displayOption": "FitToPage", "height": 720, "width": 1280,
          "objects": {k: [{"properties": {"color": color(BG), "transparency": num(0)}}] for k in ("background", "outspace")}})
    for i, (vid, (x, y, w, h), v) in enumerate(visuals):
        name = f"{pid}_{vid}".lower().replace(" ", "_").replace("%", "pct")[:50]
        write(f"{REPORT}/definition/pages/{pid}/visuals/{name}/visual.json", {"$schema": f"{D}/visualContainer/2.0.0/schema.json", "name": name,
              "position": {"x": x, "y": y, "z": i * 1000, "width": w, "height": h, "tabOrder": i * 1000}, "visual": v})
print("written", sum(len(v) for *_, v in PAGES), "visuals on", len(PAGES), "pages; data folder", DATA)
