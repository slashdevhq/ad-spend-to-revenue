-- Are recent months really worse, or are their deals just not finished?
--
-- Paid leads only, grouped by the month the lead came in. Revenue goes to that month, even
-- if the deal closed later. A high open_pct means the month is not ready to be judged.
WITH spend AS (
    SELECT substr(day, 1, 7) AS month, SUM(cost) AS spend FROM ad_spend GROUP BY 1
),
deals_per_lead AS (
    SELECT lead_id, COUNT(*) AS deals, SUM(status = 'open') AS open_deals, SUM(status = 'won') AS won,
           SUM(CASE WHEN status = 'won' THEN value ELSE 0 END) AS won_value
    FROM deals GROUP BY lead_id
),
results AS (
    SELECT substr(l.submitted_at, 1, 7) AS month, COUNT(*) AS leads, SUM(d.deals) AS deals,
           SUM(d.open_deals) AS open_deals, SUM(d.won) AS won, SUM(d.won_value) AS won_value
    FROM credited_leads l LEFT JOIN deals_per_lead d USING (lead_id)
    WHERE l.campaign_id IS NOT NULL
    GROUP BY 1
),
months AS (  -- a month can have leads but no spend, after a campaign has ended
    SELECT month FROM spend UNION SELECT month FROM results
)
SELECT m.month AS lead_month,
       ROUND(COALESCE(s.spend, 0), 2)                  AS spend,
       COALESCE(r.leads, 0)                            AS leads,
       COALESCE(r.deals, 0)                            AS deals,
       COALESCE(r.won, 0)                              AS won,
       ROUND(100.0 * r.open_deals / NULLIF(r.deals, 0), 1) AS open_pct,
       ROUND(COALESCE(r.won_value, 0) / NULLIF(s.spend, 0), 2) AS revenue_per_dollar
FROM months m
LEFT JOIN spend s ON s.month = m.month
LEFT JOIN results r ON r.month = m.month
ORDER BY m.month;
