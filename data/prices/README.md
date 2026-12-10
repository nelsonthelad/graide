# Hand-entered prices

`manual_prices.csv` holds prices for cards the price service does not cover,
or for a demo without internet. A row is used when its `query` (lower case)
appears in what is typed into the app's card box, or when both have the same
card number (`61/88` matches `61/088`), because the app's card reader often
gets the number right when it misreads the name.

Columns: `query`, `name`, `set_name`, then median prices in USD for `raw` and
`psa6` to `psa10` (leave a cell empty if unknown), and `source` (where the
numbers came from, e.g. "eBay sold, Dec 2026").

## Saving prices for the demo cards

On a laptop with internet and `POKEINVEST_API_KEY` in `.env`, look the demo
cards up once and save them here. Then commit the file, and every laptop
shows the same prices without internet or a key:

```bash
python -m graide.pricing "Riolu 76/132" "Kirlia 59/132" --save
```

Each card prints the match it saved; check the set name is right. Running the
command again for a card replaces its row. Saved rows take priority over live
prices, and their `source` records the date they were saved.

If the price service can't be reached, the app also falls back to answers it
saved earlier in `data/interim/price-cache`, however old they are.
