/*
 * Remembers which ad a visitor came from and fills hidden form fields with it.
 * No dependencies, no network calls, no cookies.
 *
 * NOTHING happens until your consent tool calls AdAttribution.start().
 *
 *   AdAttribution.start()          consent given: read the URL, save it, fill the forms
 *   AdAttribution.forget()         consent withdrawn: delete it and empty the fields
 *   AdAttribution.fill()           fill again, after a form was added to the page late
 *   AdAttribution.addTo(url, hosts)   pass the ad click on to a form on another domain
 *
 * Hidden fields:  <input type="hidden" name="gclid" data-ad-field="click.gclid">
 */
(function (root) {
  "use strict";

  var KEY = "ad_attribution";
  var DAYS = 90; // Google keeps a GCLID for 90 days, so an older one is no use.
  var CLICK_IDS = ["gclid", "gbraid", "wbraid", "fbclid"];
  var UTMS = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
  var started = false;

  function read() {
    var saved;
    try { saved = JSON.parse(root.localStorage.getItem(KEY)); } catch (e) { /* blocked or damaged */ }
    var fresh = {};
    ["first", "last", "click"].forEach(function (name) {
      var touch = saved && saved[name];
      var age = touch ? Date.now() - Date.parse(touch.at) : NaN;
      if (age >= 0 && age < DAYS * 864e5) fresh[name] = touch;
    });
    return fresh;
  }

  // One visit that arrived with a click ID or a UTM tag. Otherwise null.
  function touchFromUrl() {
    var params = new URLSearchParams(root.location.search);
    var touch = {};
    CLICK_IDS.forEach(function (name) {
      var value = params.get(name) || "";
      // Never trim or change the case of a click ID. If it looks wrong, skip it.
      if (/^[\w.~-]{1,500}$/.test(value)) touch[name] = value;
    });
    UTMS.forEach(function (name) {
      var value = (params.get(name) || "").trim().slice(0, 200);
      if (value) touch[name] = value;
    });
    if (!Object.keys(touch).length) return null;
    touch.page = root.location.origin + root.location.pathname; // no query: it can hold personal data
    touch.at = new Date().toISOString();
    return touch;
  }

  function sameVisit(a, b) {
    return CLICK_IDS.concat(UTMS).every(function (name) { return a[name] === b[name]; });
  }

  function hasClickId(touch) {
    return CLICK_IDS.some(function (name) { return touch[name]; });
  }

  var memory = {}; // used when the browser blocks storage

  function start() {
    started = true;
    var data = read();
    if (!Object.keys(data).length) data = memory;
    var touch = touchFromUrl();
    // A page reload is not a new click, so it keeps the original time.
    if (touch && !(data.last && sameVisit(data.last, touch))) {
      // Replace a touch as a whole. Mixing two visits would credit an ad that never existed.
      data.last = touch;
      if (!data.first) data.first = touch;
      if (hasClickId(touch)) data.click = touch; // survives a later email or newsletter visit
    }
    memory = data;
    try { root.localStorage.setItem(KEY, JSON.stringify(data)); } catch (e) { /* this page only */ }
    fill();
  }

  function fill(scope) {
    if (!started) return;
    (scope && scope.querySelectorAll ? scope : root.document)
      .querySelectorAll("[data-ad-field]").forEach(function (input) {
        var path = input.getAttribute("data-ad-field").split("."); // "click.gclid"
        input.value = (memory[path[0]] || {})[path[1]] || "";
      });
  }

  function forget() {
    memory = {};
    fill();
    started = false;
    try { root.localStorage.removeItem(KEY); } catch (e) { /* nothing was saved */ }
  }

  // Only for hosts you list, so click IDs are never handed to a stranger's site.
  function addTo(url, hosts) {
    var target = new URL(url, root.location.href);
    var touch = memory.click || memory.last;
    if (!started || !touch || (hosts || []).indexOf(target.hostname) < 0) return url;
    CLICK_IDS.concat(UTMS).forEach(function (name) {
      if (touch[name]) target.searchParams.set(name, touch[name]);
    });
    return target.href;
  }

  // Covers forms that were added to the page after start().
  root.document.addEventListener("submit", function (event) { fill(event.target); }, true);

  root.AdAttribution = { start: start, forget: forget, fill: fill, addTo: addTo };
})(window);
