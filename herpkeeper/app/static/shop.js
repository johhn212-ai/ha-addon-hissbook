// The shop's sale form: what each line comes to and the whole order, as typed.
// The server works the totals out again; this only shows them while typing.
(function () {
  "use strict";

  const form = document.querySelector("[data-shop]");
  if (!form) {
    return;
  }
  const total = form.querySelector("[data-shop-total]");
  const money = new Intl.NumberFormat(document.documentElement.lang || undefined, {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });

  function number(raw) {
    const value = parseFloat(String(raw || "").replace(/\s/g, "").replace(",", "."));
    return Number.isFinite(value) ? value : null;
  }

  function update() {
    let sum = 0;
    let any = false;
    form.querySelectorAll("[data-shop-row]").forEach(function (row) {
      const count = number(row.querySelector("[data-shop-count]")?.value);
      const price = number(row.querySelector("[data-shop-price]")?.value);
      const cell = row.querySelector("[data-shop-line]");
      if (count && price !== null) {
        const line = count * price;
        sum += line;
        any = true;
        cell.textContent = money.format(line);
      } else {
        cell.textContent = "";
      }
    });
    if (total) {
      total.textContent = any ? money.format(sum) : "—";
    }
  }

  form.addEventListener("input", update);
  update();
})();
