// Smarter ingredients box: tidies pasted label text and reads photos.
//
// Markup: a textarea with data-label-reader="<url of stock.read_label_text>",
// optionally data-may-contain="<selector of an element holding the
// may_contain checkboxes>" and data-ocr="<base url of the Tesseract files>".
//
// After a paste (or a photo is read) the server finds the ingredients list,
// any "may contain" warning and any allergy advice. The box is set to just
// the ingredients, may-contain boxes are ticked (never unticked), and a note
// under the box says what happened, with Undo. Nothing is saved until the
// form is.
(function () {
  const csrf = () => document.querySelector('meta[name="csrf-token"]').content;
  const names = (list) => list.map((a) => a.name).join(", ");

  function el(tag, attrs, ...children) {
    const e = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (k === "class") e.className = v; else e.setAttribute(k, v);
    });
    children.flat().forEach((c) => e.append(c));
    return e;
  }

  function setup(box) {
    const url = box.dataset.labelReader;
    const mayRoot = box.dataset.mayContain ? document.querySelector(box.dataset.mayContain) : null;
    const note = el("div", { class: "label-note", "aria-live": "polite" });
    note.hidden = true;
    const anchor = box.closest("label") || box;
    anchor.after(note);
    let undo = null;

    function setText(value) {
      box.value = value;
      box.dispatchEvent(new Event("input", { bubbles: true }));
    }

    function tick(ids) {
      const ticked = [];
      if (!mayRoot) return ticked;
      ids.forEach((id) => {
        const cb = mayRoot.querySelector(`input[name="may_contain"][value="${id}"]`);
        if (cb && !cb.checked) { cb.checked = true; ticked.push(cb); }
      });
      if (ticked.length && mayRoot.tagName === "DETAILS") mayRoot.open = true;
      return ticked;
    }

    function show(parts) {
      note.replaceChildren(...parts);
      note.hidden = !parts.length;
    }

    async function read(text) {
      const r = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
        body: JSON.stringify({ text }),
      });
      if (!r.ok) throw new Error("Could not read the label text.");
      return r.json();
    }

    // Apply a reading. `original` is what to put back on Undo; `photo` is
    // an image URL when the text came from a photo.
    function apply(out, original, photo) {
      const something = out.changed || out.may_contain.length || out.declared.length || photo;
      if (!something) { show([]); return; }
      if (out.changed || photo) setText(out.ingredients);
      const ticked = tick(out.may_contain.map((a) => a.id));
      const parts = [];

      if (photo) {
        parts.push(el("div", { class: "label-photo" },
          el("a", { href: photo, target: "_blank" }, el("img", { src: photo, alt: "The photo that was read" })),
          el("p", { class: "warning" }, "Read from the photo. Check every word against the label before saving: "
            + "photo reading makes mistakes, especially with small, shiny or curved print.")));
      }
      if (out.changed && !photo) parts.push(el("p", {}, "Kept just the ingredients list from what you pasted."));
      if (out.changed && out.removed) {
        parts.push(el("details", {}, el("summary", {}, "Text left out"), el("p", { class: "muted" }, out.removed)));
      }
      if (out.joined.length) {
        parts.push(el("p", {}, "Joined words split over two lines: " + out.joined.join(", ") + ". Check they're right."));
      }
      if (out.may_contain.length) {
        const where = mayRoot ? "Ticked may contain: " : "The label says it may contain: ";
        parts.push(el("p", {}, where + names(out.may_contain) + " (\u201c" + out.may_contain_text + "\u201d)."));
      } else if (out.may_contain_text) {
        parts.push(el("p", {}, "Found \u201c" + out.may_contain_text + "\u201d but no allergen in it. Tick may contain yourself if needed."));
      }
      if (out.missing.length) {
        parts.push(el("p", { class: "warning" }, "The label's allergy advice lists " + names(out.missing)
          + ", but no ingredient here mentions it. Check the ingredients are complete and tag it by hand if needed."));
      }
      if (out.unlisted.length) {
        parts.push(el("p", {}, names(out.unlisted) + " is in the ingredients but not in the label's allergy advice. Worth a second look."));
      }
      if (out.declared.length && !out.missing.length && !out.unlisted.length) {
        parts.push(el("p", { class: "ok" }, "The label's allergy advice (" + names(out.declared) + ") matches the ingredients."));
      }
      const undoButton = el("button", { type: "button", class: "link-button" }, photo ? "Clear" : "Undo");
      undo = () => {
        setText(original);
        ticked.forEach((cb) => { cb.checked = false; });
        show([]);
      };
      undoButton.addEventListener("click", undo);
      parts.push(el("p", {}, undoButton));
      show(parts);
    }

    box.addEventListener("paste", () => {
      const before = box.value;
      // Let the paste land, then read the whole box.
      setTimeout(async () => {
        const text = box.value;
        if (!text.trim() || text === before) return;
        try { apply(await read(text), before); } catch (e) { /* leave the paste as it is */ }
      }, 0);
    });

    if (box.dataset.ocr) addPhoto(box, anchor, note, read, apply);
  }

  // Photo reading with Tesseract.js, entirely in the browser.
  let tesseractLoaded = null;
  function loadTesseract(base) {
    tesseractLoaded = tesseractLoaded || new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = base + "tesseract.min.js";
      s.onload = resolve;
      s.onerror = () => reject(new Error("Could not load the photo reader."));
      document.head.append(s);
    });
    return tesseractLoaded;
  }

  // Phone photos are huge; about 2000 pixels across reads just as well and much faster.
  function shrink(file) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const scale = Math.min(1, 2000 / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * scale);
        c.height = Math.round(img.height * scale);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        resolve(c);
      };
      img.onerror = () => reject(new Error("That file isn't a picture the browser can open."));
      img.src = URL.createObjectURL(file);
    });
  }

  function addPhoto(box, anchor, note, read, apply) {
    const base = new URL(box.dataset.ocr, location.href).href;
    const input = el("input", { type: "file", accept: "image/*", hidden: "" });
    const button = el("button", { type: "button", class: "secondary" }, "Read a photo of the label");
    const status = el("span", { class: "muted", "aria-live": "polite" });
    const row = el("div", { class: "photo-row" }, button, " ", status, input);
    anchor.after(row);
    button.addEventListener("click", () => input.click());
    input.addEventListener("change", async () => {
      const file = input.files[0];
      input.value = "";
      if (!file) return;
      if (box.value.trim() && !confirm("Replace the ingredients in the box with what's read from the photo?")) return;
      const original = box.value;
      button.disabled = true;
      status.textContent = "Loading the photo reader\u2026";
      try {
        const [canvas] = await Promise.all([shrink(file), loadTesseract(base)]);
        const worker = await Tesseract.createWorker("eng", 1, {
          workerPath: base + "worker.min.js",
          corePath: base + "core/",
          langPath: base + "lang",
          logger: (m) => {
            if (m.status === "recognizing text") status.textContent = "Reading the photo\u2026 " + Math.round(m.progress * 100) + "%";
          },
        });
        const { data } = await worker.recognize(canvas);
        await worker.terminate();
        if (!data.text.trim()) throw new Error("No text found in the photo. Try a closer, sharper, straight-on photo.");
        apply(await read(data.text), original, URL.createObjectURL(file));
        status.textContent = "";
      } catch (e) {
        status.textContent = e.message || "Could not read the photo.";
      } finally {
        button.disabled = false;
      }
    });
  }

  document.querySelectorAll("textarea[data-label-reader]").forEach(setup);
})();
