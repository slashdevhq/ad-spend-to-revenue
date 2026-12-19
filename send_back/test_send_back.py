"""Run with: python3 -m unittest discover -s send_back

The "official" tests use the examples printed in Google's and Meta's own documentation.
"""
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import build
from normalize import google_email, google_phone, hashed, meta_email, meta_phone, sha256

HERE = Path(__file__).parent
NOW = datetime.fromisoformat("2026-12-01T09:00:00-05:00")


class OfficialExamples(unittest.TestCase):
    def test_google_hashes(self):
        # developers.google.com/data-manager/api/devguides/events/google-ads/offline/send-events
        self.assertEqual(hashed(google_email("john.smith@EXAMPLE.COM")).upper(),
                         "8E621E3D0368631D263D07A351FA8D34FBA0D17C15FBCDEC11A5F58008D022A0")
        self.assertEqual(hashed(google_phone("+1 (800) 555-0199")).upper(),
                         "78724165620B8A76386CAB242569EBC85DD2346F3F5AE88DC13BB57E31020B90")

    def test_google_formats(self):
        # developers.google.com/data-manager/api/devguides/concepts/formatting
        self.assertEqual(google_email("cloudy.sanfrancisco+shopping@gmail.com"), "cloudysanfrancisco@gmail.com")
        self.assertEqual(google_email("user.name+NYC@Example.com"), "user.name+nyc@example.com")
        self.assertEqual(google_phone("(800)555-0100"), "+18005550100")

    def test_meta_hashes(self):
        # developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters
        self.assertEqual(hashed(meta_email("John_Smith@gmail.com")),
                         "62a14e44f765419d10fea99367361a727c12365e2520f32218d505ed9aa0f62f")
        self.assertEqual(hashed(meta_phone("(650)555-1212")),
                         "e323ec626319ca94ee8bff2e4c87cf613be6ea19919ed1364124e16807ab3176")


class Normalizing(unittest.TestCase):
    def test_the_same_person_hashes_differently_on_each_platform(self):
        self.assertNotEqual(hashed(google_phone("650-555-0100")), hashed(meta_phone("650-555-0100")))
        self.assertEqual(meta_email(" A.B+c@Gmail.com "), "a.b+c@gmail.com")
        self.assertEqual(google_email(" A.B+c@Gmail.com "), "ab@gmail.com")

    def test_missing_or_unclear_values_are_never_hashed(self):
        for value in (None, "", "   ", "n/a", "two@at@example.com", "no-dot@example"):
            self.assertIsNone(hashed(google_email(value)), value)
            self.assertIsNone(hashed(meta_email(value)), value)
        for value in (None, "", "555-0100", "0812 555 0100", "650-555-0100 ext 4", "+44 (0)20 5550 0100", "+1",
                      "0612345678", "070 123 45 67", "+10612345678", "123-456-7890", "1234567890",
                      "202-155-0100", "911-555-0100", "202-911-0100"):
            self.assertIsNone(hashed(google_phone(value)), value)
            self.assertIsNone(hashed(meta_phone(value)), value)

    def test_numbers_outside_north_america_need_a_plus(self):
        self.assertEqual(google_phone("+44 20 5550 0100", "44"), "+442055500100")
        self.assertIsNone(google_phone("2055500100", "44"))


def event(kind="won_deal", clicked_days_ago=10.0, happened_days_ago=1.0, **lead):
    clicked = NOW - timedelta(days=clicked_days_ago)
    blank = dict.fromkeys(["gclid", "gbraid", "wbraid", "fbclid", "meta_lead_id", "phone"])
    won = kind == "won_deal"
    return {"kind": kind, "id": "E1", "time": NOW - timedelta(days=happened_days_ago), "clicked": clicked,
            "value": 9000.0 if won else None, "currency": "USD" if won else None,
            "lead": {**blank, "email": "Lead1@example.com", "ad_consent": "granted", "platform": "google", **lead}}


