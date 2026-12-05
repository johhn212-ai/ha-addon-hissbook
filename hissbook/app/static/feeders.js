// Feeder forms: what a volume comes to in pieces, and the other way round.
// Without this file the forms still work: the litre of each size is written in
// its option, and the server does the arithmetic when the form is sent.
(function () {
  "use strict";

  const locale = document.documentElement.lang || undefined;
  const pieces = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 });
  const litres = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 });

  function parse(raw) {
    const text = String(raw || "").trim().replace(/\s/g, "").replace(",", ".");
    if (text === "") {
      return null;
    }
    const value = Number(text);
    return Number.isFinite(value) && value >= 0 ? value : null;
  }

  function perLitre(select) {
    if (!select) {
      return null;
    }
    const option = select.options[select.selectedIndex];
    const raw = option ? option.getAttribute("data-per-litre") : null;
    const value = raw ? Number(raw) : NaN;
    return Number.isFinite(value) && value > 0 ? value : null;
  }

  function wire(form) {
    const block = form.querySelector("[data-litre-amount]");
    const input = form.querySelector("[data-litre-input]");
    const unit = form.querySelector("[data-litre-unit]");
    const output = form.querySelector("[data-litre-estimate]");
    const size = form.querySelector("[data-litre-size]");
    if (!block || !input || !unit || !output) {
      return;
    }

    function update() {
      const byLitre = unit.value === "l";
      input.step = byLitre ? "any" : "1";
      const litre = perLitre(size);
      const amount = parse(input.value);
      if (litre === null) {
        output.textContent = byLitre ? output.getAttribute("data-missing") || "" : "";
        return;
      }
      if (amount === null) {
        output.textContent = "";
        return;
      }
      if (byLitre) {
        const count = Math.round(amount * litre);
        output.textContent = (output.getAttribute("data-pieces-template") || "{count}")
          .replace("{count}", pieces.format(count));
      } else {
        const volume = amount / litre;
        output.textContent = (output.getAttribute("data-litres-template") || "{count}")
          .replace("{count}", litres.format(volume));
      }
    }

    input.addEventListener("input", update);
    unit.addEventListener("change", update);
    if (size) {
      size.addEventListener("change", update);
    }
    update();
  }

  document.querySelectorAll("[data-litre-form]").forEach(wire);
})();
