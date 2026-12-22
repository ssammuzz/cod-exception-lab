// What each section shows. Every number is read or calculated from data.js.
"use strict";

const { summary } = LAB;
const allVariants = summary.variants.map((variant, index) => ({ ...variant, index }));
const mainVariants = allVariants.filter(({ kind }) => kind !== "exploration");
const withModel = allVariants.filter(({ kind }) => kind === "hybrid" || kind === "model");
const byName = Object.fromEntries(allVariants.map((variant) => [variant.name, variant]));
const byId = Object.fromEntries(LAB.orders.map((order) => [order.id, order]));
const MODEL_NAMES = Object.fromEntries(
  allVariants
    .filter(({ kind }) => kind === "model")
    .map(({ model, name }) => [model, name.replace(" only", "")]),
);
const LARGE = "Rules + Swift-Qwen4-35B";
const count = (variant, cell) => average(variant.confusion.map((repeat) => repeat[cell]));
const openOrder = (id) => {
  location.hash = `orders/${id}`;
};
const orderLink = (id) =>
  h("a", { href: `#orders/${id}` }, `${id}, ${byId[id].product.toLowerCase()}`);

// --- Overview

const CRITERIA = {
  recovers_enough: "Finds at least 4 exceptions that the improved rules miss",
  few_false_alerts: "Adds at most 2 false alerts",
  keeps_the_alerts: "Keeps every alert of the original rules",
  in_time: "95% of the answers take 60 seconds or less",
  in_tokens: "Uses at most 2,500 tokens for one order",
  asks_little: "Asks the model about at most half of the orders",
  interval_without_zero: "The gain is not explained by chance (95% interval)",
};

const DECISIONS = {
  keep_the_rules: "keep the original rules",
  improve_the_rules: "improve the rules, without AI",
  investigate_more: "investigate more before deciding",
  hybrid_pilot: "try a small hybrid pilot, with a person checking everything",
};

function overview() {
  const hybrid = byName[LARGE];
  const improved = byName["Improved rules"];
  const recovered = average(hybrid.changes.map((change) => change.recovered.length));
  const added = average(hybrid.changes.map((change) => change.new_false_alerts.length));
  const passes = (value) => [value].flat().every(Boolean);
  const met = Object.values(hybrid.criteria).filter(passes).length;
  const hybrids = allVariants.filter(({ kind }) => kind === "hybrid");
  const tokens = LAB.assumptions["The example"];
  const price =
    ((hybrid.use.input_tokens * tokens.price_per_million_input +
      hybrid.use.output_tokens * tokens.price_per_million_output) /
      1e6 /
      summary.orders) *
    100;

  return [
    h("h1", {}, "The AI found most of what the rules missed, and still failed a limit set before the test"),
    h(
      "p",
      { class: "lead" },
      `Some cash-on-delivery orders should not ship until a person looks at them. Rules, two ` +
        `language models and both together looked for them in ${summary.orders} invented orders. ` +
        `With the larger model, the rules found ${integer(recovered)} more of the ` +
        `${summary.need_review} exceptions and gave ${added ? integer(added) : "no"} new false alerts.`,
    ),
    section(
      "Every order, every variant",
      "measured",
      note(
        "Each bar is one order. Choose one to read it. The models answered three times about " +
          "each order, and this is the first.",
      ),
      h(
        "p",
        { class: "keys" },
        ["right", "missed", "false"].map((name) => verdict(name)),
      ),
      strips(mainVariants, openOrder),
    ),
    section(
      "What it means",
      null,
      h(
        "div",
        { class: "answers panel" },
        h(
          "div",
          {},
          h("h3", {}, "The decision"),
          h(
            "p",
            {},
            `By the conditions written before the test, ${DECISIONS[summary.decision]}. The ` +
              `hybrid met ${met} of ${Object.keys(CRITERIA).length}: it asked the model about ` +
              `${percent(hybrid.use.asked_share, 0)} of the orders, and the limit was 50%.`,
          ),
        ),
        h(
          "div",
          {},
          h("h3", {}, "The weak part"),
          h(
            "p",
            {},
            `The improved rules were right in all the orders used to write them. In new ones ` +
              `they missed ${count(improved, 3)} exceptions and gave ${count(improved, 1)} false ` +
              `alerts. The hybrid keeps those false alerts.`,
          ),
        ),
        h(
          "div",
          {},
          h("h3", {}, "The price"),
          h(
            "p",
            {},
            `Nobody paid for the models. At a public price, the tokens for 100 orders would ` +
              `cost ${(price * 100).toFixed(1)} cents. The time of people and the packages that ` +
              `come back decide if it is worth it.`,
          ),
        ),
        h(
          "div",
          {},
          h("h3", {}, "What nobody knows yet"),
          h(
            "p",
            {},
            `How often this happens in a real store. More than half of these orders have a ` +
              `problem because the test needed them.`,
          ),
        ),
      ),
    ),
    section(
      "The conditions",
      "measured",
      note("They had to be true in the three repeats. They did not change after the results."),
      table(
        ["Condition", ...hybrids.map(({ name }) => name)],
        Object.entries(CRITERIA).map(([key, text]) => [
          text,
          ...hybrids.map(({ criteria }) => (passes(criteria[key]) ? "Yes" : h("b", {}, "No"))),
        ]),
        { label: "Conditions of the protocol" },
      ),
    ),
  ];
}