class GoogleEvents(unittest.TestCase):
    def test_full_payload(self):
        payload, _ = build.google_event(event(gclid="AbC_1", phone="(202) 555-0101"), NOW)
        self.assertEqual(payload, {
            "destinationReferences": ["won_deal"], "transactionId": "E1",
            "eventTimestamp": "2026-11-30T09:00:00-05:00", "eventSource": "OTHER",
            "adIdentifiers": {"gclid": "AbC_1"}, "conversionValue": 9000.0, "currency": "USD",
            "userData": {"userIdentifiers": [{"emailAddress": sha256("lead1@example.com")},
                                             {"phoneNumber": sha256("+12025550101")}]}})

    def test_upload_windows(self):
        def result(days, **lead):
            return build.google_event(event(clicked_days_ago=days, **lead), NOW)
        self.assertIn("userData", result(63, gclid="a")[0])
        self.assertNotIn("userData", result(63.1, gclid="a")[0])
        self.assertIsNotNone(result(90, gclid="a")[0])
        self.assertEqual(result(90.1, gclid="a"), (None, "more than 90 days since the click"))
        self.assertIsNotNone(result(63)[0])
        self.assertEqual(result(63.1), (None, "no click ID, and more than 63 days since the click"))

    def test_impossible_times_are_left_out(self):
        self.assertIsNone(build.google_event(event(gclid="a", clicked_days_ago=.1, happened_days_ago=0), NOW)[0])
        self.assertIsNone(build.google_event(event(gclid="a", clicked_days_ago=3, happened_days_ago=4), NOW)[0])

    def test_request(self):
        requests = build.google_requests([{}] * 2001)
        self.assertEqual([len(r["events"]) for r in requests], [2000, 1])
        self.assertTrue(all(r["validateOnly"] is True and r["encoding"] == "HEX" for r in requests))
        self.assertEqual({d["reference"] for d in requests[0]["destinations"]}, {"won_deal", "qualified_lead"})


class MetaEvents(unittest.TestCase):
    def test_website_lead(self):
        payload, _ = build.meta_event(event(fbclid="AbC_9", platform="meta"), NOW)
        clicked_ms = int((NOW - timedelta(days=10)).timestamp()) * 1000
        self.assertEqual(payload, {
            "event_name": "Purchase", "event_time": int(NOW.timestamp()) - 86400, "event_id": "E1",
            "action_source": "other", "custom_data": {"value": 9000.0, "currency": "USD"},
            "user_data": {"fbc": f"fb.1.{clicked_ms}.AbC_9", "em": [sha256("lead1@example.com")]}})

    def test_instant_form_lead_uses_the_crm_layout(self):
        payload, _ = build.meta_event(event("qualified_lead", meta_lead_id="1234567890123456"), NOW)
        self.assertEqual(payload["action_source"], "system_generated")
        self.assertEqual(payload["user_data"]["lead_id"], 1234567890123456)
        self.assertEqual(payload["custom_data"], {"event_source": "crm", "lead_event_source": "Example CRM"})

    def test_one_odd_meta_lead_id_does_not_stop_the_rest(self):
        odd = [event(meta_lead_id=value, platform="meta") for value in ("l:123", "l:1234567890123456", "123")]
        ready, left_out = build.build([*odd, event(fbclid="a", platform="meta")], NOW)
        self.assertEqual(len(ready["meta"]), 1)
        self.assertEqual(left_out["meta", "Meta lead ID is not a 15 to 17 digit number"], 3)

    def test_seven_day_limit(self):
        self.assertIsNotNone(build.meta_event(event(fbclid="a", happened_days_ago=7), NOW)[0])
        self.assertIsNone(build.meta_event(event(fbclid="a", happened_days_ago=7.01), NOW)[0])

    def test_batches(self):
        self.assertEqual([len(r["data"]) for r in build.meta_requests([{}] * 1001)], [1000, 1])


class Building(unittest.TestCase):
    def test_every_event_is_either_ready_or_explained(self):
        db = build.run.load(build.run.DEMO)
        events = build.find_events(db)
        db.close()
        ready, left_out = build.build(events, NOW)
        self.assertEqual(len(events), len(ready["google"]) + len(ready["meta"]) + sum(left_out.values()))
        self.assertEqual(len({e["id"] for e in events}), len(events), "event IDs must be unique")
        self.assertTrue(ready["google"] and ready["meta"])

    def test_only_consent_that_was_given_counts(self):
        for consent in ("denied", "unknown"):
            for click in ({"gclid": "a"}, {"fbclid": "a", "platform": "meta"}):
                ready, left_out = build.build([event(ad_consent=consent, **click)], NOW)
                self.assertEqual(ready, {"google": [], "meta": []})
                self.assertEqual(sum(left_out.values()), 1)

    def test_a_result_only_goes_to_the_platform_that_was_clicked(self):
        cases = [  # the lead, then where it goes
            (dict(platform="google", gclid="a"), "google"),
            (dict(platform="meta", fbclid="b"), "meta"),
            (dict(platform="google", fbclid="ordinary post"), "google"),
            (dict(platform="meta", gclid="older click", fbclid="b"), "meta"),
            (dict(platform="other", gclid="older click", fbclid="b"), None),
            # The campaign is blank or unknown. Only Google adds a gclid to ads alone.
            (dict(platform=None, gclid="a", fbclid="ordinary post"), "google"),
            (dict(platform=None, meta_lead_id="1234567890123456"), "meta"),
            (dict(platform=None, fbclid="ordinary post"), None),
            (dict(platform=None), None),
        ]
        for lead, expected in cases:
            with self.subTest(lead):
                ready, left_out = build.build([event(**lead)], NOW)
                self.assertEqual([name for name in ready if ready[name]], [expected] if expected else [])
                self.assertEqual(sum(left_out.values()), 0 if expected else 1)

    def test_an_fbclid_that_is_left_out_is_explained(self):
        _, left_out = build.build([event(platform=None, fbclid="ordinary post")], NOW)
        self.assertEqual(left_out["neither", "has an fbclid, but no known Meta campaign"], 1)

    def test_events_already_sent_are_skipped(self):
        ready, left_out = build.build([event(gclid="a")], NOW, sent={("google", "E1")})
        self.assertEqual((ready["google"], left_out["google", "already sent"]), ([], 1))
        ready, _ = build.build([event(gclid="a")], NOW, sent={("meta", "E1")})
        self.assertEqual(len(ready["google"]), 1)


