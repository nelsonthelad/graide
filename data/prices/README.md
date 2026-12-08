# Hand-entered prices

`manual_prices.csv` holds prices for cards the price service does not cover,
or for a demo without internet. A row is used when its `query` (lower case)
appears in what is typed into the app's card box, so keep queries specific,
for example `castform 020/191`.

Columns: `query`, `name`, `set_name`, then median prices in USD for `raw` and
`psa6` to `psa10` (leave a cell empty if unknown), and `source` (where the
numbers came from, e.g. "eBay sold, Dec 2026").
