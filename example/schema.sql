-- Four tables. This is our own simple layout, not the format of any CRM.
-- Times need a time zone (2026-03-31T14:05:00-05:00), because ad platforms need one.
-- run.py checks every column that ends in _at.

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
    submitted_at      TEXT NOT NULL,
    first_campaign_id TEXT REFERENCES campaigns,  -- the first ad clicked. Blank: no ad, or not known
    last_campaign_id  TEXT REFERENCES campaigns,  -- the latest ad clicked. The two do not depend on each other
    clicked_at        TEXT,
    gclid             TEXT,
    gbraid            TEXT,
    wbraid            TEXT,
    fbclid            TEXT,
    meta_lead_id      TEXT,                       -- only for Meta instant forms
    email             TEXT,
    phone             TEXT,
    ad_consent        TEXT NOT NULL CHECK (ad_consent IN ('granted', 'denied', 'unknown')),
    qualified_at      TEXT
);

CREATE TABLE deals (
    deal_id   TEXT PRIMARY KEY,
    lead_id   TEXT NOT NULL REFERENCES leads,
    status    TEXT NOT NULL CHECK (status IN ('open', 'won', 'lost')),
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    value     REAL NOT NULL CHECK (typeof(value) = 'real' AND value >= 0),
    currency  TEXT NOT NULL CHECK (currency GLOB '[A-Z][A-Z][A-Z]'),
    CHECK ((status = 'open') = (closed_at IS NULL))
);
