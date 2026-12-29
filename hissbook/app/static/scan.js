// Scanning a label from inside the panel.
//
// The Home Assistant app on an iPhone or an Android phone has a scanner of its
// own, and its frontend offers it over the "external bus". The panel is a page
// in an iframe on the same origin, so it can ask for that scanner: the app
// opens the camera full screen and hands back what it read. That needs neither
// https nor a camera permission for a web page, and a code never leaves the
// panel for the phone's browser.
//
// Everywhere else - Safari, an old app, this script not running - the button
// stays what it is in the markup: a file input that opens the camera for one
// photograph, which the server reads the code from.
(function () {
  "use strict";

  const inputs = document.querySelectorAll("input[data-scan]");
  if (!inputs.length) {
    return;
  }

  // Ends the scan under way, if there is one, and gives the bus back.
  let release = function () {};

  function scanner() {
    try {
      const top = window.top;
      if (top === window || top.location.origin !== window.location.origin) {
        return null;
      }
      const root = top.document.querySelector("home-assistant");
      const external = root && root.hass && root.hass.auth && root.hass.auth.external;
      if (!external || !external.config || !external.config.hasBarCodeScanner) {
        return null;
      }
      return typeof top.externalBus === "function" ? { top: top, external: external } : null;
    } catch (error) {
      // A frame from another origin may not even look at the window around it.
      return null;
    }
  }

  function start(app, input) {
    release();
    // The app answers by calling externalBus on the outer window. While a scan
    // is on, the answers about it are taken here; everything else, and every
    // answer after the scan, goes to Home Assistant as before.
    const before = app.top.externalBus;
    const receive = function (message) {
      const command = message && message.type === "command" ? message.command : "";
      if (command !== "bar_code/scan_result" && command !== "bar_code/aborted") {
        return before.apply(app.top, arguments);
      }
      release();
      app.external.fireMessage({ id: message.id, type: "result", success: true, result: null });
      const code = command === "bar_code/scan_result" && message.payload ? message.payload.rawValue : "";
      if (code) {
        app.external.fireMessage({ type: "bar_code/close" });
        window.location.assign(input.dataset.scan + "?code=" + encodeURIComponent(code));
      }
      return undefined;
    };
    release = function () {
      if (app.top.externalBus === receive) {
        app.top.externalBus = before;
      }
      release = function () {};
    };
    app.top.externalBus = receive;
    app.external.fireMessage({
      type: "bar_code/scan",
      payload: { title: input.dataset.title, description: input.dataset.hint },
    });
  }

  for (const input of inputs) {
    // A tap on the label arrives here as a click on the input inside it.
    input.addEventListener("click", function (event) {
      const app = scanner();
      if (!app) {
        return;
      }
      try {
        start(app, input);
        event.preventDefault();
      } catch (error) {
        // The app would not scan: the input opens the camera instead.
        release();
      }
    });
    input.addEventListener("change", function () {
      if (input.files && input.files.length) {
        input.closest("form").classList.add("is-reading");
        input.form.submit();
      }
    });
  }

  // A page that is left behind must not go on listening. Coming back to it
  // out of the browser's memory, the button is ready again.
  window.addEventListener("pagehide", function () {
    release();
  });
  window.addEventListener("pageshow", function () {
    for (const input of inputs) {
      input.value = "";
      input.closest("form").classList.remove("is-reading");
    }
  });
})();
