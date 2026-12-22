// Small pieces that the views share.
"use strict";

// Creates an element. Texts are never read as HTML, so a message cannot add code to the page.
function h(tag, attributes = {}, ...children) {
  const isSvg = ["svg", "rect", "path"].includes(tag);
  const element = isSvg
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes ?? {})) {
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (name === "value") element.value = value;
    else if (value === true) element.setAttribute(name, "");
    else if (value !== false && value != null) element.setAttribute(name, value);
  }
  element.append(...children.flat(3).filter((child) => child != null && child !== false));
  return element;
}

const percent = (value, digits = 1) =>
  value == null ? "n/a" : `${(value * 100).toFixed(digits)}%`;
const integer = (value) => Math.round(value).toLocaleString("en-US");
const dollars = (value) =>
  value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: value < 10 ? 2 : 0,
    minimumFractionDigits: value < 10 ? 2 : 0,
  });
const average = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const words = (code) => code.replaceAll("_", " ");
const capital = (text) => text[0].toUpperCase() + text.slice(1);

// The same value in all the repeats, or the average and the extremes.
function spread(values, show) {
  const shown = new Set(values.map(show));
  if (shown.size === 1) return [...shown][0];
  const range = `${show(Math.min(...values))} to ${show(Math.max(...values))}`;
  return [show(average(values)), h("small", {}, range)];
}

const ORIGINS = {
  measured: "Measured in the evaluation",
  invented: "Invented order",
  projection: "Projection with assumptions",
};
const origin = (kind, text = ORIGINS[kind]) => h("span", { class: `origin ${kind}` }, text);

function section(title, kind, ...children) {
  const head = h("div", { class: "head" }, h("h2", {}, title), kind && origin(kind));
  return h("section", {}, head, ...children);
}

const note = (...children) => h("p", { class: "note" }, ...children);
const badge = (hold) => h("span", { class: `badge ${hold ? "hold" : ""}` }, hold ? "Hold" : "Ship");

// Whether a decision was right, once the expected answer can be shown.
function verdictOf(decided, expected) {
  if (decided === expected) return "right";
  return expected ? "missed" : "false";
}
const VERDICTS = { right: "Right", missed: "Missed exception", false: "False alert" };
const verdict = (name) => h("span", { class: `verdict ${name}` }, VERDICTS[name]);

function table(head, rows, attributes = {}) {
  const cell = (tag) => (content) => {
    const isPlain = typeof content !== "object" || content instanceof Node || Array.isArray(content);
    return isPlain ? h(tag, {}, content) : h(tag, content.attributes, content.content);
  };
  return h(
    "div",
    { class: "scroll", tabindex: 0, role: "region", "aria-label": attributes.label ?? "Table" },
    h(
      "table",
      { class: attributes.class },
      h("thead", {}, h("tr", {}, head.map(cell("th")))),
      h(
        "tbody",
        {},
        rows.map((row) => {
          const [first, ...others] = row.cells ?? row;
          return h("tr", { class: row.class }, cell("th")(first), others.map(cell("td")));
        }),
      ),
    ),
  );
}
const right = (content) => ({ attributes: { class: "number" }, content });

function choose(label, options, value, change) {
  const list = h(
    "select",
    { onchange: (event) => change(event.target.value) },
    options.map(([key, text]) => h("option", { value: key, selected: key === value }, text)),
  );
  return h("label", {}, label, list);
}

// --- The note that follows the pointer

const tip = {
  show(content, x, y) {
    const box = document.getElementById("tip");
    box.replaceChildren(...content);
    box.hidden = false;
    const { width, height } = box.getBoundingClientRect();
    box.style.left = `${Math.max(8, Math.min(x - width / 2, innerWidth - width - 8))}px`;
    box.style.top = `${y - height - 14 > 8 ? y - height - 14 : y + 24}px`;
  },
  hide() {
    document.getElementById("tip").hidden = true;
  },
};

// --- One bar for each order

const GROUPS = {
  deterministic: "Numbers",
  semantic: "Messages",
  multiple: "Both",
  ambiguous: "Unclear",
  edge: "Edge cases",
  hard_negative: "Confusing, no problem",
  normal: "Normal",
};
const groupNames = Object.keys(GROUPS);

const sortedOrders = [...LAB.orders].sort(
  (a, b) =>
    groupNames.indexOf(a.expected.group) - groupNames.indexOf(b.expected.group) ||
    b.expected.needs_review - a.expected.needs_review ||
    a.id.localeCompare(b.id),
);

