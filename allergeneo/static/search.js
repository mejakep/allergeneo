// The search box in the top bar: suggestions as you type, grouped by kind.
// Enter without picking a suggestion opens the full results page.
(function () {
  function setup(form) {
    const input = form.querySelector("input[name=q]");
    const list = form.querySelector(".search-list");
    let rows = [], active = -1, timer = null, seq = 0;

    function close() { list.hidden = true; active = -1; input.setAttribute("aria-expanded", "false"); }

    function render(groups) {
      list.textContent = "";
      rows = [];
      groups.forEach((g) => {
        const head = document.createElement("li");
        head.className = "search-kind";
        head.textContent = g.kind;
        list.appendChild(head);
        g.rows.forEach((r) => {
          const li = document.createElement("li");
          li.className = "search-row";
          li.setAttribute("role", "option");
          const a = document.createElement("a");
          a.href = r.url;
          a.textContent = r.label;
          if (r.hint) {
            const s = document.createElement("span");
            s.className = "combo-hint";
            s.textContent = r.hint;
            a.appendChild(s);
          }
          li.appendChild(a);
          li.addEventListener("mousedown", (e) => e.preventDefault());
          list.appendChild(li);
          rows.push(li);
        });
      });
      if (!rows.length) {
        const li = document.createElement("li");
        li.className = "combo-empty";
        li.textContent = "No matches. Press Enter to search everything.";
        list.appendChild(li);
      }
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }

    function highlight() { rows.forEach((r, i) => r.classList.toggle("active", i === active)); }

    input.addEventListener("input", () => {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) { close(); return; }
      timer = setTimeout(async () => {
        const mine = ++seq;
        try {
          const r = await fetch(form.action + "?format=json&q=" + encodeURIComponent(q), { headers: { Accept: "application/json" } });
          if (!r.ok || mine !== seq) return;
          active = -1;
          render(await r.json());
        } catch (e) { /* offline: Enter still searches */ }
      }, 150);
    });
    input.addEventListener("keydown", (e) => {
      if (list.hidden) return;
      if (e.key === "ArrowDown") { active = Math.min(active + 1, rows.length - 1); highlight(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(active - 1, -1); highlight(); e.preventDefault(); }
      else if (e.key === "Enter" && active >= 0) { e.preventDefault(); window.location = rows[active].querySelector("a").href; }
      else if (e.key === "Escape") { close(); }
    });
    input.addEventListener("blur", close);
  }
  document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("form.site-search").forEach(setup));
})();
