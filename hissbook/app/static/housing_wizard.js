// The housing guide: a drawing that follows the figures, and level rows that
// can be added and removed. Without this file the page still works: the rack
// fields stay visible, a spare row is always offered and "Redraw" redraws.
(function () {
  "use strict";

  const form = document.querySelector("[data-wizard]");
  if (!form) {
    return;
  }
  form.classList.add("js");

  const target = form.querySelector("[data-wizard-preview]");
  const url = form.getAttribute("data-preview-url");
  const meta = document.querySelector('meta[name="csrf-token"]');
  const token = meta ? meta.getAttribute("content") : "";
  const rows = form.querySelector("[data-level-rows]");
  const template = document.querySelector("[data-level-template]");
  const addButton = form.querySelector("[data-add-level]");

  let timer = null;
  let pending = null;

  function redraw() {
    if (!target || !url) {
      return;
    }
    if (pending) {
      pending.abort();
    }
    pending = new AbortController();
    const body = new URLSearchParams(new FormData(form));
    body.delete("action");
    fetch(url, {
      method: "POST",
      body: body,
      credentials: "same-origin",
      headers: { "X-CSRF-Token": token },
      signal: pending.signal,
    })
      .then(function (response) {
        if (!response.ok) {
          throw new Error(String(response.status));
        }
        return response.text();
      })
      .then(function (html) {
        target.innerHTML = html;
      })
      .catch(function () {
        // A lost request leaves the last drawing standing; the Redraw
        // button still asks the server the ordinary way.
      });
  }

  function soon() {
    window.clearTimeout(timer);
    timer = window.setTimeout(redraw, 350);
  }

  function markRack(row) {
    const kind = row.querySelector('[name="level_kind"]');
    row.classList.toggle("is-rack", Boolean(kind) && kind.value === "rack");
  }

  function renumber() {
    if (!rows) {
      return;
    }
    rows.querySelectorAll("[data-level-number]").forEach(function (cell, index) {
      cell.textContent = String(index + 1);
    });
  }

  function markChoices() {
    form.querySelectorAll(".choice .chip.toggle").forEach(function (chip) {
      const input = chip.querySelector("input");
      chip.classList.toggle("on", Boolean(input) && input.checked);
    });
  }

  form.addEventListener("input", soon);
  form.addEventListener("change", function (event) {
    const row = event.target.closest("[data-level-row]");
    if (row) {
      markRack(row);
    }
    markChoices();
    soon();
  });

  if (rows) {
    rows.querySelectorAll("[data-level-row]").forEach(markRack);
    rows.querySelectorAll("[data-remove-level]").forEach(function (button) {
      button.hidden = false;
    });
    rows.addEventListener("click", function (event) {
      const button = event.target.closest("[data-remove-level]");
      if (!button) {
        return;
      }
      const row = button.closest("[data-level-row]");
      if (!row) {
        return;
      }
      if (rows.querySelectorAll("[data-level-row]").length > 1) {
        row.remove();
      } else {
        row.querySelectorAll("input").forEach(function (field) {
          field.value = "";
        });
      }
      renumber();
      soon();
    });
  }

  if (addButton && template && rows) {
    addButton.hidden = false;
    addButton.addEventListener("click", function () {
      rows.appendChild(template.content.cloneNode(true));
      const row = rows.lastElementChild;
      row.querySelectorAll("[data-remove-level]").forEach(function (button) {
        button.hidden = false;
      });
      markRack(row);
      renumber();
      const first = row.querySelector('[name="level_height_mm"]');
      if (first) {
        first.focus();
      }
    });
  }

  // A second press of Create while the first is on its way would ask for the
  // same names again and come back refused, hiding that the first succeeded.
  form.addEventListener("submit", function (event) {
    const button = event.submitter;
    if (button && button.value === "create") {
      window.setTimeout(function () {
        button.disabled = true;
      }, 0);
    }
  });

  renumber();
})();
