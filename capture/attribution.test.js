// Run with: node --test capture/attribution.test.js
// Loads the real script into a small stand-in for a browser page.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const vm = require("node:vm");
const { execFileSync } = require("node:child_process");

const SOURCE = fs.readFileSync(path.join(__dirname, "attribution.js"), "utf8");
const DAY = 864e5;
const START = Date.parse("2026-03-01T12:00:00Z");

function browser({ blocked = false } = {}) {
  const store = new Map();
  let now = START;
  class FakeDate extends Date {
    constructor(...args) { super(...(args.length ? args : [now])); }
    static now() { return now; }
  }
  const tabs = []; // every open page, so one tab can tell the others that storage changed
  const guard = () => { if (blocked) throw new Error("storage is blocked"); };
  return {
    store,
    wait: (days) => { now += days * DAY; },
    // Open a page, like a real navigation: the script starts from nothing each time.
    open(href, names = []) {
      const inputs = names.map((name) => ({ value: "", getAttribute: () => name }));
      const listeners = {};
      const document = {
        querySelectorAll: () => inputs,
        addEventListener: (type, fn) => { listeners[type] = fn; },
      };
      const tell = (newValue) => tabs.filter((t) => t !== window)
        .forEach((t) => t.onstorage && t.onstorage({ key: "ad_attribution", newValue }));
      const window = {
        document,
        addEventListener: (type, fn) => { window["on" + type] = fn; },
        location: new URL(href),
        localStorage: {
          getItem: (k) => { guard(); return store.get(k) ?? null; },
          setItem: (k, v) => { guard(); store.set(k, v); tell(v); },
          removeItem: (k) => { guard(); store.delete(k); tell(null); },
        },
      };
      tabs.push(window);
      vm.runInNewContext(SOURCE, { window, URL, URLSearchParams, Date: FakeDate });
      return {
        ads: window.AdAttribution,
        values: () => Object.fromEntries(names.map((n, i) => [n, inputs[i].value])),
        submit: () => listeners.submit({ target: document }),
        inputs,
      };
    },
  };
}

const AD = "https://example.com/demo?gclid=AbC-123_x&utm_campaign=Spring%20Sale";

test("does nothing at all before consent", () => {
  const b = browser();
  const page = b.open(AD, ["click.gclid"]);
  page.ads.fill();
  page.submit();
  assert.equal(page.values()["click.gclid"], "");
  assert.equal(page.ads.addTo("https://forms.example.com/", ["forms.example.com"]), "https://forms.example.com/");
  assert.equal(b.store.size, 0);
});

test("keeps the click ID across pages, unchanged", () => {
  const b = browser();
  b.open(AD).ads.start();
  const page = b.open("https://example.com/contact", ["click.gclid", "last.utm_campaign", "click.at"]);
  page.ads.start();
  assert.deepEqual(page.values(), {
    "click.gclid": "AbC-123_x", "last.utm_campaign": "Spring Sale", "click.at": "2026-03-01T12:00:00.000Z",
  });
});

test("first touch stays, last touch moves, and two visits are never mixed", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(5);
  const page = b.open("https://example.com/?fbclid=Fb_9&utm_medium=paid_social",
    ["first.gclid", "last.gclid", "last.fbclid", "last.utm_campaign"]);
  page.ads.start();
  assert.deepEqual(page.values(),
    { "first.gclid": "AbC-123_x", "last.gclid": "", "last.fbclid": "Fb_9", "last.utm_campaign": "" });
});

test("an email visit after the ad does not lose the ad click", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(2);
  const page = b.open("https://example.com/?utm_source=newsletter", ["last.utm_source", "click.gclid"]);
  page.ads.start();
  assert.deepEqual(page.values(), { "last.utm_source": "newsletter", "click.gclid": "AbC-123_x" });
});

test("reloading the landing page does not restart the 90 days", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(89);
  const kept = b.open(AD, ["click.gclid", "click.at"]);
  kept.ads.start();
  assert.equal(kept.values()["click.at"], "2026-03-01T12:00:00.000Z");
  b.wait(1);
  const expired = b.open("https://example.com/", ["click.gclid"]);
  expired.ads.start();
  assert.equal(expired.values()["click.gclid"], "");
});

test("withdrawing consent deletes the data and empties the form", () => {
  const b = browser();
  const page = b.open(AD, ["click.gclid"]);
  page.ads.start();
  page.ads.forget();
  page.submit();
  assert.equal(page.values()["click.gclid"], "");
  assert.equal(b.store.size, 0);
});

test("fills a form that appears late, at submit", () => {
  const page = browser().open(AD, ["click.gclid"]);
  page.ads.start();
  page.inputs[0].value = ""; // as if the form had just been added
  page.submit();
  assert.equal(page.values()["click.gclid"], "AbC-123_x");
});

test("passes the click only to the hosts you name", () => {
  const page = browser().open(AD);
  page.ads.start();
  const url = "https://forms.example.com/f?id=7";
  assert.equal(page.ads.addTo(url, ["forms.example.com"]),
    "https://forms.example.com/f?id=7&gclid=AbC-123_x&utm_campaign=Spring+Sale");
  assert.equal(page.ads.addTo(url, ["example.com"]), url);
});