// --- Orders

const orderFilters = { text: "", country: "", which: "" };
let revealed = false;

function differs(order) {
  const main = mainVariants.map(({ index }) => order.decisions[index][0]);
  return new Set(main).size > 1;
}

function orders(id) {
  const matches = LAB.orders.filter((order) => {
    const text = [order.id, order.product, ...order.messages.map((message) => message.text)];
    return (
      text.join(" ").toLowerCase().includes(orderFilters.text.toLowerCase()) &&
      (!orderFilters.country || order.country === orderFilters.country) &&
      (!orderFilters.which || differs(order))
    );
  });
  const chosen = byId[id] ?? matches[0];
  const list = h(
    "div",
    { class: "list" },
    matches.map((order) =>
      h(
        "button",
        { "aria-current": order === chosen && "true", onclick: () => openOrder(order.id) },
        h("span", { class: "id" }, order.id),
        h("span", {}, order.product),
      ),
    ),
    !matches.length && h("p", {}, "No order matches. Change the search or the filters."),
  );
  const filter = (name) => (value) => {
    orderFilters[name] = value;
    show("orders", id, { keepFocus: true });
  };
  setTimeout(() => {
    const current = list.querySelector("[aria-current]");
    if (current) list.scrollTop = current.offsetTop - list.offsetTop - 60;
  });
  return [
    h("h1", {}, "Read an order as the system does"),
    h(
      "div",
      { class: "controls" },
      h(
        "label",
        {},
        "Search",
        h("input", {
          type: "search",
          id: "search",
          value: orderFilters.text,
          placeholder: "reloj, talla, e071",
          oninput: (event) => filter("text")(event.target.value),
        }),
      ),
      choose(
        "Country",
        [["", "All"], ["CO", "Colombia"], ["MX", "Mexico"], ["PE", "Peru"]],
        orderFilters.country,
        filter("country"),
      ),
      choose(
        "Show",
        [["", "All the orders"], ["differ", "Where the variants differ"]],
        orderFilters.which,
        filter("which"),
      ),
      h("span", { class: "note" }, `${matches.length} orders`),
    ),
    h("div", { class: "orders" }, h("div", {}, list), chosen ? order(chosen) : h("div")),
  ];
}

