// Repeating gene rows on the animal form, without a framework.
(function () {
  "use strict";

  const rows = document.querySelector("[data-gene-rows]");
  const template = document.querySelector("[data-gene-template]");
  const addButton = document.querySelector("[data-add-gene]");
  if (!rows || !template || !addButton) {
    return;
  }

  function appendRow() {
    const fragment = template.content.cloneNode(true);
    rows.appendChild(fragment);
  }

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
        field.value = "";
      });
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