test("works for one page when storage is blocked or damaged", () => {
  const page = browser({ blocked: true }).open(AD, ["click.gclid"]);
  page.ads.start();
  assert.equal(page.values()["click.gclid"], "AbC-123_x");
  const b = browser();
  b.store.set("ad_attribution", "{not json");
  b.open(AD).ads.start();
  assert.match(b.store.get("ad_attribution"), /AbC-123_x/);
});

test("ignores a click ID that is not one, and saves no other part of the URL", () => {
  const b = browser();
  b.open("https://example.com/?gclid=%3Cscript%3E&utm_source=x&email=lead@example.com").ads.start();
  const saved = b.store.get("ad_attribution");
  assert.doesNotMatch(saved, /script|lead@example/);
  assert.match(saved, /"utm_source":"x"/);
});

test("an old ad link opened again keeps its original click time", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(2);
  b.open("https://example.com/?utm_source=newsletter").ads.start();
  b.wait(80);
  const again = b.open(AD, ["click.at", "first_click.at"]);
  again.ads.start();
  assert.deepEqual(again.values(),
    { "click.at": "2026-03-01T12:00:00.000Z", "first_click.at": "2026-03-01T12:00:00.000Z" });
});

test("reopening the first ad link does not take credit from a later ad", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(3);
  b.open("https://example.com/?fbclid=Fb_9&utm_medium=paid_social&utm_campaign=second").ads.start();
  b.wait(3);
  const page = b.open(AD, ["first_click.utm_campaign", "click.utm_campaign"]);
  page.ads.start();
  assert.deepEqual(page.values(), { "first_click.utm_campaign": "Spring Sale", "click.utm_campaign": "second" });
});

test("when the first ad click expires, the next oldest one we know takes its place", () => {
  const b = browser();
  b.open(AD).ads.start();
  b.wait(60);
  b.open("https://example.com/?gclid=second&utm_campaign=Two").ads.start();
  b.wait(40);
  const page = b.open("https://example.com/", ["first_click.gclid", "click.gclid"]);
  page.ads.start();
  assert.deepEqual(page.values(), { "first_click.gclid": "second", "click.gclid": "second" });
});

test("never saves the page address or an email hidden in a UTM tag", () => {
  for (const email of ["jane%40example.com", "jane%2540example.com"]) {
    const b = browser();
    b.open(`https://example.com/private-page?gclid=a1&utm_source=x&utm_content=${email}`).ads.start();
    const saved = b.store.get("ad_attribution");
    assert.doesNotMatch(saved, /jane|private-page/);
    assert.deepEqual(Object.keys(JSON.parse(saved).click).sort(), ["at", "gclid", "utm_source"]);
  }
});

test("withdrawing consent also empties the forms in other open tabs", () => {
  const b = browser();
  const one = b.open(AD, ["click.gclid"]);
  const two = b.open(AD, ["click.gclid"]);
  one.ads.start();
  two.ads.start();
  assert.equal(two.values()["click.gclid"], "AbC-123_x");
  one.ads.forget();
  assert.equal(two.values()["click.gclid"], "");
  two.submit();
  assert.equal(two.values()["click.gclid"], "");
});

test("an fbclid without a paid marker is not an ad click, in either order", () => {
  const names = ["click.gclid", "click.fbclid", "click.utm_campaign", "first_click.gclid", "first_click.fbclid"];
  const google = "https://example.com/?gclid=AAA&utm_campaign=111";
  for (const post of ["?fbclid=ORG", "?fbclid=ORG&utm_medium=social&utm_campaign=post", "?fbclid=ORG&utm_campaign=222"]) {
    for (const order of [[google, "https://example.com/" + post], ["https://example.com/" + post, google]]) {
      const b = browser();
      let page;
      for (const url of order) {
        page = b.open(url, names);
        page.ads.start();
        b.wait(1);
      }
      assert.deepEqual(page.values(), { "click.gclid": "AAA", "click.fbclid": "", "click.utm_campaign": "111",
        "first_click.gclid": "AAA", "first_click.fbclid": "" });
      assert.doesNotMatch(b.store.get("ad_attribution"), /ORG/);
    }
  }
});

test("a Google ad link shared on Facebook stays a Google click", () => {
  const page = browser().open("https://example.com/?gclid=AAA&utm_medium=cpc&fbclid=ORG", ["click.gclid", "click.fbclid"]);
  page.ads.start();
  assert.deepEqual(page.values(), { "click.gclid": "AAA", "click.fbclid": "" });
});

test("the paid marker can be changed", () => {
  const url = "https://example.com/?fbclid=Fb_9&utm_medium=META-ads";
  const standard = browser().open(url, ["click.fbclid"]);
  standard.ads.start();
  assert.equal(standard.values()["click.fbclid"], "");
  const changed = browser().open(url, ["click.fbclid"]);
  changed.ads.start({ paidMediums: ["meta-ads"] });
  assert.equal(changed.values()["click.fbclid"], "Fb_9");
});

