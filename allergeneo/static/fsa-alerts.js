// Dashboard widget: the latest Food Standards Agency allergy alerts, fetched
// by the browser straight from the FSA's public API (it allows any origin).
// Nothing is stored on the server. External text only ever goes in via
// textContent, and links must be https, so the feed can't inject markup.
(function () {
  "use strict";
  const API = "https://data.food.gov.uk/food-alerts/id?type=AA&_sort=-created&_limit=";
  const CACHE_KEY = "fsa-allergy-alerts";
  const CACHE_MS = 30 * 60 * 1000;

  function render(box, items) {
    const list = box.querySelector(".fsa-list");
    const status = box.querySelector(".fsa-status");
    list.replaceChildren();
    if (!items.length) { status.textContent = "No recent allergy alerts."; status.hidden = false; return; }
    status.hidden = true;
    for (const it of items) {
      const li = document.createElement("li");
      const title = document.createElement(it.url ? "a" : "span");
      title.textContent = it.title;
      if (it.url) { title.href = it.url; title.target = "_blank"; title.rel = "noopener noreferrer"; }
      const meta = document.createElement("div");
      meta.className = "muted";
      meta.textContent = [it.date, it.allergens.join(", ")].filter(Boolean).join(" · ");
      li.append(title, meta);
      list.append(li);
    }
  }

  function simplify(item) {
    const url = typeof item.alertURL === "string" && item.alertURL.startsWith("https://") ? item.alertURL : null;
    const allergens = [];
    for (const p of item.problem || []) {
      for (const a of p.allergen || []) if (a && a.label && !allergens.includes(a.label)) allergens.push(String(a.label));
    }
    let date = "";
    if (item.created) {
      const d = new Date(item.created);
      if (!isNaN(d)) date = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
    }
    return { title: String(item.title || item.notation || "Untitled alert"), url, date, allergens };
  }

  async function load(box) {
    const limit = parseInt(box.dataset.limit, 10) || 3;
    try {
      const cached = JSON.parse(sessionStorage.getItem(CACHE_KEY) || "null");
      if (cached && Date.now() - cached.at < CACHE_MS && cached.items.length >= limit) {
        render(box, cached.items.slice(0, limit));
        return;
      }
    } catch (e) { /* ignore a bad cache entry */ }
    try {
      const r = await fetch(API + limit, { headers: { Accept: "application/json" } });
      if (!r.ok) throw new Error(r.status);
      const data = await r.json();
      const items = (data.items || []).map(simplify);
      try { sessionStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), items })); } catch (e) { /* storage full or off */ }
      render(box, items);
    } catch (e) {
      const status = box.querySelector(".fsa-status");
      status.textContent = "Couldn't load alerts from the Food Standards Agency just now.";
      status.hidden = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".fsa-alerts").forEach(load);
  });
})();
