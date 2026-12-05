// A plan's card: the confirmation dialogs, and the chips that stand for a choice.
// Every step still posts an ordinary form; this only opens the dialog that
// says what the step will do, and keeps the chips showing what is picked on
// browsers that cannot style a checked input's label by itself.
(function () {
  "use strict";

  function open(dialog) {
    if (typeof dialog.showModal === "function") {
      dialog.showModal();
      var first = dialog.querySelector("textarea, input:not([type=hidden]), select, button");
      if (first) { first.focus(); }
    } else {
      dialog.setAttribute("open", "");
    }
  }

  function shut(dialog) {
    if (typeof dialog.close === "function") { dialog.close(); } else { dialog.removeAttribute("open"); }
  }

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-dialog]");
    if (opener) {
      var dialog = document.getElementById(opener.getAttribute("data-dialog"));
      if (dialog) {
        event.preventDefault();
        open(dialog);
      }
      return;
    }
    var closer = event.target.closest("[data-dialog-close]");
    if (closer) {
      var parent = closer.closest("dialog");
      if (parent) { shut(parent); }
      return;
    }
    // A click on the dimmed backdrop closes the dialog, as Escape does.
    if (event.target.tagName === "DIALOG" && event.target.classList.contains("plan-dialog")) {
      var box = event.target.getBoundingClientRect();
      var inside = event.clientX >= box.left && event.clientX <= box.right &&
        event.clientY >= box.top && event.clientY <= box.bottom;
      if (!inside) { shut(event.target); }
    }
  });

  function sync(input) {
    var label = input.closest(".chip.toggle");
    if (input.type === "radio") {
      document.querySelectorAll('input[type=radio][name="' + input.name + '"]').forEach(function (other) {
        var chip = other.closest(".chip.toggle");
        if (chip) { chip.classList.toggle("on", other.checked); }
      });
    } else if (label) {
      label.classList.toggle("on", input.checked);
    }
    var target = input.getAttribute("data-toggles");
    if (target) {
      var field = document.getElementById(target);
      if (field) {
        field.hidden = !input.checked;
        field.querySelectorAll("input").forEach(function (inner) { inner.disabled = !input.checked; });
      }
    }
  }

  document.addEventListener("change", function (event) {
    if (event.target.matches(".chip.toggle input, input[data-toggles]")) { sync(event.target); }
  });

  document.querySelectorAll(".chip.toggle input, input[data-toggles]").forEach(sync);
})();
