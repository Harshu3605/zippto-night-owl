"""Check the app's numbers against SQL answers, and that every page survives awkward filters."""
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
import metrics as mt

o, c = pd.read_parquet(ROOT / "app_data/orders.parquet"), pd.read_parquet(ROOT / "app_data/customers.parquet")
post, pre = o[o.week >= 9], o[o.week < 9]
near = lambda v, d=2: pytest.approx(v, abs=0.51 * 10**-d)


def test_answers():
    s, n, d = mt.full_summary(post), mt.summary(post[post.day_night == "Night"]), mt.summary(post[post.day_night == "Day"])
    assert len(o) == 316981 and s["night_orders"] == 29343
    assert 100 * s["night_share"] == near(16.89)
    assert (n["aov"], d["aov"]) == (near(475.08), near(575.30))
    assert (100 * n["on_time"], 100 * d["on_time"]) == (near(80.31), near(66.58))
    assert (n["margin"], d["margin"]) == (near(-21.52), near(97.17))
    assert 100 * s["night_repeat"] == near(85.72)
    assert (100 * n["refund_rate"], 100 * d["refund_rate"]) == (near(2.72), near(1.81))
    city = mt.by(post, "city").set_index("city")
    assert city.night_margin.to_dict() == {"Bengaluru": near(-1.77), "Mumbai": near(-9.41), "Gurugram": near(-50.65), "Hyderabad": near(-52.14)}
    assert city.net_gmv.to_dict() == {"Bengaluru": near(32123771.74), "Mumbai": near(29164027.49), "Gurugram": near(17017372.66), "Hyderabad": near(16815852.52)}


def test_experiment_matches_export():
    got = mt.readout(mt.experiment_users(c, post, pre))
    want = pd.read_csv(ROOT / "powerbi/data/exp_results.csv")
    for a, b in (("control", "control"), ("free", "free_delivery"), ("lift", "lift"), ("low", "lift_low"), ("high", "lift_high"), ("p", "p_value")):
        assert got[a].tolist() == pytest.approx(want[b].tolist(), abs=2e-6), a
    wk = mt.weekly_lift(c, post[post.day_night == "Night"], list(range(9, 17)))
    assert wk.lift.tolist() == pytest.approx(pd.read_csv(ROOT / "powerbi/data/exp_weekly.csv").lift.tolist(), abs=2e-6)


@pytest.mark.parametrize("page", ["Overview", "Unit economics", "Experiment"])
@pytest.mark.parametrize("sets", [{}, {"City": ["Hyderabad"]}, {"Hour band": ["12-17 Afternoon"]}, {"Hour band": ["00-04 Night"], "Week": [16]}, {"Period": "Before launch"},
                                  {"Period": "Before launch", "Hour band": ["00-04 Night"]}, {"Period": "All 16 weeks", "Experiment group": "Control"}])
def test_pages_run(page, sets):
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.sidebar.radio[0].set_value(page).run()
    for k, v in sets.items():
        next(w for w in [*at.sidebar.selectbox, *at.sidebar.multiselect] if w.label == k).set_value(v).run()
    assert not at.exception, at.exception
