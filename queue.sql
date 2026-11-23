-- Review queue for the returns ready to file. Filled in by run_checks.py / the demo from the check results:
-- a temp table check_hits(return_key, check_id, severity) is loaded first.
SELECT r.return_id, r.merchant_id, r.state, r.period, r.due_date,
  ROUND((SELECT SUM(state_tax + local_tax) FROM return_lines l WHERE l.return_id = r.return_id), 2) AS tax_due,
  CASE
    WHEN EXISTS (SELECT 1 FROM check_hits h WHERE h.return_key = r.return_id AND h.severity = 'block') THEN '1 blocked'
    WHEN EXISTS (SELECT 1 FROM check_hits h WHERE h.return_key = r.return_id AND h.severity = 'review') THEN '2 full review'
    ELSE '3 sampled review'
  END AS tier,
  COALESCE((SELECT group_concat(check_id, ', ') FROM check_hits h WHERE h.return_key = r.return_id), '') AS checks_hit
FROM returns r WHERE r.status = 'ready_to_file'
UNION ALL
SELECT h.return_key || ' (not prepared)', '', '', '', '', NULL, '1 blocked', h.check_id
FROM check_hits h WHERE h.return_key NOT IN (SELECT return_id FROM returns)
ORDER BY tier, return_id;