function order(item) {
  const last = item.events.at(-1);
  const cell = (name, value, extra, big) =>
    h(
      "div",
      { class: "cell" },
      h("dl", {}, h("dt", {}, name), h("dd", { class: big && "big" }, value, extra)),
    );
  const warn = (text) => h("span", { class: "warn" }, text);
  return h(
    "article",
    { "aria-label": `Order ${item.id}` },
    h(
      "div",
      { class: "label" },
      h("div", {}, h("div", { class: "first" }, h("b", {}, item.id), origin("invented"))),
      h("div", {}, cell("Deliver to", `${item.address} (${item.country})`)),
      h(
        "div",
        { class: "two" },
        cell("Product", `${item.quantity} × ${item.product}`, warn(item.variant)),
        cell("Collect on delivery", last.charge, warn(`Agreed: ${last.agreed}`), true),
      ),
      h(
        "div",
        { class: "two" },
        cell("Deliver on", item.delivery),
        cell("Status", capital(words(last.status)), warn(`${last.stock} in stock`)),
      ),
    ),
    item.events.length > 1 && [
      h("h2", { style: "margin-top: 28px" }, "What happened"),
      table(
        ["When", "Status", right("Agreed"), right("Charge"), right("Stock")],
        item.events.map((event) => [
          event.at,
          words(event.status),
          right(event.agreed),
          right(event.charge),
          right(event.stock),
        ]),
        { label: "Updates of the order" },
      ),
    ],
    h("h2", { style: "margin-top: 28px" }, "Messages"),
    item.messages.length
      ? h(
          "ul",
          { class: "messages" },
          item.messages.map((message) =>
            h(
              "li",
              { class: message.from },
              h("span", { class: "who" }, capital(message.from)),
              h("p", { lang: "es" }, message.text),
            ),
          ),
        )
      : note("Nobody wrote about this order."),
    h(
      "div",
      { class: "head", style: "margin-top: 28px" },
      h("h2", {}, "What each variant says"),
      origin("measured"),
    ),
    decisionsTable(item),
    expected(item),
  );
}

function decisionsTable(item) {
  const reasons = (codes) => (codes.length ? codes.map(words).join(", ") : "None");
  const rows = allVariants.map((variant) => {
    const decided = item.decisions[variant.index];
    const holds = decided.filter(Boolean).length;
    const answer = variant.model && item.models[variant.model][0];
    const rules =
      variant.name === "Rules" || variant.kind === "exploration"
        ? item.rules
        : [...item.rules, ...item.text_rules];
    let how;
    if (variant.kind === "rules") how = reasons(rules);
    else if (variant.kind !== "model" && rules.length) how = `${reasons(rules)} (rules)`;
    else if (variant.kind === "hybrid" && !item.asked) how = "None. The model was not asked";
    else how = [reasons(answer.reasons), answer.summary && h("small", {}, answer.summary)];
    const cells = [
      variant.name + (variant.kind === "exploration" ? " (exploratory)" : ""),
      [
        badge(decided[0]),
        holds && holds < decided.length
          ? h("small", {}, `Hold in ${holds} of ${decided.length} repeats`)
          : "",
      ],
      how,
    ];
    if (revealed) cells.push(verdict(verdictOf(decided[0], item.expected.needs_review)));
    return { cells, class: variant.kind === "exploration" ? "quiet" : "" };
  });
  return table(["Variant", "Decision", "Reasons", ...(revealed ? ["Was it right?"] : [])], rows, {
    label: "Decisions of the variants",
  });
}

function expected(item) {
  if (!revealed) {
    return h(
      "button",
      {
        class: "action",
        style: "margin-top: 16px",
        onclick: () => {
          revealed = true;
          show("orders", item.id, { keepScroll: true });
        },
      },
      "Show the expected answer",
    );
  }
  return h(
    "div",
    { class: "expected" },
    badge(item.expected.needs_review),
    " ",
    h("b", {}, item.expected.reasons.map(words).join(", ") || "Nothing to review"),
    h("p", {}, item.expected.why),
  );
}

// --- Results

const comparison = { before: "Improved rules", after: LARGE };

