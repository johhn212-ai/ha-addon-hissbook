// The parts of an animal's card: switched in place, without a round trip.
//
// Every part is in the page already and every tab is an ordinary link the
// server understands, so without this script the card works the same, only
// slower. An address with a fragment - "#sale" from the shop, "#cases" after
// a form - opens the part the fragment is in.
(function () {
  "use strict";

  const nav = document.querySelector("[data-card-tabs]");
  if (!nav) {
    return;
  }
  const links = Array.from(nav.querySelectorAll("a[data-tab]"));
  const parts = Array.from(document.querySelectorAll("[data-part]"));

  function open(name) {
    if (!parts.some(function (part) { return part.dataset.part === name; })) {
      return false;
    }
    parts.forEach(function (part) {
      part.hidden = part.dataset.part !== name;
    });
    links.forEach(function (link) {
      if (link.dataset.tab === name) {
        link.setAttribute("aria-current", "page");
        // Only sideways: the page itself stays where the thumb left it.
        nav.scrollLeft = link.offsetLeft - (nav.clientWidth - link.offsetWidth) / 2;
      } else {
        link.removeAttribute("aria-current");
      }
    });
    return true;
  }

  function current() {
    const link = links.find(function (one) { return one.hasAttribute("aria-current"); });
    return link ? link.dataset.tab : "overview";
  }

  // The answer to a form belongs to the part it was sent from. Leaving that
  // part leaves its "?logged=…" behind too, or a reload would bring it back.
  links.forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.button) {
        return;
      }
      if (open(link.dataset.tab)) {
        event.preventDefault();
        history.replaceState(null, "", "?tab=" + link.dataset.tab);
      }
    });
  });

  function follow() {
    const id = decodeURIComponent(location.hash.slice(1));
    const target = id && document.getElementById(id);
    const part = target && target.closest("[data-part]");
    if (part && part.hidden && open(part.dataset.part)) {
      target.scrollIntoView();
    }
  }

  open(current());
  follow();
  window.addEventListener("hashchange", follow);
})();
