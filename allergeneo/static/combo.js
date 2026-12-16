// Search-select ("combo") fields.
//
// <div class="combo" data-source="stock-options" data-add-label="Add new supplier">
//   <input type="hidden" name="supplier_id" value="3">
//   <input type="text" class="combo-input" value="Harbour Bakery" placeholder="Search">
// </div>
// <script type="application/json" id="stock-options">[{"id": 1, "label": "Bun", "hint": "Bakery"}]</script>
//
// Events dispatched on the .combo element:
//   combo:change  detail {id, label}   after an option is picked or cleared
//   combo:add     detail {text}        when the "add new" row is picked
(function () {
  const sources = {};

  function options(combo) {
    const id = combo.dataset.source;
    if (!sources[id]) sources[id] = JSON.parse(document.getElementById(id).textContent);
    return sources[id];
  }

  function setup(combo) {
    if (combo.dataset.ready) return;
    combo.dataset.ready = "1";
    const hidden = combo.querySelector('input[type="hidden"]');
    const input = combo.querySelector(".combo-input");
    const list = document.createElement("ul");
    list.className = "combo-list";
    list.hidden = true;
    combo.appendChild(list);
    let active = -1;
    let rows = [];

    function labelFor(id) {
      const o = options(combo).find((o) => String(o.id) === String(id));
      return o ? o.label : "";
    }

    function render() {
      const q = input.value.trim().toLowerCase();
      const matches = options(combo)
        .filter((o) => !q || o.label.toLowerCase().includes(q) || (o.hint || "").toLowerCase().includes(q))
        .slice(0, 60);
      rows = matches.map((o) => ({ kind: "option", o }));
      if (combo.dataset.addLabel) rows.push({ kind: "add" });
      list.innerHTML = "";
      rows.forEach((r, i) => {
        const li = document.createElement("li");
        if (r.kind === "add") {
          li.className = "combo-add";
          li.textContent = input.value.trim() ? `${combo.dataset.addLabel}: \u201c${input.value.trim()}\u201d` : combo.dataset.addLabel;
        } else {
          li.textContent = r.o.label;
          if (r.o.hint) {
            const s = document.createElement("span");
            s.className = "combo-hint";
            s.textContent = r.o.hint;
            li.appendChild(s);
          }
        }
        if (i === active) li.classList.add("active");
        li.addEventListener("mousedown", (e) => { e.preventDefault(); pick(i); });
        list.appendChild(li);
      });
      if (!matches.length && !combo.dataset.addLabel) {
        const li = document.createElement("li");
        li.className = "combo-empty";
        li.textContent = "No matches";
        list.appendChild(li);
      }
      list.hidden = false;
    }

    function pick(i) {
      const r = rows[i];
      if (!r) return;
      list.hidden = true;
      if (r.kind === "add") {
        combo.dispatchEvent(new CustomEvent("combo:add", { bubbles: true, detail: { text: input.value.trim() } }));
        return;
      }
      set(r.o.id, r.o.label);
    }

    function set(id, label) {
      hidden.value = id ?? "";
      input.value = label ?? "";
      combo.classList.toggle("empty", !hidden.value);
      combo.dispatchEvent(new CustomEvent("combo:change", { bubbles: true, detail: { id: hidden.value, label: input.value } }));
    }
    combo.comboSet = set;
    combo.comboRefresh = () => { input.value = labelFor(hidden.value); };

    input.addEventListener("focus", () => { active = -1; render(); input.select(); });
    input.addEventListener("input", () => { active = 0; render(); });
    input.addEventListener("keydown", (e) => {
      if (list.hidden && (e.key === "ArrowDown" || e.key === "ArrowUp")) render();
      if (e.key === "ArrowDown") { active = Math.min(active + 1, rows.length - 1); render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); render(); e.preventDefault(); }
      else if (e.key === "Enter") { if (!list.hidden && active >= 0) { pick(active); e.preventDefault(); } }
      else if (e.key === "Escape") { list.hidden = true; }
    });
    input.addEventListener("blur", () => {
      list.hidden = true;
      if (!input.value.trim()) { if (hidden.value) set("", ""); }
      else input.value = labelFor(hidden.value);
    });
    combo.classList.toggle("empty", !hidden.value);
  }

  window.Combo = {
    setup,
    setupAll(root) { (root || document).querySelectorAll(".combo").forEach(setup); },
    addOption(sourceId, option) {
      const el = document.getElementById(sourceId);
      if (!sources[sourceId]) sources[sourceId] = JSON.parse(el.textContent);
      sources[sourceId].push(option);
      sources[sourceId].sort((a, b) => a.label.localeCompare(b.label));
    },
  };
  document.addEventListener("DOMContentLoaded", () => window.Combo.setupAll());
})();