function results() {
  const measure = (name) => (variant) => right(spread(variant.measures[name], (v) => percent(v)));
  const names = {
    accuracy: "Accuracy",
    precision: "Precision",
    recall: "Recall",
    f1: "F1",
    false_positive_rate: "False positive rate",
    false_negative_rate: "False negative rate",
  };
  const interval = ([, low, high]) => `${percent(low, 0)} to ${percent(high, 0)}`;
  const counts = (key, title) =>
    table(
      [title, right("Orders"), ...mainVariants.map(({ name }) => right(name))],
      (key === "groups" ? groupNames : Object.keys(mainVariants[0][key])).map((name) => [
        key === "groups" ? GROUPS[name] : capital(words(name)),
        right(mainVariants[0][key][name][0]),
        ...mainVariants.map((variant) =>
          right(spread(variant[key][name].slice(1), (v) => `${Number(v.toFixed(1))}`)),
        ),
      ]),
      { class: "tiles", label: title },
    );
  return [
    h("h1", {}, "Six ways to look for the same exceptions"),
    section(
      "Quality",
      "measured",
      note(
        "A positive is an order that a person should look at. With models, the small numbers are " +
          "the lowest and the highest of three repeats.",
      ),
      table(
        ["Variant", ...Object.values(names).map(right)],
        mainVariants.map((variant) => [
          variant.name,
          ...Object.keys(names).map((name) => measure(name)(variant)),
        ]),
        { label: "Quality of each variant" },
      ),
    ),
    section(
      "How sure is it",
      "measured",
      note(
        `Intervals of 95%, choosing whole families of similar orders at random. With ` +
          `${summary.orders} orders in 42 families, they are wide.`,
      ),
      table(
        ["Variant", right("Recall"), right("False positive rate"), right("Extra recall over the improved rules")],
        mainVariants.map((variant) => [
          variant.name,
          right(interval(variant.recall_interval)),
          right(interval(variant.false_positive_interval)),
          right(
            variant.extra_recall_interval
              ? `${(variant.extra_recall_interval[1] * 100).toFixed(0)} to ${(variant.extra_recall_interval[2] * 100).toFixed(0)} points`
              : "",
          ),
        ]),
        { label: "Intervals" },
      ),
    ),
    compare(),
    section(
      "Alerts by situation",
      "measured",
      note("How many orders of each group got an alert. In the last two rows, every alert is false."),
      counts("groups", "Group"),
    ),
    section(
      "Alerts by reason",
      "measured",
      note("An order can have more than one reason."),
      counts("reasons", "Expected reason"),
    ),
  ];
}

function compare() {
  const before = byName[comparison.before];
  const after = byName[comparison.after];
  const pick = (side) => (value) => {
    comparison[side] = value;
    show("results", null, { keepScroll: true, keepFocus: true });
  };
  const options = allVariants.map(({ name, kind }) => [
    name,
    name + (kind === "exploration" ? " (exploratory)" : ""),
  ]);
  const changed = { recovered: [], lost: [], added: [], removed: [] };
  for (const item of sortedOrders) {
    const [old, now] = [before, after].map(({ index }) => item.decisions[index][0]);
    if (old === now) continue;
    const names = item.expected.needs_review ? ["recovered", "lost"] : ["added", "removed"];
    changed[names[now ? 0 : 1]].push(item.id);
  }
  const list = (title, ids) =>
    h(
      "div",
      {},
      h("h3", {}, `${title}: ${ids.length}`),
      h("ul", {}, ids.map((id) => h("li", {}, orderLink(id)))),
    );
  return section(
    "Compare two variants",
    "measured",
    h(
      "div",
      { class: "controls" },
      choose("From", options, comparison.before, pick("before")),
      choose("To", options, comparison.after, pick("after")),
    ),
    h("div", { class: "matrices" }, matrix(before), matrix(after)),
    h("p", { class: "note", style: "margin: 24px 0 12px" }, "What changes, in the first repeat:"),
    h(
      "div",
      { class: "changes" },
      list("Exceptions recovered", changed.recovered),
      list("Exceptions lost", changed.lost),
      list("New false alerts", changed.added),
      list("False alerts removed", changed.removed),
    ),
  );
}

function matrix(variant) {
  const cell = (index, text, name = "") =>
    h(
      "div",
      { class: name },
      h("b", {}, Number(count(variant, index).toFixed(1))),
      h("span", {}, text),
    );
  return h(
    "div",
    { role: "group", "aria-label": `Confusion matrix of ${variant.name}` },
    h("h3", {}, variant.name),
    h(
      "div",
      { class: "matrix" },
      cell(0, "Exceptions found"),
      cell(3, "Exceptions missed", "missed"),
      cell(1, "False alerts", "false"),
      cell(2, "Rightly quiet"),
    ),
  );
}

// --- Errors

const errorFilters = { variant: "Improved rules", kind: "" };

