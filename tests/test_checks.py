"""Every planted problem is caught by the right check, and nothing else fires."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run_checks

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        results, cls.queue = run_checks.run()
        cls.hits = {c["id"]: {run_checks.return_key(c["id"], r) for r in c["rows"]} for c in results}

    def test_each_planted_problem_is_caught(self):
        self.assertEqual(self.hits["tax_amount"], {"R-M2-SA-2026-10", "R-M1-SA-2026-10", "R-M1-SB-2026-10"})
        self.assertEqual(self.hits["sales_totals"], {"R-M1-SB-2026-10"})
        self.assertEqual(self.hits["exemption_certificates"], {"R-M1-SA-2026-10"})
        self.assertEqual(self.hits["deductions"], {"R-M1-SA-2026-10", "R-M1-SB-2026-10"})
        self.assertEqual(self.hits["missing_jurisdiction"], {"R-M3-SB-2026-10"})
        self.assertEqual(self.hits["missing_return"], {"R-M2-SB-2026-10"})

    def test_real_spike_goes_to_review_not_block(self):
        self.assertEqual(self.hits["swing"], {"R-M3-SA-2026-10"})
        tier = {q["return_id"]: q["tier"] for q in self.queue}
        self.assertEqual(tier["R-M3-SA-2026-10"], "2 full review")

    def test_clean_returns_raise_nothing(self):
        for check, keys in self.hits.items():
            self.assertFalse({k for k in keys if k.startswith("R-M4-")}, check)

    def test_checkout_rate_gap_goes_to_review(self):
        # M2 kept the old District A1 rate at checkout; M1 collected nothing on the expired-certificate sale
        self.assertEqual(self.hits["collected_vs_due"], {"R-M2-SA-2026-10", "R-M1-SA-2026-10"})

    def test_queue_tiers(self):
        tier = {q["return_id"]: q["tier"] for q in self.queue}
        self.assertEqual(sum(t == "1 blocked" for t in tier.values()), 5)
        self.assertEqual(tier["R-M4-SA-2026-10"], "3 sampled review")

if __name__ == "__main__":
    unittest.main()
