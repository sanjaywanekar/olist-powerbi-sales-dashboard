"""Turn the raw Olist CSV files into a small star schema for Power BI.

    python prepare_data.py                      # reads data/raw, writes powerbi_data/
    python prepare_data.py --start 2017-01-01 --end 2018-08-31

Why this step exists
  Power BI works best with a "star schema": a few narrow fact tables (events) that point to small
  dimension tables (customers, products, dates). The raw Olist data is 8 files in a different shape, so this
  script joins and cleans them once, in a repeatable way, and prints CONTROL TOTALS. After you build the
  report, the cards in Power BI must show the same numbers as the control totals. That is how you prove the
  DAX measures are right.

Output (powerbi_data/)
  fact_items.csv     one row per order item        order_id, order_item_id, order_date, customer_key, product_id,
                                                   seller_id, price, freight_value
  fact_orders.csv    one row per order             order_id, customer_key, order_date, order_status, review_score,
                                                   delivery_days, delivered_late, is_first_order, cohort_month,
                                                   months_since_first
  dim_customer.csv   one row per real customer     customer_key, city, state, state_name, country,
                                                   first_order_date, order_count
  dim_product.csv    one row per product           product_id, category, weight_g
  control_totals.json / control_totals.md          numbers to compare with Power BI

Decisions (all printed, none hidden)
  * Orders with status canceled or unavailable are dropped: they did not produce sales.
  * Orders without any item are dropped (nothing to count).
  * Only orders from --start to --end are kept. The real data has a handful of orders in 2016 and after
    August 2018, which would distort year-over-year charts.
  * "New vs returning" is measured inside that window: a customer's first order in the window is "new".
  * customer_key = customer_unique_id (the real person). customer_id changes with every order in Olist, so
    counting it would make every customer look like a one-time buyer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAW_FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "translation": "product_category_name_translation.csv",
}
DROP_STATUSES = ("canceled", "unavailable")
STATE_NAMES = {   # Brazilian states: Power BI maps full names far more reliably than two-letter codes
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapa", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceara",
    "DF": "Distrito Federal", "ES": "Espirito Santo", "GO": "Goias", "MA": "Maranhao", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Para", "PB": "Paraiba", "PR": "Parana",
    "PE": "Pernambuco", "PI": "Piaui", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondonia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "Sao Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}
DEFAULT_START, DEFAULT_END = "2017-01-01", "2018-08-31"


def read_raw(raw_dir: Path) -> dict[str, pd.DataFrame]:
    missing = [f for f in RAW_FILES.values() if not (raw_dir / f).exists()]
    if missing:
        raise SystemExit(
            f"Missing files in {raw_dir}:\n  " + "\n  ".join(missing) +
            "\nDownload the Olist dataset from Kaggle and unzip all CSV files into that folder.")
    return {key: pd.read_csv(raw_dir / fname) for key, fname in RAW_FILES.items()}


def build(raw: dict[str, pd.DataFrame], start: str = DEFAULT_START, end: str = DEFAULT_END):
    """Return (tables, log). tables = dict of DataFrames to save; log = counts of what was removed."""
    log: dict = {}
    orders = raw["orders"].copy()
    for col in ("order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"):
        orders[col] = pd.to_datetime(orders[col], errors="coerce")
    log["orders_in_raw_file"] = len(orders)

    orders = orders.dropna(subset=["order_purchase_timestamp"])
    before = len(orders)
    orders = orders[~orders["order_status"].isin(DROP_STATUSES)]
    log["dropped_canceled_or_unavailable"] = before - len(orders)

    items = raw["items"].copy()
    before = len(orders)
    orders = orders[orders["order_id"].isin(items["order_id"])]
    log["dropped_orders_without_items"] = before - len(orders)

    orders["order_date"] = orders["order_purchase_timestamp"].dt.normalize()
    before = len(orders)
    orders = orders[(orders["order_date"] >= pd.Timestamp(start)) & (orders["order_date"] <= pd.Timestamp(end))]
    log["dropped_outside_date_window"] = before - len(orders)
    if orders.empty:
        raise SystemExit(f"No orders between {start} and {end}. Check --start and --end.")

    # ---- customers: the real person is customer_unique_id --------------------------------------------
    cust = raw["customers"][["customer_id", "customer_unique_id", "customer_city", "customer_state"]]
    orders = orders.merge(cust, on="customer_id", how="left", validate="many_to_one")
    orders = orders.rename(columns={"customer_unique_id": "customer_key"})
    orders = orders.dropna(subset=["customer_key"])

    # ---- first order, cohort, months since first order -----------------------------------------------
    orders = orders.sort_values(["customer_key", "order_purchase_timestamp", "order_id"]).reset_index(drop=True)
    orders["is_first_order"] = (orders.groupby("customer_key").cumcount() == 0).astype(int)
    first_ts = orders.groupby("customer_key")["order_date"].transform("min")
    orders["cohort_month"] = first_ts.dt.to_period("M").dt.to_timestamp()
    order_month = orders["order_date"].dt.to_period("M").dt.to_timestamp()
    orders["months_since_first"] = ((order_month.dt.year - orders["cohort_month"].dt.year) * 12
                                    + (order_month.dt.month - orders["cohort_month"].dt.month)).astype(int)

    # ---- delivery experience -------------------------------------------------------------------------
    days = (orders["order_delivered_customer_date"] - orders["order_purchase_timestamp"]).dt.total_seconds() / 86400
    log["delivery_dates_before_purchase_set_blank"] = int((days < 0).sum())
    orders["delivery_days"] = days.where(days >= 0).round(1)
    delivered = orders["order_delivered_customer_date"].notna() & orders["order_estimated_delivery_date"].notna()
    late = (orders["order_delivered_customer_date"] > orders["order_estimated_delivery_date"]).astype("Int64")
    orders["delivered_late"] = late.where(delivered)

    # ---- review score per order (some orders have several reviews: take the mean) -------------------
    rev = raw["reviews"].groupby("order_id")["review_score"].mean().round(2)
    orders["review_score"] = orders["order_id"].map(rev)

    # ---- fact tables ----------------------------------------------------------------------------------
    fact_orders = orders[["order_id", "customer_key", "order_date", "order_status", "review_score", "delivery_days",
                          "delivered_late", "is_first_order", "cohort_month", "months_since_first"]].copy()
    if fact_orders["order_id"].duplicated().any():
        raise SystemExit("order_id is not unique in fact_orders: check the raw orders file.")

    key = orders[["order_id", "customer_key", "order_date"]]
    fact_items = items.merge(key, on="order_id", how="inner", validate="many_to_one")
    fact_items = fact_items[["order_id", "order_item_id", "order_date", "customer_key", "product_id", "seller_id",
                             "price", "freight_value"]].sort_values(["order_date", "order_id", "order_item_id"])

    # ---- dimensions -----------------------------------------------------------------------------------
    latest = orders.sort_values("order_purchase_timestamp").groupby("customer_key").tail(1)
    counts = orders.groupby("customer_key")["order_id"].nunique().rename("order_count")
    first_date = orders.groupby("customer_key")["order_date"].min().rename("first_order_date")
    dim_customer = (latest[["customer_key", "customer_city", "customer_state"]]
                    .rename(columns={"customer_city": "city", "customer_state": "state"})
                    .merge(first_date, on="customer_key").merge(counts, on="customer_key"))
    dim_customer["city"] = dim_customer["city"].astype(str).str.strip().str.title()
    dim_customer["state_name"] = dim_customer["state"].map(STATE_NAMES).fillna(dim_customer["state"])
    dim_customer["country"] = "Brazil"
    dim_customer = dim_customer[["customer_key", "city", "state", "state_name", "country", "first_order_date", "order_count"]]

    prod = raw["products"][["product_id", "product_category_name", "product_weight_g"]].copy()
    tr = raw["translation"].drop_duplicates("product_category_name")
    prod = prod.merge(tr, on="product_category_name", how="left")
    cat = prod["product_category_name_english"].fillna(prod["product_category_name"]).fillna("unknown")
    prod["category"] = cat.str.replace("_", " ").str.strip().str.title()
    dim_product = prod[["product_id", "category", "product_weight_g"]].rename(columns={"product_weight_g": "weight_g"})
    dim_product = dim_product[dim_product["product_id"].isin(fact_items["product_id"])]

    tables = {"fact_items": fact_items, "fact_orders": fact_orders,
              "dim_customer": dim_customer.sort_values("customer_key"),
              "dim_product": dim_product.sort_values("product_id")}
    log["kept_orders"] = len(fact_orders)
    log["kept_items"] = len(fact_items)
    return tables, log


def checks(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Referential integrity: every key in a fact table must exist in its dimension. Returns problems found."""
    fi, fo, dc, dp = (tables[k] for k in ("fact_items", "fact_orders", "dim_customer", "dim_product"))
    problems = []
    if not dc["customer_key"].is_unique:
        problems.append("dim_customer.customer_key is not unique")
    if not dp["product_id"].is_unique:
        problems.append("dim_product.product_id is not unique")
    if not fi["customer_key"].isin(dc["customer_key"]).all():
        problems.append("fact_items has customer_key values missing from dim_customer")
    if not fo["customer_key"].isin(dc["customer_key"]).all():
        problems.append("fact_orders has customer_key values missing from dim_customer")
    if not fi["product_id"].isin(dp["product_id"]).all():
        problems.append("fact_items has product_id values missing from dim_product")
    if fi.duplicated(["order_id", "order_item_id"]).any():
        problems.append("fact_items has duplicate (order_id, order_item_id)")
    if set(fi["order_id"]) != set(fo["order_id"]):
        problems.append("fact_items and fact_orders do not contain the same orders")
    return problems