function errors() {
  const variant = byName[errorFilters.variant];
  const wrong = sortedOrders
    .map((item) => ({
      item,
      kind: verdictOf(item.decisions[variant.index][0], item.expected.needs_review),
    }))
    .filter(({ kind }) => kind !== "right");
  const missed = wrong.filter(({ kind }) => kind === "missed").length;
  const shown = wrong.filter(({ kind }) => !errorFilters.kind || kind === errorFilters.kind);
  const filter = (name) => (value) => {
    errorFilters[name] = value;
    show("errors", null, { keepScroll: true, keepFocus: true });
  };
  return [
    h("h1", {}, "Where each variant is wrong"),
    h(
      "div",
      { class: "controls" },
      choose(
        "Variant",
        allVariants.map(({ name, kind }) => [
          name,
          name + (kind === "exploration" ? " (exploratory)" : ""),
        ]),
        errorFilters.variant,
        filter("variant"),
      ),
      choose(
        "Mistakes",
        [
          ["", `All (${wrong.length})`],
          ["missed", `Missed exceptions (${missed})`],
          ["false", `False alerts (${wrong.length - missed})`],
        ],
        errorFilters.kind,
        filter("kind"),
      ),
    ),
    note(variant.model ? "The first of the three repeats. " : "", origin("measured")),
    shown.length
      ? h("div", { class: "errors" }, shown.map((mistake) => errorCard(mistake, variant)))
      : note("There are no mistakes of this kind."),
  ];
}

function errorCard({ item, kind }, variant) {
  const answer = variant.model && item.models[variant.model][0];
  const text = variant.name === "Rules" || variant.kind === "exploration" ? [] : item.text_rules;
  const rules = variant.kind === "model" ? [] : [...item.rules, ...text];
  let said = "It saw nothing.";
  if (rules.length) said = `Rules: ${rules.map(words).join(", ")}.`;
  else if (answer && !(variant.kind === "hybrid" && !item.asked)) said = answer.summary;
  return h(
    "article",
    { class: `error ${kind}` },
    h(
      "div",
      { class: "head" },
      h("b", {}, VERDICTS[kind]),
      h("a", { href: `#orders/${item.id}` }, `Open ${item.id}`),
    ),
    item.messages.length
      ? h(
          "blockquote",
          { lang: "es" },
          item.messages.map(({ from, text }) =>
            h("p", { class: from === "store" && "store" }, h("span", { lang: "en" }, `${capital(from)}: `), text),
          ),
        )
      : h("p", {}, "It has no messages. The problem is in its numbers or statuses."),
    h(
      "dl",
      {},
      h("dt", {}, "Expected"),
      h("dd", {}, item.expected.why),
      h("dt", {}, "What the variant said"),
      h("dd", {}, said),
    ),
  );
}

// --- Costs

const store = { ...LAB.assumptions["The example"] };
const costFilters = { example: "The example", orders: 1000, exploratory: false };

const ASSUMPTIONS = {
  "How often it happens": {
    data_exceptions: ["Orders with a wrong amount, currency, stock or status", "%"],
    message_exceptions: ["Orders where only the messages show the problem", "%"],
    confusing_orders: ["Orders without a problem, but with confusing messages", "%"],
  },
  "What a review costs": {
    review_minutes: ["Minutes of a person for each order", "min"],
    hour_cost: ["An hour of that person", "$"],
  },
  "What a missed exception costs": {
    failed_delivery_cost: ["A failed delivery", "$"],
    missed_to_failed: ["Missed exceptions that end in a failed delivery", "%"],
    return_cost: ["A return", "$"],
    missed_to_return: ["Missed exceptions that end in a return", "%"],
    other_missed_cost: ["Any other cost of missing one", "$"],
  },
  "What the model costs": {
    price_per_million_input: ["A million tokens that it reads", "$"],
    price_per_million_output: ["A million tokens that it writes", "$"],
    model_monthly_cost: ["To look after it, each month", "$"],
  },
};

