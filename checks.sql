-- Pre-submission checks for returns that are ready to file.
-- Each block starts with "-- check: <id> | <block or review> | <title>".
-- "block" = the return cannot be filed until a person fixes or clears it.
-- "review" = the return goes to full human review instead of the sampled pool.
-- Line comparisons allow $1.00 for rounding; collected_vs_due uses $25; swing uses 30% and $2,000.

-- check: missing_return | block | No return prepared for a registered state and period (zero returns included)
SELECT g.merchant_id, g.state, p.period, g.frequency,
  ROUND(COALESCE(SUM(e.taxable_sales), 0), 2) AS taxable_sales,
  ROUND(COALESCE(SUM(e.state_tax + e.local_tax), 0), 2) AS tax_at_risk
FROM registrations g
CROSS JOIN (SELECT DISTINCT period FROM returns WHERE status = 'ready_to_file') p
LEFT JOIN expected_lines e ON e.merchant_id = g.merchant_id AND e.state = g.state AND e.period = p.period
WHERE g.frequency = 'monthly'   -- this dataset has monthly filers only; quarterly and annual filers need their own period rule
  AND g.registered_on <= date(p.period || '-01', '+1 month', '-1 day')
  AND NOT EXISTS (SELECT 1 FROM returns r WHERE r.merchant_id = g.merchant_id AND r.state = g.state
                    AND r.period = p.period)
GROUP BY g.merchant_id, g.state, p.period;

-- check: missing_jurisdiction | block | A local jurisdiction with sales is missing from the return
SELECT r.return_id, e.jur_code, e.gross_sales, ROUND(e.state_tax + e.local_tax, 2) AS tax_at_risk
FROM returns r
JOIN expected_lines e ON e.merchant_id = r.merchant_id AND e.state = r.state AND e.period = r.period
WHERE r.status = 'ready_to_file'
  AND NOT EXISTS (SELECT 1 FROM return_lines l WHERE l.return_id = r.return_id AND l.jur_code = e.jur_code);

-- check: sales_totals | block | Gross sales on the return do not match the sales records
SELECT p.return_id, p.jur_code, p.gross_sales AS reported, e.gross_sales AS expected,
  ROUND(p.gross_sales - e.gross_sales, 2) AS difference
FROM reported_lines p
JOIN expected_lines e USING (merchant_id, state, period, jur_code)
WHERE p.status = 'ready_to_file' AND ABS(p.gross_sales - e.gross_sales) > 1;

-- check: deductions | block | Marketplace or exempt sales deducted wrongly
SELECT p.return_id, p.jur_code,
  p.marketplace_sales AS marketplace_reported, e.marketplace_sales AS marketplace_expected,
  p.exempt_sales AS exempt_reported, e.exempt_sales AS exempt_expected
FROM reported_lines p
JOIN expected_lines e USING (merchant_id, state, period, jur_code)
WHERE p.status = 'ready_to_file'
  AND (ABS(p.marketplace_sales - e.marketplace_sales) > 1 OR ABS(p.exempt_sales - e.exempt_sales) > 1);

-- check: exemption_certificates | block | Return deducts a sale as exempt without a valid certificate on the sale date
SELECT t.txn_id, t.merchant_id, t.txn_date, t.ship_state, t.local_jur, t.amount, t.exemption_cert_id,
  CASE
    WHEN c.cert_id IS NULL THEN 'no certificate on file'
    WHEN c.merchant_id <> t.merchant_id THEN 'certificate belongs to another seller'
    WHEN c.customer_id <> t.customer_id THEN 'certificate belongs to another customer'
    WHEN c.state <> t.ship_state THEN 'certificate is for another state'
    WHEN t.txn_date > c.valid_to THEN 'certificate expired ' || c.valid_to
    ELSE 'certificate not yet valid'
  END AS reason
FROM txn_rated t
LEFT JOIN exemption_certificates c ON c.cert_id = t.exemption_cert_id
JOIN reported_lines p ON p.merchant_id = t.merchant_id AND p.state = t.ship_state
  AND p.period = substr(t.txn_date, 1, 7) AND p.jur_code = t.local_jur
JOIN expected_lines e ON e.merchant_id = p.merchant_id AND e.state = p.state AND e.period = p.period
  AND e.jur_code = p.jur_code
WHERE p.status = 'ready_to_file' AND t.exemption_cert_id <> '' AND t.treatment = 'taxable'
  AND p.exempt_sales - e.exempt_sales > 1;   -- only when the return actually deducted more than valid certificates support

-- check: tax_amount | block | Tax on the return differs from tax at the rates in force on each sale date
SELECT p.return_id, p.jur_code,
  ROUND(p.state_tax + p.local_tax, 2) AS reported_tax, ROUND(e.state_tax + e.local_tax, 2) AS expected_tax,
  ROUND((e.state_tax + e.local_tax) - (p.state_tax + p.local_tax), 2) AS owed_minus_reported
FROM reported_lines p
JOIN expected_lines e USING (merchant_id, state, period, jur_code)
WHERE p.status = 'ready_to_file' AND ABS((p.state_tax + p.local_tax) - (e.state_tax + e.local_tax)) > 1;

-- check: collected_vs_due | review | Tax collected at checkout differs from tax owed by more than $25 (short: the seller pays the gap; over: the extra must be remitted or refunded)
SELECT r.return_id, ROUND(SUM(e.tax_collected), 2) AS collected,
  ROUND(SUM(e.state_tax + e.local_tax), 2) AS owed,
  ROUND(SUM(e.state_tax + e.local_tax) - SUM(e.tax_collected), 2) AS owed_minus_collected
FROM returns r
JOIN expected_lines e ON e.merchant_id = r.merchant_id AND e.state = r.state AND e.period = r.period
WHERE r.status = 'ready_to_file'
GROUP BY r.return_id
HAVING ABS(SUM(e.state_tax + e.local_tax) - SUM(e.tax_collected)) > 25;

-- check: swing | review | Taxable sales moved more than 30% (and $2,000) from the prior three months
WITH tot AS (
  SELECT r.return_id, r.merchant_id, r.state, r.period, r.status, SUM(l.taxable_sales) AS taxable
  FROM returns r JOIN return_lines l USING (return_id) GROUP BY r.return_id)
SELECT cur.return_id, ROUND(cur.taxable, 2) AS taxable_now, ROUND(AVG(prev.taxable), 2) AS prior_3_month_avg,
  ROUND(100.0 * (cur.taxable - AVG(prev.taxable)) / AVG(prev.taxable), 1) AS pct_change
FROM tot cur
JOIN tot prev ON prev.merchant_id = cur.merchant_id AND prev.state = cur.state AND prev.status = 'filed'
  AND prev.period < cur.period AND prev.period >= strftime('%Y-%m', date(cur.period || '-01', '-3 months'))
WHERE cur.status = 'ready_to_file'
GROUP BY cur.return_id
HAVING ABS(cur.taxable - AVG(prev.taxable)) > 0.30 * AVG(prev.taxable)
   AND ABS(cur.taxable - AVG(prev.taxable)) > 2000;
