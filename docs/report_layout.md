# Report layout: 3 pages, visual by visual

Canvas for every page: **View > Page view > Fit to page**, **Format > Page > Canvas settings > Type: 16:9** (1280 x 720).
Import the theme first: **View > Themes > Browse for themes > `theme/sales_theme.json`**.

Menu names change a little between Power BI Desktop versions. If a menu is not where this guide says,
search for the name in the ribbon search box ("Tell me what you want to do").

Field names are written as `table[column]` for columns and `[Measure]` for measures.

---

## Page 1: Overview ("How are we doing?")

Question answered: how big is the business, is it growing, and when does it grow.

| # | Visual | Fields | Settings |
| --- | --- | --- | --- |
| 1 | Text box (title) | "Olist Sales Performance" | 20 pt, bold |
| 2 | Card (subtitle) | `[Data Range Text]` | 10 pt, grey; turn the category label off |
| 3 | Slicer: Year | `dim_date[Year]` | Style: Tile / horizontal buttons. Single select off |
| 4 | Slicer: State | `dim_customer[state_name]` | Style: Dropdown. Search on |
| 5-9 | 5 cards | `[Revenue]`, `[Orders]`, `[Customers]`, `[AOV]`, `[Revenue YoY %]` | Callout value 28 pt. For YoY: Format > Callout value > fx > Rules: green when >= 0, red when < 0 |
| 10 | Line and clustered column chart | X: `dim_date[Month Start]` (not the date hierarchy). Columns: `[Revenue]`. Line: `[Revenue 3M Average]` | Title "Monthly revenue and 3-month average". X axis type: Categorical so every month shows; turn on data labels only for the line's last point or leave off |
| 11 | Line chart | X: `dim_date[Month]` (sorted by Month Number). Y: `[Revenue YTD]`, `[Revenue YTD LY]` | Title "Year to date: this year vs last year". With the Year slicer on 2018 the two lines are 2018 and 2017 |
| 12 | Area or line chart | X: `dim_date[Month Start]`. Y: `[Revenue Running Total]` | Title "Cumulative revenue". Shows the running total |

Interactions: the Year slicer and State slicer filter every visual on the page. `[Revenue YoY %]` is blank when only 2017 is selected
(there is no 2016 in the window): this is correct, not a bug.

## Page 2: Products and regions ("What sells, and where?")

| # | Visual | Fields | Settings |
| --- | --- | --- | --- |
| 1 | Slicers | Year, State (use **View > Sync slicers** so they follow the choice from page 1) | same style as page 1 |
| 2 | Line and clustered column chart (Pareto) | X: `dim_product[category]`. Columns: `[Revenue]`. Line (secondary axis): `[Cumulative Revenue Share %]` | Filter pane: this visual > category > Top N = 15 by `[Revenue]`. Sort by Revenue descending. Secondary axis 0% to 100% |
| 3 | Bar chart | Y: `dim_product[category]`, X: `[Revenue]` | Top N = 10. Data labels on. Title "Top 10 categories" |
| 4 | Filled map | Location: `dim_customer[state_name]`; Country: `dim_customer[country]`; Color saturation: `[Revenue]`; Tooltips: `[Orders]`, `[AOV]` | In the Data view set `state_name` data category = State or Province, `country` = Country/Region. If the map is blank, use a bar chart of `state_name` instead |
| 5 | Table | `dim_product[category]`, `[Revenue]`, `[Revenue Share %]`, `[Orders]`, `[AOV]`, `[Revenue YoY %]`, `[Category Rank]` | Sort by Category Rank. Conditional data bars on Revenue |
| 6 | Card | `[Freight % of Revenue]` | shows how much of the price is shipping |

Do not add `[Avg Review Score]` or `[Customers]` to visuals that have a category on the axis: they come from `fact_orders`,
and product filters do not reach it (see "Why two fact tables" in the README).

## Page 3: Customers and retention ("Do people come back?")

| # | Visual | Fields | Settings |
| --- | --- | --- | --- |
| 1 | Slicers | Year, State (synced) | as before |
| 2-6 | 5 cards | `[Customers]`, `[New Customers]`, `[Repeat Rate]`, `[Avg Review Score]`, `[On-Time Delivery %]` | |
| 7 | Stacked column chart | X: `dim_date[Month Start]`. Y: `[New Customers]`, `[Returning Customers]` | Title "New vs returning customers per month" |
| 8 | Scatter chart | X: `[On-Time Delivery %]`. Y: `[Avg Review Score]`. Details: `dim_customer[state_name]`. Size: `[Orders]` | Title "Late deliveries and review scores, by state". Turn on the trend line (Analytics pane) |
| 9 | Matrix (cohort retention) | Rows: `fact_orders[cohort_month]` (format "mmm yyyy"). Columns: `fact_orders[months_since_first]`. Values: `[Retention %]` | Filter this visual: `months_since_first` <= 12. Cell elements > Background color > Gradient (white to blue). Number format 0.0%. **Edit interactions** (Format > Edit interactions): set the Year slicer to "None" for this matrix, otherwise the matrix loses months |
| 10 | Text box | One or two sentences of insight written after you have seen your numbers | Template: "Only X% of customers placed a second order; retention is the main opportunity." Fill X from `[Repeat Rate]`. Never write a number you did not read from your own report |

How to read the matrix: each row is the group of customers who first ordered in that month. The number at month N is the share of that
group who ordered again N months later. Month 0 is always 100%. The most recent cohorts have fewer months to show.

---

## Polish checklist (30 minutes, worth doing)

- [ ] Same left/right margin on every page; align visuals with **Format > Align**; equal gaps (**Format > Distribute**).
- [ ] Every visual has a plain-language title; axis titles only where the unit is not obvious.
- [ ] Number formats: currency `"R$" #,##0`, percentages 0.0%, no more than one decimal.
- [ ] Page navigator: **Insert > Buttons > Navigator > Page navigator**, placed in the same spot on every page.
- [ ] Reset button: create a bookmark with no filters (**View > Bookmarks > Add**), then **Insert > Buttons > Bookmark** pointing to it.
- [ ] Alt text on each visual (**Format > General > Alt text**) and a sensible tab order (**View > Selection pane**).
- [ ] Rename the pages exactly: `Overview`, `Products and regions`, `Customers and retention`.
- [ ] Check with a colleague at arm's length: can they say what each page is about in 5 seconds?
