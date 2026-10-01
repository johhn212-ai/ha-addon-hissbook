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

  function appendRow() {
    const fragment = template.content.cloneNode(true);
    rows.appendChild(fragment);
    syncLines(rows.lastElementChild);
  }

  rows.querySelectorAll(".gene-row").forEach(syncLines);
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
