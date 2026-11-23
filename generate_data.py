"""Generate the invented dataset in data/.

Everything here is made up: the two states, their local districts, the rates,
the merchants, customers and sales. Nothing describes a real jurisdiction or a
real company. The data is deterministic (fixed seed) so the tests are stable.

The generator first prepares every return correctly, then plants six errors in
the October 2026 returns (see PLANTED below) so the checks have something to
find, plus one real sales spike that should be reviewed but is not an error.
"""
import csv, random, datetime as dt
from collections import defaultdict

random.seed(7)
OUT = "data"
D = dt.date

jurisdictions = [
    # jur_code, name, state, state_rate applies via state row
    ("SA", "State A", "SA", "state"),
    ("A1", "District A1", "SA", "local"),
    ("A2", "District A2", "SA", "local"),
    ("SB", "State B", "SB", "state"),
    ("B1", "District B1", "SB", "local"),
    ("B2", "District B2", "SB", "local"),
]
rates = [  # jur_code, rate, effective_from, effective_to (inclusive; blank = open)
    ("SA", 0.0600, "2026-01-01", ""),
    ("A1", 0.0100, "2026-01-01", "2026-09-30"),
    ("A1", 0.0150, "2026-10-01", ""),          # local rate rises on October 1
    ("A2", 0.0200, "2026-01-01", ""),
    ("SB", 0.0500, "2026-01-01", ""),
    ("B1", 0.0050, "2026-01-01", ""),
    ("B2", 0.0125, "2026-01-01", ""),
]
merchants = [("M1", "Northwind Outfitters (invented)"),
             ("M2", "Bluebird Coffee Supply (invented)"),
             ("M3", "Copperline Software (invented)"),
             ("M4", "Harbor Tea Company (invented)")]
registrations = [  # merchant, state, frequency, registered_on
    ("M1", "SA", "monthly", "2025-03-01"), ("M1", "SB", "monthly", "2025-06-01"),
    ("M2", "SA", "monthly", "2025-01-15"), ("M2", "SB", "monthly", "2026-05-01"),
    ("M3", "SA", "monthly", "2025-09-01"), ("M3", "SB", "monthly", "2025-09-01"),
    ("M4", "SA", "monthly", "2024-11-01"), ("M4", "SB", "monthly", "2025-02-01"),
]
periods = ["2026-07", "2026-08", "2026-09", "2026-10"]
locals_by_state = {"SA": ["A1", "A2"], "SB": ["B1", "B2"]}

def rate_on(jur, day):
    for j, r, f, t in rates:
        if j == jur and D.fromisoformat(f) <= day and (not t or day <= D.fromisoformat(t)):
            return r
    raise ValueError((jur, day))

def days_in(period):
    y, m = map(int, period.split("-"))
    first = D(y, m, 1)
    nxt = D(y + (m == 12), m % 12 + 1, 1)
    return [first + dt.timedelta(d) for d in range((nxt - first).days)]

# Customers holding exemption certificates (resale or nonprofit), per merchant
certs = []  # cert_id, merchant_id, customer_id, state, valid_from, valid_to
cert_customers = {}
n = 0
for m, _ in merchants:
    for st in ("SA", "SB"):
        n += 1
        cid = f"C{m[-1]}{st[-1]}X"
        certs.append((f"EC{n:03d}", m, cid, st, "2025-01-01", "2027-12-31"))
        cert_customers[(m, st)] = (cid, f"EC{n:03d}")
# M1 also has a customer in State A whose certificate expired on 2026-09-30
certs.append(("EC900", "M1", "C1AY", "SA", "2024-10-01", "2026-09-30"))

