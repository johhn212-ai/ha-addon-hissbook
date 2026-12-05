// The Back button in the top bar.
//
// Where the keeper came from, when that was another page of the panel: the
// browser's own back, so the page comes back as it was left, scrolled where it
// was. When the page before was this same page - a feed just written and the
// card shown again, another tab of the history - stepping back would only go
// round in a circle, so the button goes up instead: to the last link of the
// crumb above the heading, the card an animal's history belongs to, the list
// a card belongs to. With neither, the button stays hidden.
(function () {
  "use strict";

  const link = document.querySelector("a[data-back]");
  if (!link) {
    return;
  }

  const crumbs = document.querySelectorAll("main .crumb a[href]");
  const parent = crumbs.length ? crumbs[crumbs.length - 1].getAttribute("href") : null;

  let from = null;
  try {
    if (document.referrer) {
      const previous = new URL(document.referrer);
      if (previous.origin === window.location.origin && previous.pathname !== window.location.pathname) {
        from = previous;
      }
    }
  } catch (error) {
    from = null;
  }

  if (!parent && !from) {
    return;
  }
  link.setAttribute("href", from ? from.pathname + from.search : parent);
  link.hidden = false;

  link.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0) {
      return;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    if (from && window.history.length > 1) {
      event.preventDefault();
      window.history.back();
    }
  });
})();
