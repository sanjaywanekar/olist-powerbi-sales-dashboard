# Olist Sales Dashboard (Power BI)

A 3-page Power BI report on 97,905 orders from the Olist Brazilian e-commerce dataset: sales performance, products and regions,
and customer retention. Built on a star-schema data model with DAX measures for year-over-year growth, running totals and cohort retention.

**Report preview:** [Download the 3-page PDF](docs/olist_sales.pdf)

`Power BI` `DAX` `Power Query` `Python` `pandas`

---

## Key findings (from the report)

- Revenue for Jan to Aug 2018 was R$ 7.34M, **up 142.3%** on the same days of 2017 (R$ 3.03M). The comparison is like-for-like: the data ends in August 2018, so 8 months are not set against all 12 months of 2017.
- **Health Beauty** is the largest category at 9.3% of revenue; the **top 5 categories make up 39.9%** (Health Beauty, Watches Gifts, Bed Bath Table, Sports Leisure, Computers Accessories).
- Only **3.0% of customers (2,874 of 94,703) ordered more than once**, so almost all revenue comes from first-time buyers. In the monthly cohorts about 0.5% come back in month 1.
- On-time delivery is 91.9% and the average review score is 4.12. Across states, a higher on-time rate goes with a higher average review score (visual pattern on the scatter plot, not a causal test).
- Freight is 16.6% of product revenue; average order value is R$ 137.37.

## Pages

| Page | Question | Main visuals |
| --- | --- | --- |
| Overview | How big is the business and is it growing? | revenue, orders, customers, AOV, YoY % cards; monthly revenue with 3-month average; year-to-date vs last year; running total |
| Products and regions | What sells and where? | Pareto of categories, top 10 bar, map of revenue by state, category table |
| Customers and retention | Do people come back? | new vs returning customers, cohort retention matrix, delivery vs review score |

![Overview](docs/images/page1_overview.png)
![Products and regions](docs/images/page2_products.png)
![Customers and retention](docs/images/page3_customers.png)

## Data model

Star schema with two fact tables sharing two dimensions:

```
dim_product ──┐
              ▼
dim_date ──► fact_items ◄── dim_customer
   │                              │
   └─────► fact_orders ◄──────────┘
```

- `fact_items`: one row per order item (price, freight).
- `fact_orders`: one row per order (review score, delivery days, first-order flag, cohort month).
- `dim_customer`, `dim_product`, `dim_date` (built in DAX).

The customer is `customer_unique_id`, the real person; Olist's `customer_id` changes with every order.

## DAX highlights

- **Like-for-like YoY:** last year's period is capped at the same calendar day as the last day of data, so 8 months of 2018 are not compared with all 12 months of 2017.
- **Running total and 3-month average** with `FILTER`, `ALL`, `DATESINPERIOD`.
- **Cohort retention:** cohort size fixed with `CALCULATE`, ratio with `DIVIDE`.
- **Pareto:** cumulative revenue share by category with `ALLSELECTED` and `SUMX`.

All measures are in [`dax/02_measures.dax`](dax/02_measures.dax).

## How the numbers were checked

`prepare_data.py` computes control totals independently in pandas (revenue, orders, customers, repeat rate, average review score, on-time rate).
The Power BI cards (revenue R$ 13,449,529.68, 97,905 orders, 94,703 customers, repeat rate 3.03%, review score 4.118, on-time 91.87%, 2018 vs 2017 like-for-like growth) were compared with them and match. See `powerbi_data/control_totals.md` after you run the script.

## Data preparation

```bash
pip install -r requirements.txt
pytest tests -q                 # 9 checks
python prepare_data.py          # raw CSVs in data/raw -> tidy tables in powerbi_data
```

Choices: canceled and unavailable orders removed; orders from 2017-01-01 to 2018-08-31 kept (2016 and the end of 2018 have only a few orders);
new vs returning measured inside that window.

## Limitations

- One marketplace, about 20 months of data; results are not claimed to apply elsewhere.
- Customers rarely return in this data, so retention figures are low and the cohort matrix is mostly small numbers.
- Revenue is the product price in Brazilian reais, excluding freight.
- Product filters do not apply to order-level measures (review score, customers) by design.

## Data

Olist Brazilian E-Commerce Public Dataset (Kaggle). The data files and the `.pbix` file are not included in this repository; check the dataset page for its licence before reusing the data.