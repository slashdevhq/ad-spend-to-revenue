-- How long does it take from ad click to won deal?
--
-- Won deals from leads with a known click time. The last column matters for sending results
-- back: Google does not import a conversion uploaded more than 90 days after the click.
-- Recent campaigns look faster than they are, because their slow deals are still open.
WITH won AS (
    SELECT l.campaign, julianday(d.closed_at) - julianday(l.clicked_at) AS days
    FROM deals d JOIN credited_leads l USING (lead_id)
    WHERE d.status = 'won' AND l.clicked_at IS NOT NULL
),
ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY campaign ORDER BY days) AS place,
              COUNT(*) OVER (PARTITION BY campaign) AS total
    FROM won
)
SELECT campaign,
       total                                                            AS won,
       ROUND(AVG(CASE WHEN place IN ((total + 1) / 2, (total + 2) / 2) THEN days END), 1) AS median_days,
       ROUND(MAX(days), 1)                                              AS slowest_days,
       SUM(days > 90)                                                   AS won_after_90d
FROM ranked
GROUP BY campaign
ORDER BY median_days;
