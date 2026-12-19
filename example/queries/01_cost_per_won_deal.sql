-- What does a lead, a qualified lead and a won deal cost, per campaign?
--
-- Each table is added up on its own BEFORE the join. A campaign has hundreds of
-- spend rows and many leads, so joining first would count the same dollar many times.
-- "won" counts deals, so a customer who bought twice counts twice.
-- Open deals are not in "won". See query 02 for how many are still open.
WITH spend AS (
    SELECT campaign_id, SUM(cost) AS spend FROM ad_spend GROUP BY campaign_id
),
won_per_lead AS (
    SELECT lead_id, COUNT(*) AS won FROM deals WHERE status = 'won' GROUP BY lead_id
),
results AS (
    SELECT l.campaign_id, COUNT(*) AS leads, COUNT(l.qualified_at) AS qualified, COALESCE(SUM(w.won), 0) AS won
    FROM credited_leads l LEFT JOIN won_per_lead w USING (lead_id)
    GROUP BY l.campaign_id
),
names AS (
    SELECT campaign_id, campaign_name AS campaign FROM campaigns
    UNION ALL SELECT NULL, '(no campaign)'
)
SELECT n.campaign,
       ROUND(s.spend, 2)                             AS spend,
       COALESCE(r.leads, 0)                          AS leads,
       ROUND(s.spend / NULLIF(r.leads, 0), 2)        AS cost_per_lead,
       COALESCE(r.qualified, 0)                      AS qualified,
       ROUND(s.spend / NULLIF(r.qualified, 0), 2)    AS cost_per_qualified,
       COALESCE(r.won, 0)                            AS won,
       ROUND(s.spend / NULLIF(r.won, 0), 2)          AS cost_per_won
FROM names n
LEFT JOIN spend s ON s.campaign_id = n.campaign_id
LEFT JOIN results r ON r.campaign_id IS n.campaign_id
ORDER BY s.spend IS NULL, cost_per_lead;