// The places of the bars in a drawing that is 1,000 wide.
const places = (() => {
  const gap = 9;
  const step = (1000 - gap * (groupNames.length - 1)) / sortedOrders.length;
  return sortedOrders.map((order, index) => ({
    order,
    x: index * step + gap * groupNames.indexOf(order.expected.group),
    width: step * 0.64,
    step,
  }));
})();

function strip(name, index, open) {
  const results = places.map(({ order }) =>
    verdictOf(order.decisions[index][0], order.expected.needs_review),
  );
  const mistakes = results.filter((result) => result !== "right").length;
  let chosen = -1;
  const mark = h("rect", { class: "bar-chosen", y: 1, height: 32, width: 8, visibility: "hidden" });
  const drawing = h(
    "svg",
    {
      viewBox: "0 0 1000 34",
      preserveAspectRatio: "none",
      tabindex: 0,
      role: "application",
      "aria-label": `${name}: ${mistakes} mistakes in ${places.length} orders. Use the arrows to move and Enter to open an order.`,
    },
    places.map(({ x, width }, number) =>
      h("rect", {
        class: `bar-${results[number]}`,
        x,
        width,
        y: results[number] === "right" ? 5 : 1,
        height: results[number] === "right" ? 24 : 32,
      }),
    ),
    mark,
  );

  function select(number) {
    chosen = number;
    const { order, x, step } = places[number];
    mark.setAttribute("x", x - 1);
    mark.setAttribute("width", step);
    mark.setAttribute("visibility", "visible");
    const box = drawing.getBoundingClientRect();
    const said = order.messages.filter((message) => message.from !== "store").at(-1)?.text;
    const text = said && said.length > 130 ? `${said.slice(0, 130)}…` : said;
    tip.show(
      [h("b", {}, `${order.id}: ${VERDICTS[results[number]].toLowerCase()}`), text ?? order.product],
      box.left + ((x + step / 2) / 1000) * box.width,
      box.top,
    );
  }
  function leave() {
    mark.setAttribute("visibility", "hidden");
    tip.hide();
  }
  const nearest = (event) => {
    const box = drawing.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * 1000;
    let best = 0;
    places.forEach((place, number) => {
      if (Math.abs(place.x - x) < Math.abs(places[best].x - x)) best = number;
    });
    return best;
  };
  drawing.addEventListener("pointermove", (event) => select(nearest(event)));
  drawing.addEventListener("pointerleave", leave);
  drawing.addEventListener("blur", leave);
  drawing.addEventListener("click", (event) => open(places[nearest(event)].order.id));
  drawing.addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (move) {
      event.preventDefault();
      select((chosen + move + places.length) % places.length);
    } else if (event.key === "Enter" && chosen >= 0) open(places[chosen].order.id);
  });
  return h(
    "div",
    { class: "strip" },
    h("div", { class: "head" }, h("b", {}, name), h("span", {}, `${mistakes} mistakes`)),
    drawing,
  );
}

function strips(variants, open) {
  const groups = h(
    "div",
    { class: "groups", "aria-hidden": "true" },
    groupNames.map((group, number) => {
      const first = places.find(({ order }) => order.expected.group === group);
      const style = `left: ${first.x / 10}%; top: ${number % 2 ? 0 : 16}px`;
      return h("span", { style }, GROUPS[group]);
    }),
  );
  return h(
    "div",
    { class: "strips" },
    groups,
    variants.map(({ name, index }) => strip(name, index, open)),
  );
}

function histogram(seconds, size) {
  const bins = Array(Math.floor(Math.max(...seconds) / size) + 1).fill(0);
  for (const value of seconds) bins[Math.floor(value / size)] += 1;
  const most = Math.max(...bins);
  const width = 1000 / bins.length;
  const bars = bins.map((count, number) => {
    const height = count && Math.max(2, (count / most) * 106);
    const from = (number * size).toLocaleString("en-US");
    const to = ((number + 1) * size).toLocaleString("en-US");
    const bar = h("rect", {
      class: "bar-right",
      x: number * width,
      y: 110 - height,
      width: width - 3,
      height,
    });
    // The target is the whole column, because some bars are very small.
    const target = h("rect", {
      x: number * width,
      y: 0,
      width,
      height: 110,
      fill: "transparent",
      onpointermove: (event) =>
        tip.show([h("b", {}, `${count} answers`), `${from} to ${to} s`], event.clientX, event.clientY),
      onpointerleave: tip.hide,
    });
    return [bar, target];
  });
  return h(
    "div",
    { class: "histogram" },
    h("svg", { viewBox: "0 0 1000 110", preserveAspectRatio: "none", role: "img", "aria-label": "Histogram of seconds" }, bars),
    h("div", { class: "axis" }, h("span", {}, "0 s"), h("span", {}, `${(bins.length * size).toLocaleString("en-US")} s`)),
  );
}
