// Run with: node --test capture/attribution.test.js
// Loads the real script into a small stand-in for a browser page.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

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
      const window = {
        document,
        location: new URL(href),
        localStorage: {
          getItem: (k) => { guard(); return store.get(k) ?? null; },
          setItem: (k, v) => { guard(); store.set(k, v); },
          removeItem: (k) => { guard(); store.delete(k); },
        },
      };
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
  const page = b.open("https://example.com/?fbclid=Fb_9&utm_source=facebook",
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