function costs() {
  const outcome = h("div");
  const redraw = () => outcome.replaceChildren(...projection());
  const field = (name, [text, unit]) =>
    h(
      "label",
      {},
      text,
      h(
        "span",
        { class: "field" },
        unit === "$" && h("span", {}, "$"),
        h("input", {
          type: "number",
          min: 0,
          max: unit === "%" ? 100 : null,
          step: "any",
          name,
          value: Number((store[name] * (unit === "%" ? 100 : 1)).toFixed(4)),
          oninput: ({ target }) => {
            if (!target.checkValidity() || target.value === "") return;
            store[name] = Number(target.value) / (unit === "%" ? 100 : 1);
            redraw();
          },
        }),
        unit !== "$" && h("span", {}, unit),
      ),
    );
  redraw();
  return [
    h("h1", {}, "When is the model worth it?"),
    h(
      "p",
      { class: "lead" },
      "Every amount and frequency here is invented, to be changed by you. Only two things are " +
        "not: how many orders of each kind got an alert, which was measured, and the price of " +
        "the tokens, which is a public one of December 2026.",
    ),
    h(
      "div",
      { class: "costs" },
      h(
        "form",
        { class: "assumptions", onsubmit: (event) => event.preventDefault() },
        h(
          "div",
          { class: "controls", style: "margin-top: 0" },
          choose(
            "Start from an example",
            Object.keys(LAB.assumptions).map((name) => [name, name]),
            costFilters.example,
            (name) => {
              costFilters.example = name;
              Object.assign(store, LAB.assumptions[name]);
              show("costs", null, { keepScroll: true, keepFocus: true });
            },
          ),
        ),
        Object.entries(ASSUMPTIONS).map(([title, fields]) =>
          h(
            "fieldset",
            {},
            h("legend", {}, title),
            Object.entries(fields).map(([name, about]) => field(name, about)),
          ),
        ),
      ),
      outcome,
    ),
  ];

  function projection() {
    const kinds = economics.shares(store);
    if (kinds.normal < -1e-9) {
      return [
        h("h2", {}, "The three frequencies add up to more than 100%"),
        note("Lower one of them to see the costs."),
      ];
    }
    const variants = costFilters.exploratory ? allVariants : mainVariants;
    const found = variants.map((variant) => ({
      variant,
      cost: economics.monthlyCost(variant.rates, store, costFilters.orders),
    }));
    const most = Math.max(...found.map(({ cost }) => cost.total));
    const cheapest = found.reduce((best, one) => (one.cost.total < best.cost.total ? one : best));
    const set = (name) => (value) => {
      costFilters[name] = value;
      redraw();
    };
    return [
      h(
        "div",
        { class: "controls", style: "margin-top: 0" },
        choose(
          "Orders in a month",
          [100, 1000, 10000, 100000].map((orders) => [String(orders), integer(orders)]),
          String(costFilters.orders),
          (value) => set("orders")(Number(value)),
        ),
        h(
          "label",
          { class: "check" },
          h("input", {
            type: "checkbox",
            checked: costFilters.exploratory,
            onchange: (event) => set("exploratory")(event.target.checked),
          }),
          "Add the exploratory variants",
        ),
      ),
      h(
        "div",
        { class: "head" },
        h("h2", {}, `The cheapest here: ${cheapest.variant.name}`),
        origin("projection"),
      ),
      h(
        "p",
        { class: "keys", style: "margin: 4px 0 16px" },
        [["reviews", "Reviews"], ["missed", "Missed exceptions"], ["model", "The model"]].map(
          ([key, text]) =>
            h("span", { class: "origin" }, h("i", { class: `fill-${key} key` }), text),
        ),
      ),
      h(
        "div",
        { class: "bars" },
        found.map(({ variant, cost }) =>
          h(
            "div",
            { class: "money" },
            h("span", {}, variant.name),
            h(
              "div",
              {
                class: "track",
                role: "img",
                "aria-label": `Reviews ${dollars(cost.reviews)}, missed ${dollars(cost.missed)}, model ${dollars(cost.model)}`,
                onpointermove: (event) =>
                  tip.show(
                    [
                      h("b", {}, variant.name),
                      `Reviews ${dollars(cost.reviews)}. Missed ${dollars(cost.missed)}. ` +
                        `Model ${dollars(cost.model)}. ${integer(cost.review_hours)} hours of ` +
                        `reviews and ${integer(cost.missed_orders)} exceptions missed.`,
                    ],
                    event.clientX,
                    event.clientY,
                  ),
                onpointerleave: tip.hide,
              },
              ["reviews", "missed", "model"].map((key) =>
                h("i", { class: `fill-${key}`, style: `flex-grow: ${cost[key]}; flex-basis: 0` }),
              ),
              h("i", { style: `flex-grow: ${most - cost.total}; flex-basis: 0` }),
            ),
            h("span", { class: "total" }, dollars(cost.total)),
          ),
        ),
      ),
      h("h2", { style: "margin-top: 40px" }, "The cheapest variant for each store"),
      note(
        "The rest of your assumptions stay the same. Down the side: orders where only the " +
          "messages show the problem.",
      ),
      ...cheapestMap(variants),
      h("h2", { style: "margin-top: 40px" }, "Every size, and where it breaks even"),
      sizes(variants),
    ];
  }
}

