// The quick log's one "when": carried into whichever of its forms is sent.
(function () {
  "use strict";

  document.querySelectorAll("section.quick").forEach(function (panel) {
    const when = panel.querySelector("[data-ql-when]");
    if (!when) {
      return;
    }
    panel.querySelectorAll("form").forEach(function (form) {
      // The feed form owns the field already, through its form attribute.
      if (when.form === form) {
        return;
      }
      form.addEventListener("submit", function () {
        let carried = form.querySelector("input[data-ql-carried]");
        if (!when.value) {
          if (carried) {
            carried.remove();
          }
          return;
        }
        if (!carried) {
          carried = document.createElement("input");
          carried.type = "hidden";
          carried.name = "when";
          carried.setAttribute("data-ql-carried", "");
          form.appendChild(carried);
        }
        carried.value = when.value;
      });
    });
  });
})();

// A food item belongs to one kind of food. Picking the item sets the kind, and
// picking another kind lets go of an item that is not of it, so the two never
// contradict each other when the form is sent.
(function () {
  "use strict";

  document.querySelectorAll("select[data-ql-feeder]").forEach(function (feeder) {
    const group = feeder.form && feeder.form.querySelector("select[data-ql-group]");
    if (!group) {
      return;
    }
    function kind() {
      const picked = feeder.selectedOptions[0];
      return picked ? picked.getAttribute("data-group") || "" : "";
    }
    feeder.addEventListener("change", function () {
      const wanted = kind();
      if (wanted && Array.from(group.options).some(function (one) { return one.value === wanted; })) {
        group.value = wanted;
      }
    });
    group.addEventListener("change", function () {
      if (kind() && kind() !== group.value) {
        feeder.value = "";
      }
    });
  });
})();
