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

  // ---- Photo reading, entirely in the browser -------------------------
  //
  // 1. Open the photo (HEIC too, with libheif where the browser can't).
  // 2. Optionally drag a box around the ingredients, which keeps out
  //    headings, other columns and packaging.
  // 3. Find which way up the text is: a quick low-resolution read at each
  //    quarter turn, scored by how many clear words it finds.
  // 4. Read it properly: greyscale, more contrast, about 3000 pixels, with
  //    Tesseract straightening small tilts.

  const scripts = {};
  function loadScript(src) {
    scripts[src] = scripts[src] || new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => { delete scripts[src]; reject(new Error("Could not load the photo reader. Check your connection.")); };
      document.head.append(s);
    });
    return scripts[src];
  }

  const isHeic = (file) => /image\/hei[cf]/i.test(file.type) || /\.hei[cf]$/i.test(file.name);

  function imageToCanvas(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = img.naturalWidth;
        c.height = img.naturalHeight;
        c.getContext("2d").drawImage(img, 0, 0);
        resolve(c);
      };
      img.onerror = reject;
      img.src = src;
    });
  }

  async function heicToCanvas(file, base) {
    await loadScript(base + "heif/libheif-bundle.js");
    // The bundle's global is a factory that sets up the WebAssembly module.
    let lib = libheif();
    if (!lib.HeifDecoder && typeof lib.then === "function") lib = await new Promise((ok) => lib.then((m) => ok(m)));
    const decoder = new lib.HeifDecoder();
    const images = decoder.decode(new Uint8Array(await file.arrayBuffer()));
    if (!images.length) throw new Error("Could not open that HEIC photo.");
    const image = images[0];
    const c = document.createElement("canvas");
    c.width = image.get_width();
    c.height = image.get_height();
    const ctx = c.getContext("2d");
    const pixels = ctx.createImageData(c.width, c.height);
    await new Promise((resolve, reject) => image.display(pixels, (d) => (d ? resolve() : reject(new Error("Could not open that HEIC photo.")))));
    ctx.putImageData(pixels, 0, 0);
    images.forEach((i) => i.free && i.free());
    return c;
  }

  async function openPhoto(file, base) {
    const url = URL.createObjectURL(file);
    try {
      // Browsers apply the photo's own rotation (EXIF) when drawing it.
      return await imageToCanvas(url);
    } catch (e) {
      if (isHeic(file)) return heicToCanvas(file, base);
      throw new Error("That file isn't a picture the browser can open.");
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  // Draw part of `src` (a crop rectangle, or all of it), turned `turn`
  // degrees clockwise and scaled so its longest side is `size`.
  function prepare(src, crop, turn, size, enhance) {
    const r = crop || { x: 0, y: 0, w: src.width, h: src.height };
    const scale = Math.min(size / Math.max(r.w, r.h), 3);
    const w = Math.round(r.w * scale), h = Math.round(r.h * scale);
    const c = document.createElement("canvas");
    const sideways = turn % 180 !== 0;
    c.width = sideways ? h : w;
    c.height = sideways ? w : h;
    const ctx = c.getContext("2d");
    if (enhance) ctx.filter = "grayscale(1) contrast(1.5)";
    ctx.translate(c.width / 2, c.height / 2);
    ctx.rotate((turn * Math.PI) / 180);
    ctx.drawImage(src, r.x, r.y, r.w, r.h, -w / 2, -h / 2, w, h);
    return c;
  }

  const lines = (data) => (data.blocks || []).flatMap((b) => b.paragraphs.flatMap((p) => p.lines));

  // Letters in words Tesseract is sure of: high for text the right way up, near zero otherwise.
  function clarity(data) {
    let score = 0;
    lines(data).forEach((l) => l.words.forEach((w) => {
      if (w.confidence > 80 && /^[A-Za-z][a-z]{2,}[,.):;]*$/.test(w.text)) score += w.text.length;
    }));
    return score;
  }

  // Text from the read, without specks read as stray symbols ("~", "=", "|").
  function cleanText(data) {
    return lines(data)
      .map((l) => l.words.map((w) => w.text).filter((t) => /[A-Za-z0-9()%]/.test(t)).join(" "))
      .filter(Boolean)
      .join("\n");
  }

  let workerPromise = null;
  const progress = { fn: null };  // the worker's logger calls this while reading
  function getWorker(base) {
    workerPromise = workerPromise || (async () => {
      await loadScript(base + "tesseract.min.js");
      return Tesseract.createWorker("eng", 1, {
        workerPath: base + "worker.min.js",
        corePath: base + "core/",
        langPath: base + "lang",
        logger: (m) => progress.fn && progress.fn(m),
      });
    })();
    workerPromise.catch(() => { workerPromise = null; });
    return workerPromise;
  }

  async function readPhoto(src, crop, base, say) {
    say("Loading the photo reader\u2026");
    const worker = await getWorker(base);
    const output = { text: true, blocks: true };
    let best = { turn: 0, score: -1 };
    for (const turn of [0, 90, 270, 180]) {
      say("Finding which way up the text is\u2026");
      const { data } = await worker.recognize(prepare(src, crop, turn, 1000, true), {}, output);
      const score = clarity(data);
      if (score > best.score) best = { turn, score };
      if (turn === 0 && score >= 150) break;
    }
    progress.fn = (m) => {
      if (m.status === "recognizing text") say("Reading the photo\u2026 " + Math.round(m.progress * 100) + "%");
    };
    try {
      const { data } = await worker.recognize(prepare(src, crop, best.turn, 3000, true), { rotateAuto: true }, output);
      return cleanText(data);
    } finally {
      progress.fn = null;
    }
  }

  // A dialog to drag a box around the ingredients. Resolves with a crop
  // rectangle in photo pixels, null for the whole photo, or undefined if cancelled.
  function chooseArea(src) {
    return new Promise((resolve) => {
      const view = el("canvas", { class: "crop-canvas", "aria-label": "The photo. Drag across the ingredients list." });
      const readPart = el("button", { type: "button", class: "primary" }, "Read selected area");
      const readAll = el("button", { type: "button", class: "secondary" }, "Read whole photo");
      const cancel = el("button", { type: "button", class: "link-button" }, "Cancel");
      readPart.disabled = true;
      const dialog = el("dialog", { class: "photo-crop" },
        el("h2", {}, "Which part is the ingredients list?"),
        el("p", { class: "hint" }, "Drag a box around the ingredients (and any allergy advice or \u201cmay contain\u201d) to leave out everything else. Or read the whole photo."),
        view,
        el("div", { class: "crop-actions" }, readPart, readAll, cancel));
      document.body.append(dialog);

      const maxW = Math.min(window.innerWidth - 48, 900), maxH = window.innerHeight * 0.6;
      const k = Math.min(maxW / src.width, maxH / src.height, 1);
      view.width = Math.round(src.width * k);
      view.height = Math.round(src.height * k);
      const ctx = view.getContext("2d");
      let sel = null, startPt = null;
      function draw() {
        ctx.clearRect(0, 0, view.width, view.height);
        ctx.drawImage(src, 0, 0, view.width, view.height);
        if (!sel) return;
        ctx.fillStyle = "rgba(0,0,0,0.45)";
        ctx.fillRect(0, 0, view.width, view.height);
        ctx.drawImage(src, sel.x / k, sel.y / k, sel.w / k, sel.h / k, sel.x, sel.y, sel.w, sel.h);
        ctx.strokeStyle = "#ffc94d";
        ctx.lineWidth = 2;
        ctx.strokeRect(sel.x, sel.y, sel.w, sel.h);
      }
      const point = (e) => {
        const r = view.getBoundingClientRect();
        return { x: Math.max(0, Math.min(view.width, (e.clientX - r.left) * (view.width / r.width))),
                 y: Math.max(0, Math.min(view.height, (e.clientY - r.top) * (view.height / r.height))) };
      };
      view.addEventListener("pointerdown", (e) => { startPt = point(e); view.setPointerCapture(e.pointerId); });
      view.addEventListener("pointermove", (e) => {
        if (!startPt) return;
        const p = point(e);
        sel = { x: Math.min(startPt.x, p.x), y: Math.min(startPt.y, p.y), w: Math.abs(p.x - startPt.x), h: Math.abs(p.y - startPt.y) };
        draw();
      });
      view.addEventListener("pointerup", () => {
        startPt = null;
        if (sel && (sel.w < 12 || sel.h < 12)) { sel = null; draw(); }
        readPart.disabled = !sel;
      });
      const finish = (value) => { dialog.close(); dialog.remove(); resolve(value); };
      readPart.addEventListener("click", () => finish({ x: sel.x / k, y: sel.y / k, w: sel.w / k, h: sel.h / k }));
      readAll.addEventListener("click", () => finish(null));
      cancel.addEventListener("click", () => finish(undefined));
      dialog.addEventListener("cancel", (e) => { e.preventDefault(); finish(undefined); });
      draw();
      dialog.showModal();
    });
  }

  function addPhoto(box, anchor, note, read, apply) {
    const base = new URL(box.dataset.ocr, location.href).href;
    const input = el("input", { type: "file", accept: "image/*,.heic,.heif", hidden: "" });
    const button = el("button", { type: "button", class: "secondary" }, "Read a photo of the label");
    const status = el("span", { class: "muted", "aria-live": "polite" });
    const row = el("div", { class: "photo-row" }, button, " ", status, input);
    anchor.after(row);
    button.addEventListener("click", () => input.click());
    input.addEventListener("change", async () => {
      const file = input.files[0];
      input.value = "";
      if (!file) return;
      const original = box.value;
      button.disabled = true;
      const say = (t) => { status.textContent = t; };
      try {
        say("Opening the photo\u2026");
        getWorker(base).catch(() => {});  // start loading the reader while the user chooses an area
        const src = await openPhoto(file, base);
        say("");
        const crop = await chooseArea(src);
        if (crop === undefined) return;
        if (box.value.trim() && !confirm("Replace the ingredients in the box with what's read from the photo?")) return;
        const text = await readPhoto(src, crop, base, say);
        if (!text.trim()) throw new Error("No text found in the photo. Try a closer, sharper, straight-on photo.");
        const shown = await new Promise((resolve) => prepare(src, crop, 0, 1200, false).toBlob(resolve, "image/jpeg", 0.85));
        apply(await read(text), original, URL.createObjectURL(shown));
        say("");
      } catch (e) {
        say(e.message || "Could not read the photo.");
      } finally {
        button.disabled = false;
      }
    });
  }

  document.querySelectorAll("textarea[data-label-reader]").forEach(setup);
})();
