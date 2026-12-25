"""Bonus: day-order effect, forecast and the ask-the-data chat."""
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
import ask
import bonus as bn

o, c = pd.read_parquet(ROOT / "app_data/orders.parquet"), pd.read_parquet(ROOT / "app_data/customers.parquet")
x = pd.read_parquet(ROOT / "app_data/cancelled.parquet")


def test_day_effect_counts():
    u = bn.day_users(o, c)
    assert len(u) == 42000 and u.night_user.sum() == 8968
    assert u.pre.sum() + u.post.sum() == (o.day_night == "Day").sum()


def test_backtest_uses_only_the_past():
    w = bn.weekly_nights(o)
    changed = w.assign(n=w.n.where(w.week <= 12, w.n * 5))
    a, b = (bn.backtest(x).query("cut == 12").pred.tolist() for x in (w, changed))
    assert a == b


def test_forecast_adds_up():
    f, _, best = bn.forecast(o, c)
    assert best.method == "Last week repeated"
    assert f[f.scenario == "Nothing changes"].n.sum() == pytest.approx(4 * 3538)


@pytest.mark.parametrize("q,want", [
    ("raat ka margin kitna hai", "-₹21.52"), ("margin per day order", "₹97.17"), ("AOV at night", "₹475.08"), ("Repeat rate at night", "85.7%"), ("how many orders in all 16 weeks", "316,981"),
    ("night share of orders", "16.9%"), ("what percent of orders are night orders", "16.9%"), ("refund rate at night", "2.7%"), ("on-time % at night", "80.3%"), ("average gmv at night", "₹475.08"),
    ("Hyderabad mein raat ke kitne orders?", "5,061"), ("net GMV in Bombay", "₹2.92 crore"), ("which city has the worst night margin", "Hyderabad"), ("Which store loses the most at night?", "SHYD"),
    ("how many customers ordered at night", "8,968"), ("night orders per store in Mumbai", "40.1"), ("total loss at night", "-₹6.32 lakh"), ("orders in week 16", "21,474"),
    ("Did free delivery work?", "+14.9%"), ("Do night users order more during the day?", "No clear effect"), ("forecast night orders", "14,152"),
    ("Peak time of order", "19:00 to 20:00"), ("margin by time of day", "-₹21.52"), ("busiest store", "SBEN01"), ("peak week for night orders", "Week 9"), ("sabse zyada order kis time aate hain", "19:00 to 20:00"), ("Highest order price", "largest single order"), ("cheapest order", "smallest single order"), ("Highest order value", "largest single order"), ("sabse bada order value", "largest single order"), ("lowest order value at night", "smallest single order"), ("Margin per night order by city", "smallest loss: **₹1.77"),
    ("which city loses the most at night", "biggest loss: **₹52.14"), ("highest average order value by city", "Gurugram")])
def test_ask_answers(q, want):
    a = ask.ask(q, o, c, x)
    assert a.ok and want in a.text, a.text


@pytest.mark.parametrize("q", ["", "weather", "orders in Delhi", "why do nights lose money", "margin except Mumbai", "orders per day", "orders per customer", "orders by control users", "how many refunds",
                               "average orders", "top 5 stores by orders", "orders in week 40", "night orders on saturday", "margin after refunds", "orders in october", "highest margin", "highest average order value", "best repeat rate", "peak day", "delivery time", "<script>alert(1)</script> orders"])
def test_ask_refuses_rather_than_guesses(q):
    assert not ask.ask(q, o, c, x).ok


@pytest.mark.parametrize("q,want", [("Number of order cancelled", "4,937"), ("how many orders were cancelled in all 16 weeks", "8,661"), ("cancelled orders at night", "1,253"), ("which city has the most cancelled orders", "Bengaluru"),
                                    ("cancellation rate at night", "4.1%"), ("% of orders cancelled at night", "4.1%"), ("cancellation rate night vs day", "Night"), ("raat ko kitne order cancel hue", "1,253")])
def test_cancelled_orders(q, want):
    a = ask.ask(q, o, c, x)
    assert a.ok and want in a.text, a.text


@pytest.mark.parametrize("q", ["why were orders cancelled", "cancelled order value", "average cancelled orders", "cancelled orders gmv"])
def test_cancelled_refusals(q):
    assert not ask.ask(q, o, c, x).ok


def test_cancelled_orders_do_not_change_other_answers():
    assert "173,726" in ask.ask("orders", o, c, x).text


def test_largest_order_is_the_real_maximum():
    post = o[o.week >= 9]
    assert ask.show(post.gmv.max(), "rs") in ask.ask("highest order value", o, c).text
    assert ask.show(post.gmv.min(), "rs") in ask.ask("lowest order value", o, c).text


def test_every_example_works():
    assert all(ask.ask(q, o, c, x).ok for q in ask.EXAMPLES)


@pytest.mark.parametrize("page", ["Day orders", "Forecast"])
@pytest.mark.parametrize("city", [[], ["Hyderabad"], ["Mumbai", "Gurugram"]])
def test_bonus_pages_run(page, city):
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.sidebar.radio[0].set_value(page).run()
    at.sidebar.multiselect[0].set_value(city).run()
    assert not at.exception, at.exception


def test_chat_page_runs():
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.sidebar.radio[0].set_value("Ask the data").run()
    for b in range(len(ask.EXAMPLES)):
        at.button[b].click().run()
    at.chat_input[0].set_value("orders in Delhi").run()
    assert not at.exception, at.exception
