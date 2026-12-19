/*
 * Remembers which ad a visitor came from and fills hidden form fields with it.
 * No dependencies, no network calls, no cookies.
 *
 * NOTHING is read or saved until your consent tool calls AdAttribution.start().
 *
 * What it saves, in this browser only, under the localStorage key "ad_attribution":
 *   first, last          the first and latest visit that had a click ID or UTM tag
 *   first_click, click   the first and latest ad click: a visit that had a click ID
 * Facebook also adds an fbclid to ordinary, unpaid links. So an fbclid is ignored unless
 * utm_medium marks the visit as paid. The default marker is paid_social. To change it:
 *   AdAttribution.start({ paidMediums: ["paid_social", "my_marker"] })
 *
 * Each holds the time, the click IDs and the five UTM tags. Never the page address.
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
  var TOUCHES = ["first", "last", "first_click", "click"];
  var paidMediums = ["paid_social"];
  var started = false;
  var memory = {}; // what the form fields are filled from

  function read() {
    var saved;
    try { saved = JSON.parse(root.localStorage.getItem(KEY)); } catch (e) { /* blocked or damaged */ }
    var fresh = {};
    TOUCHES.forEach(function (name) {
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
      if (value && !/@|%40/.test(value)) touch[name] = value; // an email does not belong here
    });
    if (paidMediums.indexOf((touch.utm_medium || "").toLowerCase()) < 0) delete touch.fbclid;
    if (!Object.keys(touch).length) return null;
    touch.at = new Date().toISOString();
    return touch;
  }

  function same(names, a, b) {
    return names.every(function (name) { return a[name] === b[name]; });
  }

  function hasClickId(touch) {
    return CLICK_IDS.some(function (name) { return touch[name]; });
  }

  // True for a reload, or an old ad link opened again. Neither is a new click.
  function seenBefore(touch, data) {
    if (!hasClickId(touch)) return !!data.last && same(CLICK_IDS.concat(UTMS), data.last, touch);
    return TOUCHES.some(function (name) { return data[name] && same(CLICK_IDS, data[name], touch); });
  }

  function start(options) {
    started = true;
    if (options && options.paidMediums) {
      paidMediums = [].concat(options.paidMediums).map(function (name) { return String(name).trim().toLowerCase(); });
    }
    var data = read();
    if (!Object.keys(data).length) data = memory; // the browser blocks storage
    var touch = touchFromUrl();
    if (touch && !seenBefore(touch, data)) {
      // Replace a visit as a whole. Mixing two would credit an ad that never existed.
      data.last = touch;
      if (hasClickId(touch)) data.click = touch; // a later newsletter visit does not replace it
    }
    // Also steps in when the first one has expired: the oldest we still know.
    data.first = data.first || data.first_click || data.click || data.last;
    data.first_click = data.first_click || data.click;
    memory = data;
    if (data.last || data.click) {
      try { root.localStorage.setItem(KEY, JSON.stringify(data)); } catch (e) { /* this page only */ }
    }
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

  function clear() {
    memory = {};
    fill();
    started = false;
  }

  function forget() {
    clear();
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

  // Consent was withdrawn, or the browser data cleared, in another tab.
  root.addEventListener("storage", function (event) {
    if (event.key === null || (event.key === KEY && event.newValue === null)) clear();
  });

  root.AdAttribution = { start: start, forget: forget, fill: fill, addTo: addTo };
})(window);
