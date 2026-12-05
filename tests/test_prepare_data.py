"""Checks on prepare_data.py using a tiny hand-made dataset whose answers can be worked out by hand.

Run:  pytest tests -q
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_data as pdp  # noqa: E402


@pytest.fixture()
def raw():
    customers = pd.DataFrame({
        "customer_id": ["c1", "c2", "c3", "c4", "c5", "c6"],
        "customer_unique_id": ["u1", "u1", "u2", "u3", "u2", "u4"],   # u1 and u2 are the same person under 2 ids
        "customer_city": ["sao paulo", "rio de janeiro", "campinas", "recife", "campinas", "salvador"],
        "customer_state": ["SP", "RJ", "SP", "PE", "SP", "BA"],
    })
    orders = pd.DataFrame({
        "order_id": ["o1", "o2", "o3", "o4", "o5", "o6"],
        "customer_id": ["c1", "c2", "c3", "c4", "c5", "c6"],
        "order_status": ["delivered", "delivered", "canceled", "delivered", "delivered", "delivered"],
        "order_purchase_timestamp": ["2017-02-10 10:00:00", "2017-04-15 09:00:00", "2017-03-01 12:00:00",
                                     "2016-12-30 08:00:00", "2018-01-05 15:00:00", "2017-06-01 10:00:00"],
        "order_delivered_customer_date": ["2017-02-20 10:00:00", "2017-04-30 09:00:00", None,
                                          "2017-01-10 08:00:00", "2018-01-12 15:00:00", "2017-06-09 10:00:00"],
        "order_estimated_delivery_date": ["2017-02-25 00:00:00", "2017-04-20 00:00:00", "2017-03-20 00:00:00",
                                          "2017-01-20 00:00:00", "2018-01-20 00:00:00", "2017-06-20 00:00:00"],
    })
    items = pd.DataFrame({
        "order_id": ["o1", "o1", "o2", "o3", "o4", "o5"],            # o6 has no items
        "order_item_id": [1, 2, 1, 1, 1, 1],
        "product_id": ["p1", "p2", "p3", "p1", "p1", "p1"],
        "seller_id": ["s1"] * 6,
        "price": [100.0, 50.0, 200.0, 999.0, 999.0, 80.0],
        "freight_value": [10.0, 5.0, 20.0, 1.0, 1.0, 8.0],
    })
    products = pd.DataFrame({
        "product_id": ["p1", "p2", "p3"],
        "product_category_name": ["beleza_saude", "pc_gamer", None],
        "product_weight_g": [500, 1000, 250],
    })
    reviews = pd.DataFrame({"order_id": ["o1", "o1", "o2"], "review_score": [5, 3, 1]})
    translation = pd.DataFrame({"product_category_name": ["beleza_saude"], "product_category_name_english": ["health_beauty"]})
    return {"orders": orders, "items": items, "customers": customers, "products": products,
            "reviews": reviews, "translation": translation}


@pytest.fixture()
def built(raw):
    return pdp.build(raw)


def test_filters_remove_the_right_orders(built):
    tables, log = built
    assert log["dropped_canceled_or_unavailable"] == 1        # o3
    assert log["dropped_orders_without_items"] == 1           # o6
    assert log["dropped_outside_date_window"] == 1            # o4 is in 2016
    assert set(tables["fact_orders"]["order_id"]) == {"o1", "o2", "o5"}
    assert len(tables["fact_items"]) == 4


def test_revenue_and_freight_totals(built):
    fi = built[0]["fact_items"]
    assert fi["price"].sum() == pytest.approx(430.0)
    assert fi["freight_value"].sum() == pytest.approx(43.0)


def test_customer_is_the_real_person_not_customer_id(built):
    tables, _ = built
    dc = tables["dim_customer"].set_index("customer_key")
    assert set(dc.index) == {"u1", "u2"}
    assert dc.loc["u1", "order_count"] == 2
    assert dc.loc["u1", "state"] == "RJ"                       # city and state come from the latest order
    assert dc.loc["u1", "city"] == "Rio De Janeiro"
    assert dc.loc["u1", "state_name"] == "Rio de Janeiro" and dc.loc["u2", "state_name"] == "Sao Paulo"
    assert (dc["country"] == "Brazil").all()
    assert (dc["order_count"] >= 2).mean() == pytest.approx(0.5)


def test_first_order_cohort_and_months_since_first(built):
    fo = built[0]["fact_orders"].set_index("order_id")
    assert fo.loc["o1", "is_first_order"] == 1 and fo.loc["o2", "is_first_order"] == 0
    assert fo.loc["o5", "is_first_order"] == 1                 # u2's canceled order does not count as a first order
    assert fo.loc["o2", "cohort_month"] == pd.Timestamp("2017-02-01")
    assert fo.loc["o2", "months_since_first"] == 2             # February to April
    assert fo.loc["o1", "months_since_first"] == 0


def test_delivery_days_late_flag_and_review(built):
    fo = built[0]["fact_orders"].set_index("order_id")
    assert fo.loc["o1", "delivery_days"] == pytest.approx(10.0)
    assert fo.loc["o1", "delivered_late"] == 0
    assert fo.loc["o2", "delivered_late"] == 1                 # delivered 30 April, promised 20 April
    assert fo.loc["o1", "review_score"] == pytest.approx(4.0)  # mean of 5 and 3
    assert pd.isna(fo.loc["o5", "review_score"])


def test_category_names(built):
    dp = built[0]["dim_product"].set_index("product_id")
    assert dp.loc["p1", "category"] == "Health Beauty"         # translated
    assert dp.loc["p2", "category"] == "Pc Gamer"              # no translation: Portuguese name kept
    assert dp.loc["p3", "category"] == "Unknown"               # no category at all


def test_integrity_checks_pass_and_detect_problems(built):
    tables, _ = built
    assert pdp.checks(tables) == []
    broken = dict(tables)
    broken["dim_product"] = tables["dim_product"].iloc[1:]
    assert any("product_id" in p for p in pdp.checks(broken))


def test_control_totals(built):
    t = pdp.control_totals(built[0])
    assert t["revenue"] == pytest.approx(430.0)
    assert t["orders"] == 3 and t["items_sold"] == 4 and t["customers"] == 2
    assert t["average_order_value"] == pytest.approx(430 / 3, abs=0.01)
    assert t["new_customers"] == 2
    assert t["repeat_rate"] == pytest.approx(0.5)
    assert t["on_time_delivery_rate"] == pytest.approx(2 / 3, abs=1e-4)   # o1 on time, o2 late, o5 on time


def test_empty_window_stops_with_a_clear_message(raw):
    with pytest.raises(SystemExit):
        pdp.build(raw, start="2030-01-01", end="2030-12-31")
