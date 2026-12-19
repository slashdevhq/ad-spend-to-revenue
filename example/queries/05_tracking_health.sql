-- How many paid leads still have their click ID, and how many may be sent back?
--
-- Only the click ID of the campaign's own platform counts: gclid, gbraid or wbraid for Google,
-- fbclid or a Meta lead ID for Meta. Always uses the last ad, because that is what is sent back.
-- Campaigns on other platforms always show 0, because no click ID is kept for them.
-- A falling share usually means a broken redirect or a new form without the hidden fields.
WITH paid AS (
    SELECT c.campaign_name AS campaign, l.ad_consent,
           CASE c.platform WHEN 'google' THEN COALESCE(l.gclid, l.gbraid, l.wbraid)
                           WHEN 'meta'   THEN COALESCE(l.fbclid, l.meta_lead_id) END AS click_id
    FROM leads l JOIN campaigns c ON c.campaign_id = l.last_campaign_id
)
SELECT campaign,
       COUNT(*)                                                 AS leads,
       COUNT(click_id)                                          AS with_click_id,
       ROUND(100.0 * COUNT(click_id) / COUNT(*), 1)             AS click_id_pct,
       SUM(ad_consent = 'granted')                              AS consent_given,
       ROUND(100.0 * SUM(ad_consent = 'granted') / COUNT(*), 1) AS consent_pct
FROM paid
GROUP BY campaign
ORDER BY click_id_pct DESC, campaign;
