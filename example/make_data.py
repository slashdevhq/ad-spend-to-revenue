"""Write the made-up demo CSVs. Same numbers every time.

    python3 example/make_data.py

An invented company that sells warehouse software to other businesses.
The numbers were picked to show the method. They are not benchmarks.
"""
import csv
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).parent / "data"
START, END = date(2026, 1, 1), date(2026, 11, 30)
EASTERN = timezone(timedelta(hours=-5))  # kept at -05:00 all year to keep the demo simple
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=EASTERN)  # "today" in the demo

# id, platform, name, cost per day, cost per click, leads per day,
# chance a lead is qualified, chance a qualified lead is won, typical deal, typical days to close
CAMPAIGNS = [
    ("C1", "google", "Inventory Software Search", 236, 14.20, 0.80, .46, .20, 14500, 58),
    ("C2", "google", "Competitor Comparison Search", 128, 17.60, 0.34, .58, .27, 17800, 44),
    ("C3", "google", "Barcode Scanner Search", 104, 6.10, 0.72, .21, .22, 6200, 35),
    ("C4", "meta", "Free Stock Template", 112, 2.30, 2.30, .09, .12, 5400, 40),
    ("C5", "meta", "Operations Webinar", 92, 4.80, 0.62, .34, .22, 12600, 82),
]
ORGANIC = ("", "", "", 0, 0, 0.75, .40, .24, 11800, 50)


def stamp(moment):
    return moment.isoformat(timespec="seconds") if moment else ""


def make(rng):
    spend, people, deals = [], [], []
    for day in (START + timedelta(days=n) for n in range((END - START).days + 1)):
        weekend = 0.45 if day.weekday() >= 5 else 1.0
        for campaign in CAMPAIGNS + [ORGANIC]:
            cid, platform, _, budget, per_click, per_day, p_qualified, p_won, typical, cycle = campaign
            if cid:
                cost = round(budget * weekend * rng.uniform(.75, 1.25), 2)
                spend.append([day.isoformat(), cid, max(1, round(cost / per_click)), f"{cost:.2f}"])
            expected = per_day * weekend
            for _ in range(int(expected) + (rng.random() < expected % 1)):
                person = make_lead(rng, day, cid, platform, p_qualified)
                people.append(person)
                if person["qualified_at"]:
                    deals += make_deals(rng, person, p_won, typical, cycle)

    people.sort(key=lambda p: p["submitted_at"])
    for number, person in enumerate(people, 1):
        finish_lead(person, number)
    deals.sort(key=lambda d: d["opened_at"])
    for number, deal in enumerate(deals, 1):
        deal["deal_id"], deal["lead_id"] = f"DEMO-D{number:04d}", deal.pop("person")["lead_id"]
        deal["opened_at"], deal["closed_at"] = stamp(deal["opened_at"]), stamp(deal["closed_at"])
    return spend, people, deals


def make_lead(rng, day, cid, platform, p_qualified):
    submitted = datetime(day.year, day.month, day.day, rng.randint(8, 18), rng.randint(0, 59), tzinfo=EASTERN)
    clicked = submitted - timedelta(minutes=rng.choice([4, 9, 15, 40, 60 * 26, 60 * 24 * 6])) if cid else None
    first = rng.choice([c[0] for c in CAMPAIGNS]) if cid and rng.random() < .18 else cid
    kind = ""
    if platform == "google" and rng.random() > .08:  # the rest lost the click ID on the way
        kind = rng.choices(["gclid", "gbraid", "wbraid"], [90, 4, 6])[0]
    elif platform == "meta" and rng.random() > .12:
        kind = "meta_lead_id" if rng.random() < .35 else "fbclid"
    qualified = submitted + timedelta(days=rng.randint(1, 9), hours=2) if rng.random() < p_qualified else None
    return {"submitted_at": submitted, "first_campaign_id": first, "last_campaign_id": cid, "clicked_at": clicked,
            "kind": kind, "no_phone": rng.random() < .3,
            "ad_consent": rng.choices(["granted", "denied", "unknown"], [84, 9, 7])[0],
            "qualified_at": qualified if qualified and qualified <= NOW else None}


def make_deals(rng, person, p_won, typical, cycle):
    """Most qualified leads get one deal. A few winners buy again."""
    found, opened = [], person["qualified_at"] + timedelta(hours=3)
    while opened < NOW:
        days = max(4, round(rng.lognormvariate(0, .55) * cycle))
        won, closed = rng.random() < p_won, opened + timedelta(days=days, minutes=rng.randint(0, 300))
        status = "open" if closed > NOW else "won" if won else "lost"
        found.append({"person": person, "status": status, "opened_at": opened,
                      "closed_at": None if status == "open" else closed,
                      "value": f"{round(typical * rng.uniform(.6, 1.5), -2):.2f}", "currency": "USD"})
        if status != "won" or rng.random() > .18:
            break
        opened, p_won = closed + timedelta(days=rng.randint(20, 60)), .6
    return found


def finish_lead(person, number):
    kind = person.pop("kind")
    person["lead_id"] = f"DEMO-L{number:04d}"
    for name in ("gclid", "gbraid", "wbraid", "fbclid"):
        person[name] = f"DEMO-{name}-{number:04d}" if kind == name else ""
    person["meta_lead_id"] = str(10 ** 15 + number) if kind == "meta_lead_id" else ""
    person["email"] = f"Lead{number:04d}@example.com"
    # 555-0100 to 555-0199 is set aside for made-up numbers.
    person["phone"] = "" if person.pop("no_phone") else f"({201 + number % 9}) 555-01{number % 100:02d}"
    for name in ("submitted_at", "clicked_at", "qualified_at"):
        person[name] = stamp(person[name])


LEAD_COLUMNS = ["lead_id", "submitted_at", "first_campaign_id", "last_campaign_id", "clicked_at", "gclid", "gbraid",
                "wbraid", "fbclid", "meta_lead_id", "email", "phone", "ad_consent", "qualified_at"]
DEAL_COLUMNS = ["deal_id", "lead_id", "status", "opened_at", "closed_at", "value", "currency"]


def main(folder=DATA):
    spend, leads, deals = make(random.Random(2026))
    files = {
        "campaigns": (["campaign_id", "platform", "campaign_name"], [c[:3] for c in CAMPAIGNS]),
        "ad_spend": (["day", "campaign_id", "clicks", "cost"], spend),
        "leads": (LEAD_COLUMNS, [[lead[c] for c in LEAD_COLUMNS] for lead in leads]),
        "deals": (DEAL_COLUMNS, [[deal[c] for c in DEAL_COLUMNS] for deal in deals]),
    }
    Path(folder).mkdir(parents=True, exist_ok=True)
    for name, (columns, rows) in files.items():
        with open(Path(folder) / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows([columns, *rows])


if __name__ == "__main__":
    main()
