// Shows the section that the address says, such as #orders/e071.
"use strict";

const SECTIONS = {
  overview: ["Overview", overview],
  orders: ["Orders", orders],
  results: ["Results", results],
  errors: ["Errors", errors],
  costs: ["Costs", costs],
  reliability: ["Reliability", reliability],
  audit: ["Audit log", audit],
};

function show(name, detail, { keepScroll = false, keepFocus = false } = {}) {
  const main = document.getElementById("content");
  const focused = keepFocus && document.activeElement;
  const where = focused && [...main.querySelectorAll("input, select, button")].indexOf(focused);
  const cursor = focused?.type === "search" ? focused.selectionStart : null;
  const scroll = scrollY;
  tip.hide();
  main.replaceChildren(...SECTIONS[name][1](detail).filter(Boolean));
  document.title = `${SECTIONS[name][0]}, COD Exception Lab`;
  document.querySelector("nav").replaceChildren(
    ...Object.entries(SECTIONS).map(([key, [title]]) =>
      h("a", { href: `#${key}`, "aria-current": key === name && "page" }, title),
    ),
  );
  // On a phone, not all the sections fit.
  const current = document.querySelector("nav [aria-current]");
  current.parentElement.scrollLeft = current.offsetLeft - innerWidth / 2;
  if (keepFocus) {
    const same = main.querySelectorAll("input, select, button")[where];
    same?.focus({ preventScroll: true });
    if (cursor != null) same?.setSelectionRange(cursor, cursor);
  }
  scrollTo(0, keepScroll || keepFocus ? scroll : 0);
}

let shown = null;

function read() {
  const [name, detail] = location.hash.slice(1).split("/");
  const next = name in SECTIONS ? name : "overview";
  // Moving between orders keeps the place, and hides the expected answer again.
  const isSame = next === "orders" && shown === "orders";
  if (next === "orders") revealed = false;
  show(next, detail, { keepScroll: isSame, keepFocus: isSame });
  shown = next;
}

document
  .querySelector(".legend")
  .replaceChildren(...Object.keys(ORIGINS).map((kind) => origin(kind)));
addEventListener("hashchange", read);
addEventListener("scroll", tip.hide, { passive: true });
read();
