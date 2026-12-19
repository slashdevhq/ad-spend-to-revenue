"""Build the conversion files for Google Ads and Meta. DRY RUN ONLY: this never sends anything.

    python3 send_back/build.py                 use the made-up demo data
    python3 send_back/build.py --csv my_folder --no-sensitive-data
    python3 send_back/build.py --sent sent.csv     skip events you already sent

It writes JSON files to a new folder, such as send_back/out/run-001, and lists every event it
left out, with the reason. It never deletes or overwrites a file.
There is no network code in this folder, and the account IDs are placeholders.

Google: the Data Manager API request body (events:ingest), with validateOnly set to true.
        https://developers.google.com/data-manager/api/devguides/events/google-ads/offline/send-events
Meta:   the Conversions API request body.
        https://developers.facebook.com/docs/marketing-api/conversions-api/using-the-api
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "example"))
import make_data  # noqa: E402
import run  # noqa: E402
from normalize import google_email, google_phone, hashed, meta_email, meta_phone  # noqa: E402

GOOGLE_MAX_EVENTS, META_MAX_EVENTS = 2000, 1000  # per request
CLICK_ID_DAYS = 90     # Google: no import later than this after the click
CONTACT_DAYS = 63      # Google: the same, when matching on email or phone
CLICK_TOO_NEW = timedelta(hours=6)  # Google: the click is not processed yet
META_DAYS = 7          # Meta: one older event makes it reject the whole request


def find_events(db):
    """Two events per lead at most: it was qualified, and each deal that was won."""
    leads = {row["lead_id"]: dict(row) for row in db.execute(
        "SELECT l.*, c.platform FROM leads l LEFT JOIN campaigns c ON c.campaign_id = l.last_campaign_id")}
    events = [{"kind": "qualified_lead", "id": f"{lead['lead_id']}-qualified", "at": lead["qualified_at"],
               "value": None, "currency": None, "lead": lead}
              for lead in leads.values() if lead["qualified_at"]]
    for deal in db.execute("SELECT * FROM deals WHERE status = 'won'"):
        events.append({"kind": "won_deal", "id": f"{deal['deal_id']}-won", "at": deal["closed_at"],
                       "value": deal["value"], "currency": deal["currency"], "lead": leads[deal["lead_id"]]})
    for event in events:
        event["time"] = run.parse_time(event["at"])
        clicked = event["lead"]["clicked_at"]
        event["clicked"] = run.parse_time(clicked) if clicked else None
    return sorted(events, key=lambda e: (e["time"], e["id"]))


def platform_of(lead):
    """Send a result only to the platform whose ad was clicked last. None means we can't tell.

    A known campaign decides, so this always agrees with the report. Without one, a gclid, gbraid,
    wbraid or Meta lead ID is enough. An fbclid is not: Facebook adds it to unpaid links too.
    """
    if lead["platform"]:
        return lead["platform"]
    if lead["gclid"] or lead["gbraid"] or lead["wbraid"]:
        return "google"
    return "meta" if lead["meta_lead_id"] else None


def google_event(event, now, country_code="1"):
    """Return (payload, None) or (None, reason it was left out)."""
    lead, clicked = event["lead"], event["clicked"]
    if not clicked:
        return None, "no click time"
    if event["time"] <= clicked:
        return None, "conversion is not after the click"
    if now - clicked < CLICK_TOO_NEW:
        return None, "click is under 6 hours old, try later"
    click_ids = {name: lead[name] for name in ("gclid", "gbraid", "wbraid") if lead[name]}
    contact = [("emailAddress", hashed(google_email(lead["email"]))),
               ("phoneNumber", hashed(google_phone(lead["phone"], country_code)))]
    contact = [{name: value} for name, value in contact if value]
    if now - clicked > timedelta(days=CLICK_ID_DAYS):
        return None, "more than 90 days since the click"
    if now - clicked > timedelta(days=CONTACT_DAYS):
        contact = []  # too late to match on contact details, so do not send them
        if not click_ids:
            return None, "no click ID, and more than 63 days since the click"
    if not click_ids and not contact:
        return None, "nothing to match on"
    payload = {
        "destinationReferences": [event["kind"]],
        "transactionId": event["id"],
        "eventTimestamp": event["time"].isoformat(timespec="seconds"),
        "eventSource": "OTHER",
    }
    if click_ids:
        payload["adIdentifiers"] = click_ids
    if contact:
        payload["userData"] = {"userIdentifiers": contact}
    if event["value"] is not None:
        payload.update(conversionValue=event["value"], currency=event["currency"])
    return payload, None


def meta_event(event, now, country_code="1"):
    """Return (payload, None) or (None, reason it was left out)."""
    lead, won = event["lead"], event["kind"] == "won_deal"
    if now - event["time"] > timedelta(days=META_DAYS):
        return None, "event is more than 7 days old"
    if lead["fbclid"] and not event["clicked"]:
        return None, "no click time"
    if lead["meta_lead_id"] and not re.fullmatch(r"[0-9]{15,17}", lead["meta_lead_id"]):
        return None, "Meta lead ID is not a 15 to 17 digit number"
    user = {}
    if lead["meta_lead_id"]:
        user["lead_id"] = int(lead["meta_lead_id"])
    if lead["fbclid"]:  # version.subdomainIndex.creationTime in milliseconds.fbclid, not hashed
        user["fbc"] = f"fb.1.{int(event['clicked'].timestamp() * 1000)}.{lead['fbclid']}"
    for name, value in (("em", hashed(meta_email(lead["email"]))),
                        ("ph", hashed(meta_phone(lead["phone"], country_code)))):
        if value:
            user[name] = [value]
    if not user:
        return None, "nothing to match on"
    custom = {}
    if event["value"] is not None:
        custom.update(value=event["value"], currency=event["currency"])
    if lead["meta_lead_id"]:  # Meta's layout for leads from its own instant forms
        name, source = ("Won deal" if won else "Qualified lead"), "system_generated"
        custom.update(event_source="crm", lead_event_source="Example CRM")
    else:
        name, source = ("Purchase" if won else "QualifiedLead"), "other"
    payload = {"event_name": name, "event_time": int(event["time"].timestamp()), "event_id": event["id"],
               "action_source": source, "user_data": user}
    if custom:
        payload["custom_data"] = custom
    return payload, None


def build(events, now, sent=frozenset(), country_code="1"):
    """Return {"google": [...], "meta": [...]} and a count of (platform, reason) for the rest."""
    ready, left_out = {"google": [], "meta": []}, Counter()
    for event in events:
        platform = platform_of(event["lead"])
        if platform not in ready:
            unclear = event["lead"]["fbclid"] and not platform
            left_out["neither", "has an fbclid, but no known Meta campaign" if unclear
                     else "not from a Google or Meta ad"] += 1
        elif event["lead"]["ad_consent"] != "granted":
            left_out[platform, "no ad consent on record"] += 1
        elif event["time"] > now:
            left_out[platform, "dated in the future"] += 1
        elif (platform, event["id"]) in sent:
            left_out[platform, "already sent"] += 1
        else:
            make = google_event if platform == "google" else meta_event
            payload, reason = make(event, now, country_code)
            if payload:
                ready[platform].append(payload)
            else:
                left_out[platform, reason] += 1
    return ready, left_out


def google_requests(events):
    account = {"accountType": "GOOGLE_ADS", "accountId": "REPLACE_WITH_CUSTOMER_ID"}
    destinations = [{"reference": kind, "operatingAccount": account, "loginAccount": account,
                     "productDestinationId": f"REPLACE_WITH_{kind.upper()}_CONVERSION_ACTION_ID"}
                    for kind in ("qualified_lead", "won_deal")]
    # Only leads with ad consent on record get this far. See build().
    consent = {"adUserData": "CONSENT_GRANTED", "adPersonalization": "CONSENT_GRANTED"}
    return [{"destinations": destinations, "encoding": "HEX", "consent": consent,
             "events": batch, "validateOnly": True} for batch in batches(events, GOOGLE_MAX_EVENTS)]


def meta_requests(events):
    return [{"data": batch} for batch in batches(events, META_MAX_EVENTS)]


def batches(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def read_sent(path):
    """A CSV with the columns platform,event_id that your real sender adds to after each success."""
    if not path:
        return frozenset()
    sent = set()
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                platform, event_id = ((row[c] or "").strip() for c in ("platform", "event_id"))
                if platform.lower() not in ("google", "meta") or not event_id:
                    raise run.DataError(f"{path} has a row that is not google or meta plus an event ID: {row}")
                sent.add((platform.lower(), event_id))
    except (OSError, KeyError, UnicodeDecodeError) as error:
        raise run.DataError(f"{path} needs the columns platform,event_id ({error!r})") from None
    return frozenset(sent)


def next_folder(parent):
    """Make run-001, run-002 and so on, so one run never touches the files of another."""
    number = 1
    while True:
        folder = parent / f"run-{number:03d}"
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            number += 1


def check_folder(folder):
    """Stop unless this is a new or empty folder."""
    if folder.is_symlink() and not folder.exists():
        sys.exit(f"{folder} is a broken link: the folder it points to does not exist. Choose another folder.")
    if folder.exists() and not folder.is_dir():
        sys.exit(f"{folder} is a file, not a folder. Choose another name.")
    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"{folder} is not empty. Choose a new folder, so none of your files are touched.")


def write(out, name, requests):
    for number, request in enumerate(requests, 1):
        path = out / f"{name}_{number}.json"
        with open(path, "x", encoding="utf-8") as f:  # "x" refuses to replace an existing file
            f.write(json.dumps(request, indent=2) + "\n")
        print(f"  wrote {path.name}")


def main():
    parser = argparse.ArgumentParser(description="Build conversion files for Google Ads and Meta. Never sends.")
    parser.add_argument("--csv", metavar="FOLDER", default=run.DEMO, help="folder with your own four CSV files")
    parser.add_argument("--now", help="pretend it is this time, such as 2026-12-01T09:00:00-05:00")
    parser.add_argument("--sent", metavar="FILE", help="CSV of events already sent: platform,event_id")
    parser.add_argument("--country-code", default="1", help="1 reads 10-digit numbers as US or Canadian (default). "
                        "Any other value: only numbers that start with + are used")
    parser.add_argument("--out", metavar="FOLDER", type=Path,
                        help="a new or empty folder (default: the next send_back/out/run-001, run-002 ...)")
    parser.add_argument("--no-sensitive-data", action="store_true",
                        help="confirm your files hold no health or other sensitive data")
    args = parser.parse_args()
    demo = Path(args.csv) == run.DEMO
    if not demo and not args.no_sensitive_data:
        sys.exit("Stop. Google and Meta do not allow health and other sensitive data in these uploads.\n"
                 "If you run a clinic, use example/run.py and report totals on your own side instead.\n"
                 "Otherwise, check your files and run again with --no-sensitive-data.")
    if args.out:
        check_folder(args.out)
    try:
        now = run.parse_time(args.now) if args.now else make_data.NOW if demo else datetime.now(timezone.utc)
    except ValueError as error:
        sys.exit(f"--now {error}")
    try:
        sent = read_sent(args.sent)
        events = find_events(run.load(args.csv))
    except run.DataError as error:
        sys.exit(f"Could not load the data. {error}")

    ready, left_out = build(events, now, sent, args.country_code)
    if args.out:
        out = args.out
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            sys.exit(f"Cannot create {out}: {error.strerror}")
    else:
        out = next_folder(HERE / "out")
    print("DRY RUN. Nothing is sent. " + ("Demo data, all made up." if demo else ""))
    print(f"As of {now.isoformat(timespec='minutes')}: {len(events)} qualified leads and won deals found.\nFiles go to {out}\n")
    for platform, requests in (("google", google_requests(ready["google"])), ("meta", meta_requests(ready["meta"]))):
        print(f"{platform.title()}: {len(ready[platform])} ready")
        write(out, platform, requests)
        for (where, reason), count in sorted(left_out.items()):
            if where == platform:
                print(f"  left out {count:>4}  {reason}")
        print()
    print("Neither")
    for (where, reason), count in sorted(left_out.items()):
        if where == "neither":
            print(f"  left out {count:>4}  {reason}")
    print()
    for platform in ("google", "meta"):
        if ready[platform]:
            sample = max(ready[platform], key=lambda e: "-won" in str(e))  # a won deal, if there is one
            print(f"Example {platform.title()} event:\n{json.dumps(sample, indent=2)}\n")


if __name__ == "__main__":
    main()
