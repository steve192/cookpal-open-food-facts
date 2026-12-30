# Open Food Facts data for CookPal

The packaged foods of [Open Food Facts](https://world.openfoodfacts.org) in a small file:
barcode, name, brand, package and serving size, countries and the values of the nutrition table. CookPal servers that
have Open Food Facts turned on download it from here.

**[Download the current data](https://github.com/steve192/cookpal-open-food-facts/releases/tag/data)**

## Licence

The data comes from Open Food Facts and its contributors. This whole repository, with the data in
its release, is available under the [Open Database License (ODbL) 1.0](LICENSE). Its contents are
under the [Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/). You may
use, share and change the data. If you pass it on or offer something made with it, name Open Food
Facts, and share a changed database under the same licence.

Something is wrong with a product? Please correct it at
[Open Food Facts](https://world.openfoodfacts.org). It arrives here with the next update.

## The files

`products-<day of the export>-<start of its SHA-256>.jsonl.gz` is gzipped [JSON Lines](https://jsonlines.org). The first line names source,
licence and the day of the export. Every other line is a product:

```json
{"barcode":"4006381333931","name":"Invented oats","brand":"Example Mill","unit":"g","packageSize":500.0,"servingKind":"portion","servingSize":50.0,"scans":7,"countries":["germany","united-kingdom"],"energyKcal":372.0,"fat":7.0,"saturatedFat":1.3,"carbohydrates":58.7,"sugar":0.7,"fibre":10.0,"protein":13.5,"salt":0.02}
```

| | |
|---|---|
| `barcode` | EAN-13 or EAN-8. A UPC-A gets its leading zero |
| `unit` | `g` or `ml`: what the values are for 100 of, and what the package and serving sizes are in |
| `servingSize` | What one of `servingKind` holds: `piece`, `slice`, `bar`, or the `portion` the package names |
| `scans` | How many people scanned it with Open Food Facts lately. Useful to sort by |
| `countries` | Where it is sold, in English as Open Food Facts names them |
| the nutrients | Per 100, calories in kcal and the rest in grams |

A key that is not there was not known. Always there are `barcode`, `name`, `unit`, `scans`,
`energyKcal`, `fat`, `carbohydrates` and `protein`.

`products.json` names that file and describes it: the day of the export, the number of products, size
and SHA-256. Start there, as the other name changes with every update.

### What differs from the export

Values are taken over as they are, rounded to two decimals (calories to one). Left out are

- products without a name, calories, fat, carbohydrates or protein,
- numbers that are no valid barcode, and barcodes a shop prints itself,
- products whose values cannot be true: more than 900 kcal, or more than 100 g in 100 g,
- single values that cannot be true, such as more sugar than carbohydrates. The product stays.

The export does not say whether values are for 100 g or 100 ml. That follows from the package size,
or else from the serving size.

A serving of "2 cookies (28 g)" becomes a `piece` of 14 g, where the text names something people
count. Servings as large as the package are left out, and so are those of 100 without a count and
those in ml for a product in g or the other way round.

## Updating the data

Start the workflow **Update the data** by hand under Actions. It reads the export of the day,
converts and checks it, and puts the new files in place of the old ones. There is one release,
`data`, and it is the only one: nothing old is kept, and no data is committed. If a run breaks off,
start it again.

Before anything is replaced, the finished file is read again. Every line has to keep to the format,
at least nine in ten of the last number of products have to be there, a few well-known products
need their usual calories, and 500 random products have to match their rows in the export. If
anything fails, the published files stay as they are. The new products are uploaded beside the old
ones, and only then does `products.json` name them. A run
that breaks off while `products.json` is replaced leaves none, and the next one then has no last
number to compare with.

On your own computer, with Python 3.14 and nothing else:

```bash
python -m unittest
python -m converter out                        # downloads the export, about 1.6 GB
python -m converter out --export products.csv.gz   # or takes one you already have
```
