-- How much revenue did each campaign bring in, and what is still open?
--
-- won_revenue is the value of won deals in the CRM. It is not cash received and not profit.
-- revenue_per_dollar is won_revenue divided by spend. 3.00 means $3 of deals for each $1 of ads.
-- Open deals are shown on their own and never added to revenue. Lost deals count as zero.
WITH spend AS (
    SELECT campaign_id, SUM(cost) AS spend FROM ad_spend GROUP BY campaign_id
),
deals_per_lead AS (
    SELECT lead_id,
           SUM(CASE WHEN status = 'won' THEN value ELSE 0 END)  AS won_value,
           SUM(status = 'open')                                 AS open_deals,
           SUM(CASE WHEN status = 'open' THEN value ELSE 0 END) AS open_value,
           SUM(status = 'lost')                                 AS lost_deals
    FROM deals GROUP BY lead_id
),
results AS (
    SELECT l.campaign_id, SUM(d.won_value) AS won_value, SUM(d.open_deals) AS open_deals,
           SUM(d.open_value) AS open_value, SUM(d.lost_deals) AS lost_deals
    FROM credited_leads l LEFT JOIN deals_per_lead d USING (lead_id)
    GROUP BY l.campaign_id
),
names AS (
    SELECT campaign_id, campaign_name AS campaign FROM campaigns
    UNION ALL SELECT NULL, '(no campaign)'
)
SELECT n.campaign,
       ROUND(s.spend, 2)                                AS spend,
       ROUND(COALESCE(r.won_value, 0), 2)               AS won_revenue,
       ROUND(COALESCE(r.won_value, 0) / s.spend, 2)     AS revenue_per_dollar,
       COALESCE(r.lost_deals, 0)                        AS lost_deals,
       COALESCE(r.open_deals, 0)                        AS open_deals,
       ROUND(COALESCE(r.open_value, 0), 2)              AS open_value
FROM names n
LEFT JOIN spend s ON s.campaign_id = n.campaign_id
LEFT JOIN results r ON r.campaign_id IS n.campaign_id
ORDER BY s.spend IS NULL, revenue_per_dollar DESC;
