-- Four tables. This is our own simple layout, not the format of any CRM.
-- Times need a time zone (2026-03-31T14:05:00-05:00), because ad platforms need one.

CREATE TABLE campaigns (
    campaign_id   TEXT PRIMARY KEY,
    platform      TEXT NOT NULL CHECK (platform IN ('google', 'meta', 'other')),
    campaign_name TEXT NOT NULL UNIQUE
);

CREATE TABLE ad_spend (
    day         TEXT NOT NULL CHECK (day IS date(day)),
    campaign_id TEXT NOT NULL REFERENCES campaigns,
    clicks      INTEGER NOT NULL CHECK (typeof(clicks) = 'integer' AND clicks >= 0),
    cost        REAL NOT NULL CHECK (typeof(cost) = 'real' AND cost >= 0),
    PRIMARY KEY (day, campaign_id)
);

CREATE TABLE leads (
    lead_id           TEXT PRIMARY KEY,
    submitted_at      TEXT NOT NULL CHECK (datetime(submitted_at) IS NOT NULL AND (submitted_at GLOB '*T*[+-]??:??' OR submitted_at GLOB '*T*Z')),
    first_campaign_id TEXT REFERENCES campaigns,  -- blank: did not come from a paid ad
    last_campaign_id  TEXT REFERENCES campaigns,
    clicked_at        TEXT CHECK (clicked_at IS NULL OR (datetime(clicked_at) IS NOT NULL AND (clicked_at GLOB '*T*[+-]??:??' OR clicked_at GLOB '*T*Z'))),
    gclid             TEXT,
    gbraid            TEXT,
    wbraid            TEXT,
    fbclid            TEXT,
    meta_lead_id      TEXT,                       -- only for Meta instant forms
    email             TEXT,
    phone             TEXT,
    ad_consent        TEXT NOT NULL CHECK (ad_consent IN ('granted', 'denied', 'unknown')),
    qualified_at      TEXT CHECK (qualified_at IS NULL OR (datetime(qualified_at) IS NOT NULL AND (qualified_at GLOB '*T*[+-]??:??' OR qualified_at GLOB '*T*Z'))),
    CHECK ((first_campaign_id IS NULL) = (last_campaign_id IS NULL))
);

CREATE TABLE deals (
    deal_id   TEXT PRIMARY KEY,
    lead_id   TEXT NOT NULL REFERENCES leads,
    status    TEXT NOT NULL CHECK (status IN ('open', 'won', 'lost')),
    opened_at TEXT NOT NULL CHECK (datetime(opened_at) IS NOT NULL AND (opened_at GLOB '*T*[+-]??:??' OR opened_at GLOB '*T*Z')),
    closed_at TEXT CHECK (closed_at IS NULL OR (datetime(closed_at) IS NOT NULL AND (closed_at GLOB '*T*[+-]??:??' OR closed_at GLOB '*T*Z'))),
    value     REAL NOT NULL CHECK (typeof(value) = 'real' AND value >= 0),
    currency  TEXT NOT NULL CHECK (currency GLOB '[A-Z][A-Z][A-Z]'),
    CHECK ((status = 'open') = (closed_at IS NULL))
);
