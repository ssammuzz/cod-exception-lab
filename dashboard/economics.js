// What each variant could cost, with assumptions that the person can change.
// It is the same calculation as evaluation/economics.py, and a test compares both.
"use strict";

const economics = (() => {
  const KINDS = ["data", "message", "confusing", "normal"];

  const reviewCost = (given) => (given.review_minutes / 60) * given.hour_cost;

  const missedCost = (given) =>
    given.missed_to_failed * given.failed_delivery_cost +
    given.missed_to_return * given.return_cost +
    given.other_missed_cost;

  function shares(given) {
    const problems = given.data_exceptions + given.message_exceptions;
    return {
      data: given.data_exceptions,
      message: given.message_exceptions,
      confusing: given.confusing_orders,
      normal: 1 - problems - given.confusing_orders,
    };
  }

  function monthlyCost(rates, given, orders) {
    const kinds = shares(given);
    const sum = (names, value) =>
      names.reduce((total, kind) => total + kinds[kind] * value(kind), 0);
    const alerts = sum(KINDS, (kind) => rates.alerts[kind]);
    const missed = sum(["data", "message"], (kind) => 1 - rates.alerts[kind]);
    const asked = sum(KINDS, (kind) => rates.asked[kind]);
    const question =
      (rates.input_tokens * given.price_per_million_input +
        rates.output_tokens * given.price_per_million_output) /
      1e6;
    const usesModel = KINDS.some((kind) => rates.asked[kind] > 0);
    const cost = {
      reviews: orders * alerts * reviewCost(given),
      missed: orders * missed * missedCost(given),
      model: orders * asked * question + (usesModel ? given.model_monthly_cost : 0),
    };
    return {
      ...cost,
      total: cost.reviews + cost.missed + cost.model,
      review_hours: (orders * alerts * given.review_minutes) / 60,
      missed_orders: orders * missed,
    };
  }

  const saving = (before, after, given, orders) =>
    monthlyCost(before, given, orders).total - monthlyCost(after, given, orders).total;

  // The monthly orders from which the new variant is cheaper, or null if it never is.
  function breakEvenOrders(before, after, given) {
    const fixed = saving(before, after, given, 0);
    const each = saving(before, after, given, 1e6) - fixed;
    return each > 0 ? Math.max(0, (-fixed / each) * 1e6) : null;
  }

  // The share of orders with a problem in the messages from which the new one is cheaper.
  function breakEvenShare(before, after, given, orders) {
    const most = 1 - given.data_exceptions - given.confusing_orders;
    const [none, all] = [0, most].map((share) =>
      saving(before, after, { ...given, message_exceptions: share }, orders),
    );
    if (all <= 0 || all <= none) return null;
    return Math.max(0, (-none / (all - none)) * most);
  }

  return { KINDS, reviewCost, missedCost, shares, monthlyCost, breakEvenOrders, breakEvenShare };
})();

if (typeof module !== "undefined") module.exports = economics;