def control_totals(tables: dict[str, pd.DataFrame]) -> dict:
    """Numbers that the Power BI cards must reproduce."""
    fi, fo, dc, dp = (tables[k] for k in ("fact_items", "fact_orders", "dim_customer", "dim_product"))
    revenue = float(fi["price"].sum())
    last = fi["order_date"].max()
    ly_cut = last - pd.DateOffset(years=1)
    cur_ytd = fi[(fi["order_date"].dt.year == last.year) & (fi["order_date"] <= last)]["price"].sum()
    ly_ytd = fi[(fi["order_date"].dt.year == last.year - 1) & (fi["order_date"] <= ly_cut)]["price"].sum()
    by_year = fi.groupby(fi["order_date"].dt.year)["price"].sum()
    by_month = fi.groupby(fi["order_date"].dt.to_period("M"))["price"].sum()
    delivered = fo["delivered_late"].dropna()
    top_cat = (fi.merge(dp, on="product_id").groupby("category")["price"].sum().sort_values(ascending=False).head(5))
    return {
        "first_order_date": str(fi["order_date"].min().date()),
        "last_order_date": str(last.date()),
        "orders": int(fi["order_id"].nunique()),
        "items_sold": int(len(fi)),
        "customers": int(fo["customer_key"].nunique()),
        "revenue": round(revenue, 2),
        "freight": round(float(fi["freight_value"].sum()), 2),
        "average_order_value": round(revenue / fi["order_id"].nunique(), 2),
        "revenue_by_year": {str(k): round(float(v), 2) for k, v in by_year.items()},
        "revenue_best_month": {"month": str(by_month.idxmax()), "revenue": round(float(by_month.max()), 2)},
        "like_for_like_yoy": {"current_ytd": round(float(cur_ytd), 2), "last_year_same_days": round(float(ly_ytd), 2),
                              "growth": round(float(cur_ytd / ly_ytd - 1), 4) if ly_ytd else None},
        "new_customers": int(fo["is_first_order"].sum()),
        "repeat_customers_2plus_orders": int((dc["order_count"] >= 2).sum()),
        "repeat_rate": round(float((dc["order_count"] >= 2).mean()), 4),
        "avg_review_score": round(float(fo["review_score"].mean()), 3),
        "on_time_delivery_rate": round(float((delivered == 0).mean()), 4) if len(delivered) else None,
        "top_categories_by_revenue": {k: round(float(v), 2) for k, v in top_cat.items()},
    }


