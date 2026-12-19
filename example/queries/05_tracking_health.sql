-- How many paid leads still have their click ID, and how many may be sent back?
--
-- with_click_id counts a gclid, gbraid, wbraid, fbclid or Meta lead ID.
-- A falling share usually means a broken redirect or a new form without the hidden fields.
SELECT campaign,
       COUNT(*)                                                                AS leads,
       SUM(COALESCE(gclid, gbraid, wbraid, fbclid, meta_lead_id) IS NOT NULL)  AS with_click_id,
       ROUND(100.0 * SUM(COALESCE(gclid, gbraid, wbraid, fbclid, meta_lead_id) IS NOT NULL) / COUNT(*), 1) AS click_id_pct,
       SUM(ad_consent = 'granted')                                             AS consent_given,
       ROUND(100.0 * SUM(ad_consent = 'granted') / COUNT(*), 1)                AS consent_pct
FROM credited_leads
WHERE campaign_id IS NOT NULL
GROUP BY campaign
ORDER BY click_id_pct DESC, campaign;
