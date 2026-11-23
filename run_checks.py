"""Load data/ into SQLite, run every check in checks.sql, and print the review queue.

usage: python3 run_checks.py            (prints results)
       python3 run_checks.py --json     (prints results as JSON, used by the tests)
"""
import csv, glob, json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))

def load():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(HERE, "schema.sql")).read())
    for path in sorted(glob.glob(os.path.join(HERE, "data", "*.csv"))):
        table = os.path.basename(path)[:-4]
        with open(path) as f:
            rows = list(csv.reader(f))
        cols = rows[0]
        db.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", rows[1:])
    return db

def parse_checks():
    text = open(os.path.join(HERE, "checks.sql")).read()
    parts = re.split(r"^-- check: (.+)$", text, flags=re.M)
    out = []
    for header, body in zip(parts[1::2], parts[2::2]):
        cid, severity, title = [x.strip() for x in header.split("|")]
        out.append(dict(id=cid, severity=severity, title=title, sql=body.strip()))
    return out

def return_key(check_id, row):
    """Which return a finding belongs to (same rule as the browser demo)."""
    if "return_id" in row:
        return row["return_id"]
    if check_id in ("missing_return", "exemption_certificates"):
        period = row.get("period") or row["txn_date"][:7]
        state = row.get("state") or row["ship_state"]
        return f"R-{row['merchant_id']}-{state}-{period}"
    raise KeyError(check_id)

def run():
    db = load()
    db.row_factory = sqlite3.Row
    results = []
    for c in parse_checks():
        rows = [dict(r) for r in db.execute(c["sql"])]
        results.append(dict(c, rows=rows))
    db.execute("CREATE TEMP TABLE check_hits (return_key TEXT, check_id TEXT, severity TEXT)")
    for c in results:
        for k in sorted({return_key(c["id"], r) for r in c["rows"]}):
            db.execute("INSERT INTO check_hits VALUES (?,?,?)", (k, c["id"], c["severity"]))
    queue = [dict(r) for r in db.execute(open(os.path.join(HERE, "queue.sql")).read())]
    return results, queue

if __name__ == "__main__":
    results, queue = run()
    if "--json" in sys.argv:
        print(json.dumps(dict(checks=[{k: v for k, v in c.items() if k != "sql"} for c in results], queue=queue), indent=1))
        sys.exit()
    for c in results:
        print(f"\n[{c['severity'].upper()}] {c['id']}: {c['title']}  ({len(c['rows'])} found)")
        for r in c["rows"]:
            print("   ", r)
    print("\nREVIEW QUEUE")
    for q in queue:
        print("   ", q["tier"], "|", q["return_id"], "|", q["tax_due"], "|", q["checks_hit"])
