-- Tables for the invented dataset in data/, plus two views the checks build on.
CREATE TABLE jurisdictions (jur_code TEXT PRIMARY KEY, name TEXT, state TEXT, level TEXT);
CREATE TABLE rates (jur_code TEXT, rate REAL, effective_from TEXT, effective_to TEXT);
CREATE TABLE merchants (merchant_id TEXT PRIMARY KEY, name TEXT);
CREATE TABLE registrations (merchant_id TEXT, state TEXT, frequency TEXT, registered_on TEXT);
CREATE TABLE exemption_certificates (cert_id TEXT PRIMARY KEY, merchant_id TEXT, customer_id TEXT, state TEXT,
  valid_from TEXT, valid_to TEXT);
CREATE TABLE transactions (txn_id TEXT PRIMARY KEY, merchant_id TEXT, txn_date TEXT, customer_id TEXT,
  ship_state TEXT, local_jur TEXT, channel TEXT, amount REAL, exemption_cert_id TEXT, tax_collected REAL);
CREATE TABLE returns (return_id TEXT PRIMARY KEY, merchant_id TEXT, state TEXT, period TEXT, due_date TEXT,
  status TEXT);
CREATE TABLE return_lines (return_id TEXT, jur_code TEXT, gross_sales REAL, marketplace_sales REAL,
  exempt_sales REAL, taxable_sales REAL, state_tax REAL, local_tax REAL);

-- Every sale with the rates in force on the sale date and how it should be treated on the return.
CREATE VIEW txn_rated AS
SELECT t.*,
  (SELECT r.rate FROM rates r WHERE r.jur_code = t.ship_state AND t.txn_date >= r.effective_from
     AND (r.effective_to = '' OR t.txn_date <= r.effective_to)) AS state_rate,
  (SELECT r.rate FROM rates r WHERE r.jur_code = t.local_jur AND t.txn_date >= r.effective_from
     AND (r.effective_to = '' OR t.txn_date <= r.effective_to)) AS local_rate,
  CASE
    WHEN t.channel = 'marketplace' THEN 'marketplace'
    WHEN t.exemption_cert_id <> '' AND EXISTS (
      SELECT 1 FROM exemption_certificates c
      WHERE c.cert_id = t.exemption_cert_id AND c.merchant_id = t.merchant_id
        AND c.customer_id = t.customer_id AND c.state = t.ship_state
        AND t.txn_date BETWEEN c.valid_from AND c.valid_to) THEN 'exempt'
    ELSE 'taxable'
  END AS treatment
FROM transactions t;

-- What each return line should say, recomputed from the sales.
CREATE VIEW expected_lines AS
SELECT merchant_id, ship_state AS state, substr(txn_date, 1, 7) AS period, local_jur AS jur_code,
  ROUND(SUM(amount), 2) AS gross_sales,
  ROUND(SUM(CASE WHEN treatment = 'marketplace' THEN amount ELSE 0 END), 2) AS marketplace_sales,
  ROUND(SUM(CASE WHEN treatment = 'exempt' THEN amount ELSE 0 END), 2) AS exempt_sales,
  ROUND(SUM(CASE WHEN treatment = 'taxable' THEN amount ELSE 0 END), 2) AS taxable_sales,
  ROUND(SUM(CASE WHEN treatment = 'taxable' THEN amount * state_rate ELSE 0 END), 2) AS state_tax,
  ROUND(SUM(CASE WHEN treatment = 'taxable' THEN amount * local_rate ELSE 0 END), 2) AS local_tax,
  ROUND(SUM(tax_collected), 2) AS tax_collected
FROM txn_rated
GROUP BY merchant_id, ship_state, substr(txn_date, 1, 7), local_jur;

-- What the prepared returns actually say.
CREATE VIEW reported_lines AS
SELECT r.merchant_id, r.state, r.period, r.status, r.due_date, l.*
FROM return_lines l JOIN returns r USING (return_id);
