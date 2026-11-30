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
