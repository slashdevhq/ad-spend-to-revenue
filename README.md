<a href="https://slashdev.io/ad-revenue-attribution"><img src="assets/banner.jpg" alt="Connect ad spend to closed revenue: follow a lead from the ad click to the won deal, then prepare the result for Google and Meta. By Slashdev" width="100%"></a>

# How to connect ad spend to closed revenue in your CRM

**Save the ad's click ID and campaign when someone fills in your form, keep both on the lead and the deal in your CRM, then add up won deals and ad spend per campaign.** Once that works, you can send qualified leads and won deals back to Google Ads and Meta, so they learn which clicks became customers.

This repo has working code for each step: a small script for your website, a report you can run in one command, and a dry run that builds the files for Google and Meta without sending anything.

**Last checked: December 19, 2026.** Google changed its upload route this year, so older tutorials may no longer work. [See what changed](#google-changed-the-upload-route-in-2026).

**On this page:** [How it works](#how-it-works) · [Run the example](#run-the-example) · [Capture the click](#step-1-capture-the-click) · [CRM fields](#step-2-store-it-in-your-crm) · [Report](#step-3-report-on-won-deals) · [Send results back](#step-4-send-results-back) · [Clinics](#if-you-run-a-clinic) · [Troubleshooting](#troubleshooting) · [Questions](#common-questions)

---

## How it works

<img src="assets/click-to-revenue.jpg" alt="From ad click to closed deal: the link carries a click ID, hidden form fields pass it along, the CRM keeps the campaign on the lead and its deals, and won deals are matched with ad spend" width="100%">

A **click ID** is a code the ad platform adds to the link when someone clicks your ad. Google uses `gclid`, `gbraid` or `wbraid`. Meta uses `fbclid`, but Facebook also adds one to ordinary, unpaid links, so on its own it doesn't prove that someone clicked an ad. **UTM tags** are labels you add yourself, such as the campaign name.

You need both. UTM tags tell *you* which campaign worked. The click ID tells *Google or Meta* which click it was.

---

## Run the example

You need Python 3.10 or newer. There's nothing to install, and nothing leaves your computer.

```bash
git clone https://github.com/slashdevhq/ad-spend-to-revenue.git
cd ad-spend-to-revenue
python3 example/run.py
```

It uses about 1,600 made-up leads for an invented company that sells warehouse software:

<img src="assets/cheapest-lead.jpg" alt="Made-up demo data for five campaigns. Free Stock Template has the cheapest lead at 47 dollars but the lowest won revenue, 1.81 dollars per dollar of ads. Competitor Comparison Search has the most expensive lead at 387 dollars and the highest won revenue, 8.08 dollars per dollar" width="100%">

| Campaign (made up) | Cost per lead | Cost per qualified lead | Cost per won deal | Won revenue per $1 of ads |
|---|---:|---:|---:|---:|
| Free Stock Template | **$47.23** | $477.39 | $3,447.80 | $1.81 |
| Barcode Scanner Search | $141.61 | $558.43 | **$2,114.07** | $2.55 |
| Operations Webinar | $142.90 | **$386.04** | $3,694.96 | $3.14 |
| Inventory Software Search | $279.05 | $659.56 | $4,664.05 | $3.14 |
| Competitor Comparison Search | $387.03 | $577.47 | $2,273.79 | **$8.08** |

Bold marks the best result in each column. Judged by cost per lead, you'd put more money into the weakest campaign. **These numbers are invented to show the method. They aren't benchmarks.** Each campaign also has only 7 to 16 won deals, and with so few, one big deal can change the order.

---

## Step 1: Capture the click

[`capture/attribution.js`](capture/attribution.js) remembers the click across pages and fills in hidden form fields. It has no dependencies, sets no cookies and makes no network calls.

**1. Add the script to every page, and hidden fields to your form:**

```html
<script src="/attribution.js"></script>

<input type="hidden" name="gclid"             data-ad-field="click.gclid">
<input type="hidden" name="gbraid"            data-ad-field="click.gbraid">
<input type="hidden" name="wbraid"            data-ad-field="click.wbraid">
<input type="hidden" name="fbclid"            data-ad-field="click.fbclid">
<input type="hidden" name="clicked_at"        data-ad-field="click.at">
<input type="hidden" name="first_campaign_id" data-ad-field="first_click.utm_campaign">
<input type="hidden" name="last_campaign_id"  data-ad-field="click.utm_campaign">
```

**2. Start it from your consent tool, on every page where the visitor has agreed:**

```js
AdAttribution.start();   // the visitor agreed
AdAttribution.forget();  // the visitor changed their mind: deletes everything
```

The field names match the columns of `leads.csv` in [step 3](#use-your-own-data), so nothing has to be renamed.

Until `start()` runs, it doesn't read the click ID or save anything. If someone agrees on a later page, the click ID is already gone from the address bar and can't be recovered. That's the cost of asking first.

**Exactly what it saves.** Up to four visits, in the visitor's own browser, under the `localStorage` name `ad_attribution`:

| It keeps | What that means |
|---|---|
| `click` | The latest Google or Meta ad click. Use this one for credit and for sending results back |
| `first_click` | The first Google or Meta ad click |
| `last` | The latest visit with a click ID or UTM tag. It may be your own newsletter, so don't use it for ad credit |
| `first` | The first visit with a click ID or UTM tag |

Each one holds the time, the click IDs and the five standard UTM tags. It doesn't save the page address. A UTM tag with an email address in it is dropped, but any other text is saved as it is, so never put personal data in a UTM tag.

Each visit is kept for 90 days, because [Google only keeps a GCLID for 90 days](https://support.google.com/google-ads/answer/13321563?hl=en). Two visits are never mixed together. Reloading the page or reopening a saved ad link keeps the original click time. There are two exceptions, where the old link looks like a new click: it's over 90 days old, or it's a middle click. If someone clicked three ads, only the first and the latest are remembered, so reopening the second one's link counts as new.

**What counts as an ad click:**

- **Google:** any visit with a `gclid`, `gbraid` or `wbraid`.
- **Meta:** an `fbclid` **and** `utm_medium=paid_social`. Without that marker the `fbclid` isn't saved, so an ordinary Facebook post can't take credit from an ad. Every Meta ad needs the marker, as shown [below](#make-the-campaign-name-match-your-ad-spend). If your ads already use another word, pass it in: `AdAttribution.start({ paidMediums: ["paid_social", "your_word"] })`.

This isn't perfect. If someone copies your ad's full link and shares it, visits from that copy look like ad clicks too.

For ads on other platforms, also send `last.utm_campaign` in a hidden field, and decide in your CRM which values are paid ads.

**Safari can forget sooner.** It deletes this kind of storage after [seven days of Safari use without a visit to your site](https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/). Some slower buyers will lose their click ID, so plan for gaps.

To try it, run `python3 -m http.server 8321 --bind 127.0.0.1 -d capture` and open `http://127.0.0.1:8321/demo.html?gclid=DEMO-1&utm_campaign=demo`.

---

## Step 2: Store it in your CRM

Keep the click ID and campaign on the **lead**, and make sure they follow it to the **deal**. This is where many setups break: the lead has the click ID, but the deal that gets won doesn't.

| CRM | Google click ID | Meta click ID | Getting it to the deal |
|---|---|---|---|
| **HubSpot** | Built-in contact property [Google ad click ID](https://knowledge.hubspot.com/properties/hubspots-default-contact-properties), set by HubSpot | Built-in contact property [Facebook click ID](https://knowledge.hubspot.com/properties/hubspots-default-contact-properties), set by HubSpot | Both sit on the contact. HubSpot can [sync lifecycle stages to Google Ads](https://knowledge.hubspot.com/ads/create-and-sync-ad-conversion-events-with-your-google-ads-account) |
| **Salesforce** | [Create a field named `GCLID`](https://support.google.com/google-ads/answer/13548778?hl=en), 255 characters and read-only, on both Lead and Opportunity | Your own custom field, on both objects | [Map Lead.GCLID to Opportunity.GCLID](https://support.google.com/google-ads/answer/13548778?hl=en). Do the same for your other fields |
| **Pipedrive** | Your own [custom field](https://support.pipedrive.com/en/article/custom-fields) on leads and deals | The same | Leads and deals are one entity when you create a custom field |

We found no official Pipedrive page about a built-in click ID field. We didn't check other CRMs. Most let you add custom text fields, and that's all you need.

**Don't treat a saved Facebook click ID as proof of an ad.** Check the campaign too. Meta's own page only describes `fbclid` for ad clicks, and we found no official page about unpaid links, so we take the careful route.

**Also store** the click time, the ad consent answer, the date the lead was qualified and the deal's value. Click IDs are case sensitive, so never change them to lower case.

---

### Make the campaign name match your ad spend

**The `utm_campaign` in your ad link must be exactly the `campaign_id` in your spend file.** Names get renamed and mistyped, so use the platform's own campaign ID. Both platforms can fill it in:

| Platform | Add this to your ad's URL settings |
|---|---|
| **Google Ads** | `utm_source=google&utm_medium=cpc&utm_campaign={campaignid}` in the [final URL suffix](https://support.google.com/google-ads/answer/9054021?hl=en) ([what `{campaignid}` does](https://support.google.com/google-ads/answer/6305348?hl=en)) |
| **Meta** | `utm_source=facebook&utm_medium=paid_social&utm_campaign={{campaign.id}}` in the [URL parameters](https://developers.facebook.com/documentation/ads-commerce/instagram/ads-api/guides/url-tags-for-tracking) |

The ID then arrives in `last_campaign_id` and `first_campaign_id`. Put the same IDs in `campaigns.csv`, next to a name you can read. If a lead has an ID that isn't in that file, it counts under "(no campaign)", and the report tells you how many there are and shows examples.

If an ad click had no `utm_campaign`, the campaign stays blank and the lead counts under "(no campaign)". We don't guess.

---

## Step 3: Report on won deals

`python3 example/run.py` answers five questions:

| Question | Query |
|---|---|
| What does a lead, a qualified lead and a won deal cost? | [`01_cost_per_won_deal.sql`](example/queries/01_cost_per_won_deal.sql) |
| How much revenue did each campaign bring in, and what's still open? | [`02_revenue_and_return.sql`](example/queries/02_revenue_and_return.sql) |
| How long does it take from click to won deal? | [`03_sales_cycle.sql`](example/queries/03_sales_cycle.sql) |
| Are recent months worse, or just not finished? | [`04_by_lead_month.sql`](example/queries/04_by_lead_month.sql) |
| How many leads still have their click ID? | [`05_tracking_health.sql`](example/queries/05_tracking_health.sql) |

### How we count

| Number | What we count |
|---|---|
| **Won revenue** | The value of won deals in the CRM. It isn't cash received, and it isn't profit |
| **Open deals** | Never counted as revenue or as won. They're shown in their own columns |
| **Lost deals** | Count as zero revenue. The ad spend stays in |
| **Lead** | One form submission. If the same person sends two forms, that's two leads |
| **Which ad gets credit** | The last Google or Meta ad click we could recognize. Add `--credit first` to credit the first one. A newsletter or an ordinary Facebook post doesn't take the credit |
| **(no campaign)** | Leads we can't tie to a campaign: no ad was involved, or the campaign is unknown. They have no spend, so no cost |

**Open deals make recent months look bad.** In the demo, November shows $0.33 of revenue per $1 of ads, but 95.8% of its deals are still open. Look at the open share before you cut a campaign.

**The credit rule changes the answer.** Switching the demo from last to first click moves the Competitor campaign from $8.08 to $6.87. Total revenue stays the same. Pick one rule and stick to it.

**Don't join everything at once.** Each campaign has hundreds of days of spend and many leads. In the demo, joining spend, leads and deals in one step turns $205,300 of won revenue for one campaign into $68.6 million. Each query here adds up every table on its own first, and the tests check the totals.

### Use your own data

Save four CSV files with these columns, then run `python3 example/run.py --csv path/to/folder`:

| File | Columns |
|---|---|
| `campaigns.csv` | `campaign_id`, `platform` (`google`, `meta` or `other`), `campaign_name` |
| `ad_spend.csv` | `day`, `campaign_id`, `clicks`, `cost` |
| `leads.csv` | `lead_id`, `submitted_at`, `first_campaign_id`, `last_campaign_id`, `clicked_at`, `gclid`, `gbraid`, `wbraid`, `fbclid`, `meta_lead_id`, `email`, `phone`, `ad_consent`, `qualified_at` |
| `deals.csv` | `deal_id`, `lead_id`, `status` (`open`, `won` or `lost`), `opened_at`, `closed_at`, `value`, `currency` |

- Times need a time zone, like `2026-03-31T14:05:00-05:00`. Days look like `2026-03-31`.
- `first_campaign_id` and `last_campaign_id` hold a `campaign_id`, or nothing. Either one can be blank.
- Amounts are plain numbers, in one currency. Ad spend must be in that currency too.
- `ad_consent` is `granted`, `denied` or `unknown`. Use `granted` only if the person agreed to both ad measurement and ad personalization.
- The report doesn't need emails or phone numbers. Leave those cells blank unless you plan to send results back.

Compare one month with your CRM's own report before you trust the result.

---

## Step 4: Send results back

```bash
python3 send_back/build.py
```

**This is a dry run.** It writes the request files to a new folder, such as `send_back/out/run-001`, and prints how many events it left out and why. It never deletes or overwrites a file, and `--out` only accepts a new or empty folder. Delete old runs yourself, because hashed contact details are still personal data. It has no network code and uses placeholder account IDs. To go live, a developer adds the sign-in and the sending.

From the demo, as of December 1, 2026:

```text
Google: 45 ready
  left out  176  more than 90 days since the click
  left out   38  no ad consent on record

Meta: 1 ready
  left out  119  event is more than 7 days old
  left out   28  no ad consent on record
```

Those two limits are the lesson. If you export once a quarter, most of your results arrive too late. **Run it every day.**

### Google changed the upload route in 2026

**New setups must use Google's Data Manager API, not the Google Ads API.** Here's what we found:

- Since June 15, 2026, the Google Ads API [takes no new users for offline conversion imports](https://developers.google.com/ads/blog/posts/2026/05/changes-to-offline-click-conversion). That includes enhanced conversions for leads, which match on hashed contact details.
- Access is blocked for developer tokens that [sent no such uploads between December 17, 2025 and June 15, 2026](https://developers.google.com/google-ads/api/docs/deprecations). They get the error `CUSTOMER_NOT_ALLOWLISTED_FOR_THIS_FEATURE`.
- Existing users can keep going while they move over. Google has a [field-by-field upgrade guide](https://developers.google.com/data-manager/api/devguides/events/google-ads/offline/upgrade/field-mappings).
- **You may not need code.** Google calls [Data Manager inside Google Ads](https://support.google.com/google-ads/answer/2998031?hl=en) the fastest and easiest way to set this up. It [can import from](https://support.google.com/google-ads/answer/7012522?hl=en) HubSpot, Salesforce, Google Sheets and several databases.

### The rules this code follows

| Rule | Google (Data Manager API) | Meta (Conversions API) |
|---|---|---|
| **Click ID** | `gclid`, `gbraid` or `wbraid` in [`adIdentifiers`](https://developers.google.com/data-manager/api/devguides/events/google-ads/offline/send-events) | [`fbc`](https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/fbp-and-fbc): `fb.1.`, the click time in milliseconds, a dot, then the `fbclid`. Not hashed |
| **Time** | [RFC 3339 with a time zone](https://developers.google.com/data-manager/api/devguides/concepts/formatting), like `2026-10-16T22:49:00-05:00` | [Unix time in seconds](https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/server-event) |
| **Email** | [Lower case, no spaces](https://developers.google.com/data-manager/api/devguides/concepts/formatting). For Gmail, drop dots and anything after a plus | [Lower case, no spaces around it](https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters) |
| **Phone** | [With the plus](https://developers.google.com/data-manager/api/devguides/concepts/formatting): `+16505551212` | [Digits only](https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters): `16505551212` |
| **Hashing** | SHA-256, then hex or Base64 | SHA-256 |
| **Deadline** | [90 days after the click, or 63 days](https://support.google.com/google-ads/answer/15081888?hl=en) for enhanced conversions for leads | [7 days after the event](https://developers.facebook.com/docs/marketing-api/conversions-api/using-the-api). One older event makes Meta reject the whole request |
| **Too early** | Wait [6 hours after the click](https://support.google.com/google-ads/answer/13321563?hl=en) | We found no such rule |
| **Duplicates** | The same [`transactionId`](https://developers.google.com/data-manager/api/devguides/events/google-ads/conversion-adjustments) updates the first conversion instead of adding one | [`event_id` and `event_name`](https://developers.facebook.com/docs/marketing-api/conversions-api/deduplicate-pixel-and-server-events) match a browser event with a server event, within 48 hours |
| **Events per request** | [2,000](https://developers.google.com/data-manager/api/reference/rest/v1/events/ingest) | [1,000](https://developers.facebook.com/docs/marketing-api/conversions-api/using-the-api) |

**The same person gets a different hash on each platform.** A phone number is hashed with the plus for Google and without it for Meta. Hash once and use it for both, and one of them will never match.

**Keep your own list of what you sent.** Meta's duplicate check is written for a browser event and a server event that match, so don't count on it to catch the same server event sent twice. Pass your list with `--sent sent.csv` (columns `platform,event_id`) and those events are skipped.

### Choices we made

- **Consent comes first.** An event is only built when `ad_consent` is `granted`. "Unknown" counts as no.
- **The last ad's platform gets the result.** The lead's campaign decides. Without a known campaign, a Google click ID or a Meta lead ID is enough, but an `fbclid` isn't. Those leads are left out with a reason.
- **Two events:** qualified lead and won deal. If your deals take longer than 90 days, Google suggests [uploading an earlier step](https://support.google.com/google-ads/answer/13321563?hl=en) that happens in time. A qualified lead is a good one.
- **After 63 days we drop the email and phone** and send Google only the click ID. Google gives the two limits separately. Combining them this way is our reading.
- **Unclear phone numbers are skipped,** not guessed. Without a plus, a number is only used if it could be a real US or Canadian one. A foreign number can still look like one by chance, so save every number with its plus and country code. If your leads aren't in the US or Canada, add `--country-code` with your own code, and numbers without a plus are left out.
- **Meta instant forms** use [Meta's CRM layout](https://developers.facebook.com/docs/marketing-api/conversions-api/conversion-leads-integration/payload-specification) with the Meta lead ID. Website leads are sent as a `Purchase` when won, with the source set to `other`.

**Before you go live:** use Google's [`validateOnly`](https://developers.google.com/data-manager/api/devguides/concepts/best-practices) setting, which is already on in the file, and Meta's [`test_event_code`](https://developers.facebook.com/docs/marketing-api/conversions-api/using-the-api). Meta still counts test events, so use made-up people. Keep the keys on your server, never in the browser.

---

## If you run a clinic

**Don't send patient data to ad platforms.** Use the report on your own side and skip step 4.

- **Google doesn't allow it.** Its [customer data policy](https://support.google.com/google-ads/answer/7475709?hl=en) bars conversions tied to health or medical information, such as purchases of medical services. That policy covers enhanced conversions, which is the hashed route, so hashing doesn't get around it.
- **Meta doesn't allow it.** Its [Business Tools Terms](https://www.facebook.com/legal/terms/businesstools) prohibit sharing data that includes or is based on health information.
- **HIPAA has its own rule.** With narrow exceptions, a covered provider needs the patient's [authorization before using or disclosing their data for marketing](https://www.ecfr.gov/current/title-45/section-164.508).
- **Regulators act on it.** In 2023 the FTC [took action against GoodRx](https://www.ftc.gov/news-events/news/press-releases/2023/02/ftc-enforcement-action-bar-goodrx-sharing-consumers-sensitive-health-info-advertising) over sharing health information with Facebook, Google and others.

**The simple option: totals per campaign, on your side.**

1. Save only the campaign name with each inquiry, inside systems approved for patient data.
2. Match inquiries to kept visits there. Use IDs, and leave out names and reasons for the visit.
3. Run the report there. The result is one row per campaign: spend, inquiries, kept visits, revenue.
4. Change your budgets by hand from that table. Nothing about a patient leaves your systems.

Keep totals private when a group is very small, because one patient can be recognizable. Ask your privacy lawyer before adding any tracking script, including the one in this repo, to pages about care or booking. Our page on [eClinicalWorks marketing attribution](https://slashdev.io/eclinicalworks-marketing-attribution) covers the kept-visit side.

This is general information, not legal advice.

---

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| **Click ID is gone on the landing page** | A redirect dropped it | Pass the full query string through every redirect. Google says the GCLID [must reach the final page](https://support.google.com/google-ads/answer/3095550?hl=en). Test with `?gclid=test` |
| **No `gclid` on any ad link** | Auto-tagging is off | [Turn it on](https://support.google.com/google-ads/answer/3095550?hl=en) in Google Ads account settings |
| **The report says "CHECK THIS"** | The `utm_campaign` in some ad links isn't in `campaigns.csv` | Use the [platform's campaign ID](#make-the-campaign-name-match-your-ad-spend) in both |
| **Meta clicks are missing** | The ad link has no `utm_medium=paid_social` | Add it to every Meta ad, or tell the script [which word you use](#step-1-capture-the-click) |
| **Hidden fields are empty in an embedded form** | The form is an iframe from another domain, so your page can't fill it | After `start()`, put the click in the iframe address: `frame.src = AdAttribution.addTo(frame.src, ["forms.example.com"])`. The form tool must be able to read it from there |
| **Fields are empty on a pop-up form** | The form was added after the script ran | Call `AdAttribution.fill()` when it opens. It also fills on submit |
| **Click ID is lost between `www` and `app`** | Browser storage isn't shared between subdomains | Use `addTo()` on the links between them |
| **Lead has the click ID, deal doesn't** | The field isn't mapped when a lead is converted | Map it in the CRM, as in [step 2](#step-2-store-it-in-your-crm) |
| **Conversions are counted twice** | A new ID was made on each upload, or the website tag counts the same sale | Build the ID from the deal ID, so it never changes. Keep a list of what you sent |
| **Google: click is too old** | More than 90 days since the click | Upload daily, and send an earlier step such as qualified lead. Check the [conversion window](https://support.google.com/google-ads/answer/3123169?hl=en) on the conversion action too |
| **Google: click is too recent** | Less than [6 hours since the click](https://support.google.com/google-ads/answer/13321563?hl=en) | Send it in the next run |
| **Google: conversion before the click** | Wrong or missing time zone | Store times with their offset |
| **Google or Meta rejects everything** | One bad event. Both can [fail the](https://developers.google.com/data-manager/api/devguides/concepts/best-practices) [whole request](https://developers.facebook.com/docs/marketing-api/conversions-api/using-the-api) | Check events before sending, as `build.py` does |
| **Accepted, but not in reports** | Google takes [about 3 hours](https://support.google.com/google-ads/answer/15081888?hl=en), sometimes [up to 72](https://support.google.com/google-ads/answer/13321563?hl=en) | Wait, then look at "All conv. (by conv. time)" |

---

## Common questions

**How do I track which ads lead to closed deals?**
Save the click ID and campaign with each lead, carry them to the deal, and compare won deals with spend per campaign. That's steps 1 to 3 here.

**Can I do this without a click ID?**
Yes, for your own report. UTM tags are enough to see revenue per campaign. Sending results back works better with a click ID, though both platforms can also match on hashed contact details.

**Does the Google Ads API still accept offline conversions?**
Only for developers who were already using it. New setups must use the Data Manager API.

**What if our sales cycle is longer than 90 days?**
Your own report still works, because it has no time limit. For Google, send an earlier step that happens within 90 days.

**Should I use first click or last click?**
Last click is simpler and fits what you send back. First click shows what starts the conversation. Run both, then pick one for budget decisions.

**Is hashed data anonymous?**
No. The point of the hash is to let the platform match it to a person. Treat it as personal data and ask for consent.

**Will sending won deals make my ads better?**
It gives the platform better information, but we can't tell you by how much. Compare results before and after in your own account.

**Why do Google, Meta and my CRM show different numbers?**
They count different things. Each platform credits its own ads, uses its own time window, and can't see deals you didn't send. Use your CRM for revenue.

---

## How we tested this

- **63 automated tests pass:** 20 for the website script, 15 for the report and 28 for the send-back files. One follows a lead from the form fields on this page all the way into the report and the files for Google and Meta. We ran the Python tests on 3.10, 3.12 and 3.14.
- **The report totals are checked twice,** once in SQL and once in plain Python. We also broke a query on purpose, and the tests caught it.
- **Cleaning and hashing match the official examples** that Google and Meta publish for email and phone.
- **We tried the website script in Chrome,** including giving consent and withdrawing it in one tab while another was open. We didn't test Safari, Firefox or any form tool.
- **Nothing was sent to Google or Meta.** We checked the files against the documentation, not against a live account. Validate them in yours first.
- **We didn't check how Meta credits a deal** that closes long after the click. Meta accepting an event doesn't mean an ad gets credit for it.

All leads, deals and amounts are made up. **Found a mistake?** [Open an issue](CONTRIBUTING.md) with a link to the official page.

Run the tests yourself:

```bash
node --test capture/attribution.test.js
python3 -m unittest discover -s example
python3 -m unittest discover -s send_back
```

---

## Who makes this

**[Slashdev](https://slashdev.io) is an AI-first software development company.** We build marketing systems as software: ad-to-revenue reporting, lead qualification, and the connections between your ads, your website and your CRM.

| If you need | Start here |
|---|---|
| To see which ads bring in revenue | [Ad revenue attribution](https://slashdev.io/ad-revenue-attribution) |
| Your CRM connected to the rest of the business | [CRM integration](https://slashdev.io/crm-integration) |
| Lead qualification and marketing automation | [AI marketing engineering](https://slashdev.io/ai-marketing-engineering) |
| A CRM built around how you sell | [Custom CRM development](https://slashdev.io/custom-crm-development) |

Want help with your own setup? **[Book a call](https://slashdev.io/book)**.

---

## License

The guide is under [CC BY 4.0](LICENSE): use it anywhere, with credit and a link to Slashdev. The code and demo data in `capture/`, `example/` and `send_back/` are under the [MIT License](LICENSE-CODE).

Google Ads, Meta, HubSpot, Salesforce and Pipedrive are trademarks of their owners. Slashdev is not endorsed by them.