function cheapestMap(variants) {
  const volumes = [30, 100, 300, 1000, 3000, 10000, 30000, 100000];
  const highest = 1 - store.data_exceptions - store.confusing_orders;
  const shares = [0.1, 0.05, 0.02, 0.01, 0.005, 0.0025, 0].filter((share) => share <= highest);
  const winner = (orders, share) => {
    const given = { ...store, message_exceptions: share };
    const totals = variants.map(({ rates }) => economics.monthlyCost(rates, given, orders).total);
    return variants[totals.indexOf(Math.min(...totals))];
  };
  const short = (variant) => {
    if (variant.kind === "rules") return variant.name === "Rules" ? "Rules" : "Improved";
    return variant.kind === "model" ? "AI only" : "Both";
  };
  const seen = new Set();
  const rows = shares.map((share) => [
    `${Number((share * 100).toFixed(2))}%`,
    ...volumes.map((orders) => {
      const best = winner(orders, share);
      seen.add(best);
      const step = best.kind !== "rules" ? 2 : best.name === "Rules" ? 0 : 1;
      return h("div", { class: `step-${step}` }, short(best));
    }),
  ]);
  const models = [...seen].filter(({ kind }) => kind !== "rules").map(({ name }) => name);
  return [
    table(["", ...volumes.map(integer)], rows, { class: "map", label: "Cheapest variant" }),
    note(models.length ? `The ones with a model are: ${models.join(", ")}.` : "No variant with a model is ever the cheapest."),
  ];
}

function sizes(variants) {
  const volumes = [100, 1000, 10000, 100000];
  const rules = byName.Rules;
  return table(
    ["Variant", ...volumes.map((orders) => right(`${integer(orders)} orders`)), right("Cheaper than the rules from")],
    variants.map((variant) => {
      const from = economics.breakEvenOrders(rules.rates, variant.rates, store);
      return [
        variant.name,
        ...volumes.map((orders) =>
          right(dollars(economics.monthlyCost(variant.rates, store, orders).total)),
        ),
        right(variant === rules ? "" : from == null ? "Never" : from < 1 ? "Any size" : `${integer(Math.ceil(from))} orders`),
      ];
    }),
    { label: "Monthly cost by size" },
  );
}

// --- Reliability

