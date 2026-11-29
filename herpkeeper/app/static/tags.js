// Labels for Home Assistant tags: copy the tag id, and write an NFC sticker
// straight from the page where the browser can (Chrome on Android).
(() => {
  for (const button of document.querySelectorAll("[data-copy]")) {
    button.addEventListener("click", () => {
      navigator.clipboard?.writeText(button.dataset.copy).then(() => { button.textContent = "\u2713"; }).catch(() => {});
    });
  }
  if (!("NDEFReader" in window)) return;
  for (const button of document.querySelectorAll(".nfc-write")) {
    button.hidden = false;
    button.addEventListener("click", async () => {
      try {
        await new NDEFReader().write({ records: [{ recordType: "url", data: button.dataset.url }] });
        button.textContent = "\u2713 NFC";
      } catch (error) {
        button.textContent = "\u2717 " + error.name;
      }
    });
  }
})();