test("has no network code and sets no cookies", () => {
  assert.doesNotMatch(SOURCE, /fetch\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource|new Image|\.cookie/);
});

test("the form fields in the README become a leads.csv the report can read", () => {
  // Field names and data-ad-field values are read from the README, so the two can't drift apart.
  const readme = fs.readFileSync(path.join(__dirname, "..", "README.md"), "utf8");
  const fields = [...readme.matchAll(/<input type="hidden" name="(\w+)"\s+data-ad-field="([\w.]+)">/g)]
    .map((m) => [m[1], m[2]]);
  assert.ok(fields.length >= 7);

  const visits = {
    "ad, then newsletter": ["?gclid=g1&utm_campaign=spring", "?utm_source=mail&utm_campaign=newsletter"],
    "two ads": ["?gclid=g2&utm_campaign=spring", "?fbclid=f2&utm_medium=paid_social&utm_campaign=webinar"],
    "newsletter, then ad": ["?utm_source=mail&utm_campaign=newsletter", "?fbclid=f3&utm_medium=Paid_Social&utm_campaign=webinar"],
    "second ad has no campaign name": ["?gclid=g4&utm_campaign=spring", "?gclid=g5"],
    "Google ad, then an ordinary Facebook post": ["?gclid=g6&utm_campaign=spring", "?fbclid=ORG1"],
    "ordinary Facebook post, then Google ad": ["?fbclid=ORG2", "?gclid=g7&utm_campaign=spring"],
    "ordinary Facebook post only": ["?fbclid=ORG3&utm_source=facebook&utm_medium=social"],
    "Google ad with a campaign that is not in campaigns.csv": ["?gclid=g8&utm_campaign=sprnig"],
    "newsletter only": ["?utm_source=mail&utm_campaign=newsletter"],
  };
  const columns = ["lead_id", "submitted_at", "first_campaign_id", "last_campaign_id", "clicked_at", "gclid",
    "gbraid", "wbraid", "fbclid", "meta_lead_id", "email", "phone", "ad_consent", "qualified_at"];
  const rows = Object.values(visits).map((urls, i) => {
    const b = browser();
    let page;
    for (const query of urls) {
      page = b.open("https://example.com/" + query, fields.map((f) => f[1]));
      page.ads.start();
      b.wait(1);
    }
    const form = Object.fromEntries(fields.map(([name, from]) => [name, page.values()[from]]));
    const lead = { ...form, lead_id: `DEMO-${i}`, submitted_at: "2026-03-05T12:00:00Z", ad_consent: "granted" };
    return columns.map((c) => lead[c] ?? "");
  });

  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "ads-"));
  try {
    const save = (name, lines) => fs.writeFileSync(path.join(folder, name), lines.map((l) => l.join(",")).join("\n") + "\n");
    save("leads.csv", [columns, ...rows]);
    save("campaigns.csv", [["campaign_id", "platform", "campaign_name"], ["spring", "google", "Spring"], ["webinar", "meta", "Webinar"]]);
    save("ad_spend.csv", [["day", "campaign_id", "clicks", "cost"], ["2026-03-01", "spring", 9, "90.00"], ["2026-03-01", "webinar", 5, "50.00"]]);
    save("deals.csv", [["deal_id", "lead_id", "status", "opened_at", "closed_at", "value", "currency"],
      ...Object.keys(visits).map((_, i) =>
        [`D${i}`, `DEMO-${i}`, "won", "2026-03-06T12:00:00Z", "2026-03-20T12:00:00Z", "500.00", "USD"])]);
    const leads = (credit) => {
      const out = execFileSync("python3", [path.join(__dirname, "..", "example", "run.py"), "--csv", folder, "--credit", credit], { encoding: "utf8" });
      return Object.fromEntries(["Spring", "Webinar", "(no campaign)"]
        .map((name) => [name, Number(out.split("\n").find((l) => l.startsWith(name)).slice(name.length).trim().split(/\s+/)[1])]));
    };
    // A newsletter or an ordinary post never takes credit. A missing or unknown campaign is not guessed.
    assert.deepEqual(leads("last"), { Spring: 3, Webinar: 2, "(no campaign)": 4 });
    assert.deepEqual(leads("first"), { Spring: 5, Webinar: 1, "(no campaign)": 3 });

    // The same file, sent back: ordinary posts must never become a Meta purchase.
    execFileSync("python3", [path.join(__dirname, "..", "send_back", "build.py"), "--csv", folder, "--no-sensitive-data",
      "--now", "2026-03-21T12:00:00Z", "--out", path.join(folder, "out")]);
    const sent = (name) => JSON.parse(fs.readFileSync(path.join(folder, "out", name), "utf8"));
    assert.deepEqual(sent("google_1.json").events.map((e) => e.adIdentifiers.gclid).sort(), ["g1", "g5", "g6", "g7", "g8"]);
    assert.deepEqual(sent("meta_1.json").data.map((e) => e.user_data.fbc.split(".").pop()).sort(), ["f2", "f3"]);
  } finally {
    fs.rmSync(folder, { recursive: true });
  }
});