class DryRun(unittest.TestCase):
    def test_there_is_no_network_code(self):
        allowed = {"argparse", "csv", "json", "sys", "collections", "datetime", "pathlib", "hashlib", "re",
                   "random", "sqlite3", "make_data", "run", "normalize"}
        example = HERE.parent / "example"
        for path in (HERE / "build.py", HERE / "normalize.py", example / "run.py", example / "make_data.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module]
                    self.assertLessEqual({n.split(".")[0] for n in names}, allowed, path.name)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def run_build(self, *args):
        return subprocess.run([sys.executable, str(HERE / "build.py"), *map(str, args)], capture_output=True, text=True)

    def test_files_hold_no_plain_contact_details(self):
        result = self.run_build("--out", self.folder / "new")
        self.assertEqual(result.returncode, 0, result.stderr)
        files = sorted((self.folder / "new").iterdir())
        self.assertEqual([f.name for f in files], ["google_1.json", "meta_1.json"])
        text = "".join(f.read_text(encoding="utf-8") for f in files)
        self.assertIsNone(re.search(r"@|555-01", text))
        self.assertTrue(json.loads(files[0].read_text(encoding="utf-8"))["validateOnly"])

    def test_a_folder_with_files_in_it_is_left_alone(self):
        for name in ("google_credentials.json", "meta_1.json"):
            (self.folder / name).write_text("mine", encoding="utf-8")
        result = self.run_build("--out", self.folder)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not empty", result.stderr)
        self.assertEqual({f.name: f.read_text(encoding="utf-8") for f in self.folder.iterdir()},
                         {"google_credentials.json": "mine", "meta_1.json": "mine"})

    def test_an_out_path_that_cannot_be_used_gives_a_clear_message(self):
        link, file = self.folder / "link", self.folder / "file"
        link.symlink_to(self.folder / "gone")
        file.write_text("mine", encoding="utf-8")
        for path, message in ((link, "broken link"), (file, "not a folder"), (file / "new", "Cannot create")):
            result = self.run_build("--out", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(file.read_text(encoding="utf-8"), "mine")

    def test_each_run_gets_its_own_folder(self):
        self.assertEqual([build.next_folder(self.folder).name for _ in range(2)], ["run-001", "run-002"])

    def test_your_own_files_need_the_sensitive_data_check(self):
        result = self.run_build("--csv", self.folder, "--out", self.folder / "new")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("If you run a clinic", result.stderr)

    def test_a_bad_time_in_the_data_is_not_blamed_on_now(self):
        data = self.folder / "data"
        shutil.copytree(build.run.DEMO, data)
        text = (data / "deals.csv").read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if ",won," in l)
        closed = line.split(",")[4]
        (data / "deals.csv").write_text(text.replace(closed, "2026-02-30T10:00:00-05:00", 1), encoding="utf-8")
        result = self.run_build("--csv", data, "--no-sensitive-data", "--out", self.folder / "new")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--now", result.stderr)
        self.assertRegex(result.stderr, r"deals\.csv line \d+: closed_at")
        self.assertIn("--now", self.run_build("--now", "yesterday").stderr)

    def test_the_sent_list_accepts_any_case_and_refuses_unknown_platforms(self):
        sent = self.folder / "sent.csv"
        sent.write_text("platform,event_id\nGoogle, E1 \nMETA,E2\n", encoding="utf-8")
        self.assertEqual(build.read_sent(sent), {("google", "E1"), ("meta", "E2")})
        for bad in ("platform,event_id\nGoogle Ads,E1\n", "platform,id\ngoogle,E1\n", "platform,event_id\ngoogle\n"):
            sent.write_text(bad, encoding="utf-8")
            with self.assertRaises(build.run.DataError):
                build.read_sent(sent)


if __name__ == "__main__":
    unittest.main()
