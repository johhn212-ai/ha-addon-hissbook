// Repeating gene rows on the animal form, without a framework.
(function () {
  "use strict";

  const rows = document.querySelector("[data-gene-rows]");
  const template = document.querySelector("[data-gene-template]");
  const addButton = document.querySelector("[data-add-gene]");
  if (!rows || !template || !addButton) {
    return;
  }

  // A line is only offered for a gene that has lines, and "verified" only for
  // a gene whose line matters. Without the script every control shows and the
  // server checks what was sent.
  function syncLines(row) {
    const geneSelect = row.querySelector("select[name=gene_id]");
    const lineCell = row.querySelector("[data-line-cell]");
    const verifiedCell = row.querySelector("[data-verified-cell]");
    if (!geneSelect || !lineCell || !verifiedCell) {
      return;
    }
    const geneId = geneSelect.value;
    const lineSelect = lineCell.querySelector("select");
    let any = false;
    lineSelect.querySelectorAll("optgroup").forEach(function (group) {
      const match = group.dataset.gene === geneId;
      group.hidden = !match;
      group.disabled = !match;
      any = any || match;
    });
    const chosen = lineSelect.selectedOptions[0];
    if (chosen && chosen.parentElement.disabled) {
      lineSelect.value = "";
    }
    lineCell.hidden = !any;
    const option = geneSelect.selectedOptions[0];
    verifiedCell.hidden = !(option && option.dataset.grouped === "1");
  }

  // The search over every name of a gene: its own, its abbreviation, its
  // lines and the names it is sold under. The server renders the
  // suggestions; this only asks for them and puts the one picked into the
  // row's selects, which are what the form sends.
  const suggestUrl = rows.dataset.suggestUrl;
  let serial = 0;

  function setupSearch(row) {
    const box = row.querySelector("[data-gene-search]");
    if (!box || !suggestUrl || box.dataset.ready === "1") {
      return;
    }
    const input = box.querySelector("[data-gene-query]");
    const list = box.querySelector("[data-gene-suggest]");
    if (!input || !list) {
      return;
    }
    box.dataset.ready = "1";
    box.hidden = false;
    serial += 1;
    list.id = "gene-suggest-" + serial;
    input.setAttribute("aria-controls", list.id);
    let timer = null;
    let controller = null;
    let asked = "";

    function options() {
      return Array.from(list.querySelectorAll("[role=option]"));
    }

    function close() {
      list.replaceChildren();
      asked = "";
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    }

    function ask() {
      const query = input.value.trim();
      if (query === asked) {
        return;
      }
      asked = query;
      if (controller) {
        controller.abort();
      }
      if (!query) {
        close();
        return;
      }
      controller = new AbortController();
      const url = new URL(suggestUrl, window.location.href);
      url.searchParams.set("q", query);
      fetch(url.toString(), {
        signal: controller.signal,
        credentials: "same-origin",
        headers: { Accept: "text/html" },
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("HTTP " + response.status);
          }
          return response.text();
        })
        .then(function (html) {
          if (input.value.trim() !== query) {
            return;
          }
          // A fragment of this add-on's own pages, escaped by its templates.
          const parsed = new DOMParser().parseFromString(html, "text/html");
          list.replaceChildren(...parsed.body.childNodes);
          options().forEach(function (option, index) {
            option.id = list.id + "-" + index;
          });
          input.setAttribute("aria-expanded", options().length ? "true" : "false");
        })
        .catch(function (error) {
          if (error.name !== "AbortError") {
            close();
          }
        });
    }

    function choose(option) {
      const geneSelect = row.querySelector("select[name=gene_id]");
      if (!geneSelect) {
        return;
      }
      geneSelect.value = option.dataset.gene;
      syncLines(row);
      const lineSelect = row.querySelector("select[name=line_id]");
      if (lineSelect && option.dataset.line) {
        lineSelect.value = option.dataset.line;
      }
      input.value = "";
      close();
      const zygosity = row.querySelector("select[name=zygosity]");
      if (zygosity) {
        zygosity.focus();
      }
    }

    function move(step) {
      const all = options();
      if (!all.length) {
        return;
      }
      let index = all.findIndex(function (option) {
        return option.getAttribute("aria-selected") === "true";
      });
      all.forEach(function (option) {
        option.setAttribute("aria-selected", "false");
      });
      index = index < 0 ? (step > 0 ? 0 : all.length - 1) : (index + step + all.length) % all.length;
      all[index].setAttribute("aria-selected", "true");
      input.setAttribute("aria-activedescendant", all[index].id);
      all[index].scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("input", function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(ask, 150);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        move(event.key === "ArrowDown" ? 1 : -1);
      } else if (event.key === "Enter") {
        // Enter here picks a gene; it never sends the whole form.
        event.preventDefault();
        const all = options();
        const picked =
          all.find(function (option) {
            return option.getAttribute("aria-selected") === "true";
          }) || (all.length === 1 ? all[0] : null);
        if (picked) {
          choose(picked);
        }
      } else if (event.key === "Escape") {
        close();
      }
    });
    input.addEventListener("blur", function () {
      window.setTimeout(close, 200);
    });
    // Pressing an option must not blur the field before the click lands.
    list.addEventListener("mousedown", function (event) {
      event.preventDefault();
    });
    list.addEventListener("click", function (event) {
      const option = event.target.closest("[role=option]");
      if (option) {
        choose(option);
      }
    });
  }

  function appendRow() {
    const fragment = template.content.cloneNode(true);
    rows.appendChild(fragment);
    syncLines(rows.lastElementChild);
    setupSearch(rows.lastElementChild);
  }

  rows.querySelectorAll(".gene-row").forEach(function (row) {
    syncLines(row);
    setupSearch(row);
  });
  rows.addEventListener("change", function (event) {
    if (event.target.matches("select[name=gene_id]")) {
      syncLines(event.target.closest(".gene-row"));
    }
  });

  addButton.addEventListener("click", appendRow);

  rows.addEventListener("click", function (event) {
    const button = event.target.closest("[data-remove-gene]");
    if (!button) {
      return;
    }
    const row = button.closest(".gene-row");
    if (row && rows.querySelectorAll(".gene-row").length > 1) {
      row.remove();
    } else if (row) {
      row.querySelectorAll("select, input").forEach(function (field) {
        field.value = field.name === "line_verified" ? "0" : "";
      });
      syncLines(row);
    }
  });

  const speciesSelect = document.querySelector("[data-species-select]");
  if (speciesSelect) {
    speciesSelect.addEventListener("change", function () {
      const url = new URL(window.location.href);
      url.searchParams.set("species_id", speciesSelect.value);
      window.location.assign(url.toString());
    });
  }
})();