def write_outputs(tables: dict[str, pd.DataFrame], totals: dict, log: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False, date_format="%Y-%m-%d", encoding="utf-8")
    (out_dir / "control_totals.json").write_text(json.dumps({"totals": totals, "prep_log": log}, indent=2), encoding="utf-8")
    t = totals
    md = ["# Control totals (compare these with the Power BI cards)", "",
          f"Orders from {t['first_order_date']} to {t['last_order_date']}.", "",
          "| Measure | Expected value |", "| --- | --- |",
          f"| Revenue (sum of price) | {t['revenue']:,.2f} |",
          f"| Freight | {t['freight']:,.2f} |",
          f"| Orders | {t['orders']:,} |",
          f"| Items sold | {t['items_sold']:,} |",
          f"| Customers | {t['customers']:,} |",
          f"| Average order value | {t['average_order_value']:,.2f} |",
          f"| New customers (first order in window) | {t['new_customers']:,} |",
          f"| Customers with 2+ orders | {t['repeat_customers_2plus_orders']:,} ({t['repeat_rate']:.2%}) |",
          f"| Average review score | {t['avg_review_score']:.3f} |"]
    if t["on_time_delivery_rate"] is not None:
        md.append(f"| On-time delivery rate | {t['on_time_delivery_rate']:.2%} |")
    md += ["", "Revenue by year:", ""] + [f"- {y}: {v:,.2f}" for y, v in t["revenue_by_year"].items()]
    y = t["like_for_like_yoy"]
    if y["growth"] is not None:
        md += ["", f"Like-for-like growth: {y['current_ytd']:,.2f} vs {y['last_year_same_days']:,.2f} "
                   f"in the same days a year earlier = {y['growth']:+.1%}"]
    md += ["", "Top categories by revenue:", ""] + [f"- {k}: {v:,.2f}" for k, v in t["top_categories_by_revenue"].items()]
    (out_dir / "control_totals.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Prepare Olist data for Power BI")
    ap.add_argument("--raw", type=Path, default=Path("data/raw"), help="folder with the Olist CSV files")
    ap.add_argument("--out", type=Path, default=Path("powerbi_data"), help="output folder")
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--end", default=DEFAULT_END)
    a = ap.parse_args(argv)

    raw = read_raw(a.raw)
    tables, log = build(raw, a.start, a.end)
    problems = checks(tables)
    if problems:
        print("PROBLEMS FOUND:\n  " + "\n  ".join(problems))
        return 1
    totals = control_totals(tables)
    write_outputs(tables, totals, log, a.out)

    print("What the script removed or kept:")
    for k, v in log.items():
        print(f"  {k.replace('_', ' '):<45}{v:>10,}")
    print(f"\nWrote {len(tables)} tables to {a.out}/")
    for name, df in tables.items():
        print(f"  {name:<14}{len(df):>9,} rows   {len(df.columns)} columns")
    print("\nControl totals (Power BI must match these):")
    print((a.out / "control_totals.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