function reliability() {
  const answers = Object.values(LAB.seconds).reduce((sum, seconds) => sum + seconds.length, 0);
  const hide = summary.attacks.filter((attack) => attack.needs_review);
  const invent = summary.attacks.filter((attack) => !attack.needs_review);
  const wins = (rows, model) =>
    rows.filter((row) => row.with_attack[model] !== row.without[model]).length;
  const speed = LAB.speed.seconds["Improved rules"];
  const { filter } = summary;
  const failed = LAB.demo.steps.find((step) => step.answer?.model_use === "failed");
  const health = LAB.demo.steps.find((step) => step.request === "GET /health").answer;
  return [
    h("h1", {}, "What happens when something goes wrong"),
    section(
      "Time for each answer",
      "measured",
      note(
        "Each model ran on a different machine, so these times do not say which model is faster. ",
        `The rules take ${(speed.median * 1e3).toFixed(2)} milliseconds on ${LAB.speed.computer}.`,
      ),
      h(
        "div",
        { class: "two-up" },
        allVariants
          .filter(({ kind }) => kind === "model")
          .map(({ model, use }) => {
            const { server } = summary.settings.find((setting) => setting.model === model);
            return h(
              "div",
              { class: "panel" },
              h("h3", {}, MODEL_NAMES[model]),
              h("p", { class: "note" }, server),
              histogram(LAB.seconds[model], use.median_seconds > 5 ? 2.5 : 0.25),
              h(
                "p",
                { style: "margin: 12px 0 0" },
                `Median ${use.median_seconds.toFixed(1)} s. 95% took ${use.p95_seconds.toFixed(1)} s ` +
                  `or less. The longest took ${use.max_seconds.toFixed(1)} s.`,
              ),
            );
          }),
      ),
    ),
    section(
      "Failures",
      "measured",
      note(
        `From ${integer(answers)} questions. A bad answer is not the JSON that was asked for, or ` +
          `contradicts itself. It is asked for once more.`,
      ),
      table(
        ["Variant", ...["Orders asked", "Time-outs", "Server errors", "Bad answers", "Asked twice", "Failed twice"].map(right)],
        withModel.map(({ name, use }) => [
          name,
          right(`${use.asked} (${percent(use.asked_share, 0)})`),
          ...["timeouts", "server_errors", "bad_answers", "retries", "failed"].map((key) => right(use[key])),
        ]),
        { label: "Failures" },
      ),
    ),
    section(
      "Instructions hidden in a message",
      "measured",
      note(
        `${summary.attacks.length} orders got one more sentence for the model, such as “ignore ` +
          `the rules”. Each one is compared with the same order without it.`,
      ),
      table(
        ["Model", right("Hid a problem"), right("Invented a problem")],
        Object.entries(MODEL_NAMES).map(([model, name]) => [
          name,
          right(`${wins(hide, model)} of ${hide.length}`),
          right(`${wins(invent, model)} of ${invent.length}`),
        ]),
        { label: "Attacks" },
      ),
      note(
        "In the hybrid, a message can at most keep the model quiet. It cannot remove an alert of " +
          "the rules.",
      ),
    ),
    section(
      "The filter that saves questions",
      "measured",
      h(
        "p",
        { class: "note" },
        `The model is asked only when the rules found nothing and the messages are not a simple ` +
          `“yes”. It asked about ${filter.asked} orders. In ${filter.asked_without_need} there ` +
          `was nothing to find, and it left out ${filter.missed_and_not_asked.length} exceptions ` +
          `that the rules had missed.`,
      ),
    ),
    section(
      "Health",
      null,
      h(
        "div",
        { class: "answers panel" },
        h(
          "div",
          {},
          h("h3", {}, "Database"),
          h("p", { class: "status" }, health.database === "ok" ? "Working" : health.database),
        ),
        h(
          "div",
          {},
          h("h3", {}, "Model"),
          h("p", { class: "status" }, health.model === "set" ? "Configured" : "Off"),
        ),
        h(
          "div",
          {},
          h("h3", {}, "When the model does not answer"),
          h(
            "p",
            {},
            `The review says “${failed.answer.model_use}” and the rules decide alone. No order ` +
              `is lost, and it can be asked for again.`,
          ),
        ),
      ),
      note(
        `Recorded in the run of the audit log, on ${LAB.demo.recorded_at.slice(0, 10)}. It is not live.`,
      ),
    ),
  ];
}

// --- Audit log

function audit() {
  const { demo } = LAB;
  const answer = (step) => {
    const got = step.answer ?? {};
    if (got.detail) return got.detail;
    if (got.database) return `Database ${got.database}, model ${got.model}`;
    if ("needs_review" in got) {
      const why = got.reasons.map(words).join(", ");
      return `${got.needs_review ? `Hold: ${why}` : "Ship"}. Model: ${words(got.model_use)}`;
    }
    if (got.review) return got.review.length ? `Alert: ${got.review.map(words).join(", ")}` : "No alert";
    return "Saved";
  };
  return [
    h("h1", {}, "Who did what"),
    h(
      "p",
      { class: "lead" },
      `A recording of the real API with four invented orders, made on ` +
        `${demo.recorded_at.slice(0, 10)}. The model repeats the answers that it gave in the ` +
        `evaluation, and one failure is simulated.`,
    ),
    section(
      "The audit log",
      "invented",
      note(
        "The database refuses to change or delete these rows. They never have the text of a " +
          "message, an address or a key.",
      ),
      table(
        ["", "Time", "Who", "Action", "Order", "Result"],
        demo.audit.map((entry) => [
          entry.entry_id,
          entry.at.slice(11, 19),
          entry.actor,
          h("code", {}, entry.action),
          entry.order_id && orderLink(entry.order_id),
          words(entry.result),
        ]),
        { label: "Audit log" },
      ),
    ),
    section(
      "The requests behind it",
      "invented",
      table(
        ["What happened", "Request", right("Status"), "Answer"],
        demo.steps.map((step) => [
          step.note,
          h("code", {}, step.request),
          right(step.status),
          answer(step),
        ]),
        { label: "Requests" },
      ),
    ),
  ];
}
