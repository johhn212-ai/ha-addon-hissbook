// The way back to Home Assistant's dashboard, without reloading Home Assistant.
//
// The panel is a page in an iframe of the Home Assistant frontend, on the same
// origin (ingress). Home Assistant moves between its own pages by pushing the
// address into the history and announcing it with a "location-changed" event;
// doing the same from here switches to the dashboard at once. Without the
// script, or when the frame cannot reach the window around it, the link's own
// target="_top" loads the dashboard the ordinary way.
(function () {
  "use strict";

  function frontend() {
    try {
      const top = window.top;
      if (top === window || top.location.origin !== window.location.origin) {
        return null;
      }
      return top;
    } catch (error) {
      // A frame from another origin may not even read the address around it.
      return null;
    }
  }

  document.addEventListener("click", function (event) {
    const link = event.target instanceof Element ? event.target.closest("a[data-ha-home]") : null;
    if (!link || event.defaultPrevented || event.button !== 0) {
      return;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    const top = frontend();
    if (!top) {
      return;
    }
    const target = link.getAttribute("href") || "/";
    try {
      top.history.pushState(null, "", target);
      top.dispatchEvent(new top.CustomEvent("location-changed", { detail: { replace: false } }));
      event.preventDefault();
    } catch (error) {
      // Leave it to the link: target="_top" still gets there.
    }
  });
})();
