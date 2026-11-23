# Sales tax return checks

SQL checks that run on every prepared monthly sales tax return before it is filed, plus a review queue that puts each return in one of three tiers: **blocked** (a person must fix or clear it), **full review**, or **sampled review**.

**Live demo:** https://pg2342-hub.github.io/sales-tax-return-checks/ (runs the checks in the browser with SQLite)

All data is invented: two made-up states (State A, State B) with made-up local districts and rates, four made-up merchants, and about 2,500 sales from July to October 2026. Nothing describes a real jurisdiction, rate or company.

## The checks (`checks.sql`)
| Check | Tier | Catches |
|---|---|---|
| missing_return | block | No return prepared for a registered state and period, including zero returns (monthly filers in this dataset) |
| missing_jurisdiction | block | A local jurisdiction with sales left off the return |
| sales_totals | block | Gross sales that do not match the sales records |
| deductions | block | Marketplace or exempt sales deducted wrongly |
| exemption_certificates | block | The return deducts a sale as exempt without a valid certificate on the sale date |
| tax_amount | block | Tax that differs from tax at the rates in force on each sale date |
| collected_vs_due | review | Tax collected at checkout more than $25 away from the tax owed (short: the seller pays the gap; over: the extra must be remitted or refunded) |
| swing | review | Taxable sales more than 30% (and $2,000) away from the prior three-month average |

Every check recomputes the return from the sales (`expected_lines` in `schema.sql`) and compares it to what was prepared. Line comparisons allow $1 for rounding; collected_vs_due uses $25 and swing uses 30% and $2,000.

## Planted errors in the October returns
1. A local rate rose on October 1 and one return kept the old rate.
2. A sale was treated as exempt under a certificate that expired the day before the month started.
3. Marketplace sales (where the marketplace collects the tax) were taxed again instead of deducted.
4. A merchant's first sales into a new local district were left off the return.
5. A merchant had sales in a registered state but no return was prepared.
6. One day of sales in one local district never reached the return.

Plus one real event that is not an error: a promotion pushed one merchant's taxable sales up 47%. That return should go to review, not be blocked.

The tests (`tests/test_checks.py`) assert that each error is caught by the right check, that the clean merchant raises nothing, and that the spike lands in review rather than blocked.

The demo sorts returns into blocked, full review and sampled review from the check results. Two rules in the operating plan are not in the demo: a customer's first return in a state always gets full review, and 10% of the sampled pool is drawn for a full read each cycle. CI also regenerates the data and fails if it changes.

## Run it
```
python3 generate_data.py      # rebuilds data/ (fixed seed)
python3 run_checks.py         # prints every finding and the review queue
python3 -m unittest discover -s tests -v
```
Python 3 standard library only. The demo page uses [sql.js](https://github.com/sql-js/sql.js) (MIT), vendored in `vendor/`.