txns = []
tid = 0
volume = {"M1": 45, "M2": 30, "M3": 25, "M4": 20}
for m, _ in merchants:
    for p in periods:
        for day in days_in(p):
            for _ in range(random.randint(volume[m] // 10, volume[m] // 4)):
                st = random.choice(["SA", "SB"])
                if m == "M2" and st == "SB" and day < D(2026, 5, 1):
                    continue
                jur = random.choice(locals_by_state[st])
                if m == "M3" and jur == "B2" and p != "2026-10":
                    jur = "B1"                      # M3 only starts selling into B2 in October
                amount = round(random.uniform(20, 900), 2)
                if m == "M3" and p == "2026-10" and day.day <= 15:
                    amount = round(amount * 3, 2)  # a real October promotion: sales spike
                channel = "marketplace" if (m == "M1" and random.random() < 0.15) else "direct"
                cust, cert = f"C{random.randint(100, 999)}", ""
                if channel == "direct" and random.random() < 0.06:
                    cust, cert = cert_customers[(m, st)]
                tid += 1
                txns.append(dict(txn_id=f"T{tid:05d}", merchant_id=m, txn_date=day.isoformat(),
                                 customer_id=cust, ship_state=st, local_jur=jur, channel=channel,
                                 amount=amount, exemption_cert_id=cert))
# The sale to the customer with the expired certificate (October, State A, District A2)
tid += 1
txns.append(dict(txn_id=f"T{tid:05d}", merchant_id="M1", txn_date="2026-10-14", customer_id="C1AY",
                 ship_state="SA", local_jur="A2", channel="direct", amount=4800.00, exemption_cert_id="EC900"))

# Tax collected at checkout: correct rate, except M2's checkout kept the old A1 rate in October
for t in txns:
    day = D.fromisoformat(t["txn_date"])
    if t["channel"] == "marketplace" or t["exemption_cert_id"]:
        t["tax_collected"] = 0.0
        continue
    local = rate_on(t["local_jur"], day)
    if t["merchant_id"] == "M2" and t["local_jur"] == "A1" and day >= D(2026, 10, 1):
        local = 0.0100
    t["tax_collected"] = round(t["amount"] * (rate_on(t["ship_state"], day) + local), 2)

# Prepare every return correctly
cert_ok = {c[0]: c for c in certs}
def valid_cert(t):
    c = cert_ok.get(t["exemption_cert_id"])
    if not c:
        return False
    d = D.fromisoformat(t["txn_date"])
    return c[1] == t["merchant_id"] and c[2] == t["customer_id"] and c[3] == t["ship_state"] \
        and D.fromisoformat(c[4]) <= d <= D.fromisoformat(c[5])

agg = defaultdict(lambda: dict(gross=0.0, mkt=0.0, exempt=0.0, taxable=0.0, state_tax=0.0, local_tax=0.0))
for t in txns:
    key = (t["merchant_id"], t["ship_state"], t["txn_date"][:7], t["local_jur"])
    a = agg[key]; d = D.fromisoformat(t["txn_date"])
    a["gross"] += t["amount"]
    if t["channel"] == "marketplace":
        a["mkt"] += t["amount"]
    elif t["exemption_cert_id"] and valid_cert(t):
        a["exempt"] += t["amount"]
    else:
        a["taxable"] += t["amount"]
        a["state_tax"] += t["amount"] * rate_on(t["ship_state"], d)
        a["local_tax"] += t["amount"] * rate_on(t["local_jur"], d)

returns, lines = [], []
for m, st, freq, reg in registrations:
    for p in periods:
        y, mo = map(int, p.split("-"))
        # invented filing rule: due on the last day of the following month
        ny, nm = y + (mo == 12), mo % 12 + 1
        due = D(ny + (nm == 12), nm % 12 + 1, 1) - dt.timedelta(1)
        rid = f"R-{m}-{st}-{p}"
        status = "filed" if p != "2026-10" else "ready_to_file"
        returns.append(dict(return_id=rid, merchant_id=m, state=st, period=p,
                            due_date=due.isoformat(), status=status))
        for jur in locals_by_state[st]:
            a = agg.get((m, st, p, jur))
            if not a:
                continue
            lines.append(dict(return_id=rid, jur_code=jur, gross_sales=round(a["gross"], 2),
                              marketplace_sales=round(a["mkt"], 2), exempt_sales=round(a["exempt"], 2),
                              taxable_sales=round(a["taxable"], 2), state_tax=round(a["state_tax"], 2),
                              local_tax=round(a["local_tax"], 2)))

# ---- PLANTED problems in the October returns ----
PLANTED = {}
L = {(l["return_id"], l["jur_code"]): l for l in lines}
# 1. M2 State A: District A1 local tax computed at the old 1.0% rate
l = L[("R-M2-SA-2026-10", "A1")]
l["local_tax"] = round(l["taxable_sales"] * 0.0100, 2)
PLANTED["rate_change_missed"] = "R-M2-SA-2026-10 / A1"
# 2. M1 State A: sale under an expired exemption certificate reported as exempt
l = L[("R-M1-SA-2026-10", "A2")]
l["exempt_sales"] = round(l["exempt_sales"] + 4800.00, 2)
l["taxable_sales"] = round(l["taxable_sales"] - 4800.00, 2)
l["state_tax"] = round(l["state_tax"] - 4800 * 0.06, 2)
l["local_tax"] = round(l["local_tax"] - 4800 * 0.02, 2)
PLANTED["expired_certificate"] = "R-M1-SA-2026-10 / A2 / T-EC900"
# 3. M1 State B: marketplace sales not deducted in District B1 (taxed as direct sales)
l = L[("R-M1-SB-2026-10", "B1")]
mk = l["marketplace_sales"]
l["marketplace_sales"] = 0.0
l["taxable_sales"] = round(l["taxable_sales"] + mk, 2)
l["state_tax"] = round(l["state_tax"] + mk * 0.05, 2)
l["local_tax"] = round(l["local_tax"] + mk * 0.005, 2)
PLANTED["marketplace_not_deducted"] = "R-M1-SB-2026-10 / B1"
# 4. M3 State B: new District B2 sales left off the return
lines = [x for x in lines if not (x["return_id"] == "R-M3-SB-2026-10" and x["jur_code"] == "B2")]
PLANTED["missing_jurisdiction"] = "R-M3-SB-2026-10 / B2"
# 5. M2 State B: October return never prepared although there were sales
returns = [r for r in returns if r["return_id"] != "R-M2-SB-2026-10"]
lines = [x for x in lines if x["return_id"] != "R-M2-SB-2026-10"]
PLANTED["missing_return"] = "M2 / SB / 2026-10"
# 6. M1 State B: one day of District B2 sales (October 30) never reached the return
day = [t for t in txns if t["merchant_id"] == "M1" and t["ship_state"] == "SB" and t["local_jur"] == "B2"
       and t["txn_date"] == "2026-10-30" and t["channel"] == "direct" and not t["exemption_cert_id"]]
l = L[("R-M1-SB-2026-10", "B2")]
amt = round(sum(t["amount"] for t in day), 2)
assert amt > 0
l["gross_sales"] = round(l["gross_sales"] - amt, 2)
l["taxable_sales"] = round(l["taxable_sales"] - amt, 2)
l["state_tax"] = round(l["state_tax"] - sum(t["amount"] * 0.05 for t in day), 2)
l["local_tax"] = round(l["local_tax"] - sum(t["amount"] * 0.0125 for t in day), 2)
PLANTED["sales_day_missing"] = f"R-M1-SB-2026-10 / B2 / {amt}"
# 7. M3 State A: the October promotion spike is real (review, not an error)
PLANTED["real_spike_review_only"] = "R-M3-SA-2026-10"

def write(name, rows, cols):
    with open(f"{OUT}/{name}.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in rows:
            w.writerow([r[c] for c in cols] if isinstance(r, dict) else r)

write("jurisdictions", jurisdictions, ["jur_code", "name", "state", "level"])
write("rates", rates, ["jur_code", "rate", "effective_from", "effective_to"])
write("merchants", merchants, ["merchant_id", "name"])
write("registrations", registrations, ["merchant_id", "state", "frequency", "registered_on"])
write("exemption_certificates", certs, ["cert_id", "merchant_id", "customer_id", "state", "valid_from", "valid_to"])
write("transactions", txns, ["txn_id", "merchant_id", "txn_date", "customer_id", "ship_state", "local_jur",
                              "channel", "amount", "exemption_cert_id", "tax_collected"])
write("returns", returns, ["return_id", "merchant_id", "state", "period", "due_date", "status"])
write("return_lines", lines, ["return_id", "jur_code", "gross_sales", "marketplace_sales", "exempt_sales",
                              "taxable_sales", "state_tax", "local_tax"])
print("transactions:", len(txns), "returns:", len(returns), "lines:", len(lines))
print("planted:", PLANTED)
