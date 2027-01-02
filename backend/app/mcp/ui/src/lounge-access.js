// View for the `get_lounge_access` tool: the user's cards at an airport's lounges,
// or (without an airport) which cards get them into lounges at all.
import { createBridge, h, safeUrl } from "./bridge.js";

const root = document.getElementById("root");
let args = {};
let rendered = false;

const STATUS = {
  eligible: { label: "Free", cls: "good" },
  conditional: { label: "Spend-based", cls: "warn" },
  unknown: { label: "Check", cls: "" },
  not_offered: { label: "None", cls: "" },
};

function chip(text, cls) {
  return h("span", { class: `chip ${cls || ""}` }, text);
}

function header(title, sub) {
  return h(
    "div",
    { class: "head" },
    h("div", {}, h("p", { class: "title" }, title), sub && h("p", { class: "sub" }, sub)),
    h("span", { class: "brand" }, "PayWise"),
  );
}

function openButton(data, bridge) {
  const url = safeUrl(data?.app_url);
  return url && h("button", { class: "linkbtn", onclick: () => bridge.openLink(url) }, "Open in PayWise ↗");
}

function cardRow(e, i) {
  const s = STATUS[e.status] || STATUS.unknown;
  const confirmed = e.match === "confirmed";
  const gotIn = confirmed && e.status === "unknown"; // confirmed by a PayWise visit only
  const tag = gotIn ? chip("Got in", STATUS.eligible.cls)
    : confirmed ? chip(s.label, s.cls) : chip(e.match === "unknown" ? "Check" : "Not confirmed here", "");
  const visit = e.last_visit && e.last_visit.text !== e.headline ? e.last_visit.text : "";
  const meta = [e.headline, visit].filter(Boolean).join(" · ");
  return h(
    "div",
    { class: `row${i === 0 && confirmed && e.status === "eligible" ? " top" : ""}` },
    h("span", { class: "rank" }, String(i + 1)),
    h("div", { style: "min-width:0" }, h("div", { class: "cname" }, e.card_name), h("div", { class: "cmeta" }, meta)),
    h("div", { class: "rate" }, tag),
  );
}

function renderAirport(data, bridge) {
  const al = data.airport_lounges;
  const where = [al.airport.iata, al.terminal, al.side === "international" ? "International" : "Domestic"]
    .filter(Boolean)
    .join(" · ");
  const children = [header(`Lounges at ${al.airport.name}`, where)];
  const lounges = al.lounges || [];
  if (!lounges.length) {
    children.push(h("div", { class: "state" }, "No lounges on our lists for that terminal yet."));
  }
  for (const l of lounges.slice(0, 4)) {
    const cards = (l.cards || []).slice(0, 4);
    children.push(
      h(
        "div",
        { class: "tile", style: "margin-bottom:10px" },
        h("div", { class: "plat" }, `${l.name} · ${l.terminal}`),
        cards.length
          ? h("div", { class: "rows" }, cards.map(cardRow))
          : h("p", { class: "muted" }, "None of your cards are on this lounge's lists."),
        l.cards.length > cards.length ? h("p", { class: "muted" }, `+${l.cards.length - cards.length} more of your cards to check`) : null,
        l.cards_without_access ? h("p", { class: "muted" }, `${l.cards_without_access} of your cards have no access here`) : null,
      ),
    );
  }
  children.push(
    h(
      "div",
      { class: "foot" },
      h("span", {}, lounges.length > 4 ? `+${lounges.length - 4} more lounges` : "From the banks' and networks' lounge lists"),
      openButton(data, bridge),
    ),
  );
  root.replaceChildren(h("div", { class: "card" }, children));
}

function renderCards(data, bridge) {
  const s = data.summary || {};
  const children = [header("Your lounge access", `${s.eligible || 0} free now · ${s.conditional || 0} spend-based`)];
  const cards = (data.cards || []).filter((c) => c.status !== "not_offered").slice(0, 6);
  if (!cards.length) {
    children.push(h("div", { class: "state" }, data.note || "None of your saved cards include lounge access."));
  } else {
    children.push(
      h(
        "div",
        { class: "rows" },
        cards.map((c, i) => {
          const st = STATUS[c.status] || STATUS.unknown;
          return h(
            "div",
            { class: `row${i === 0 && c.status === "eligible" ? " top" : ""}` },
            h("span", { class: "rank" }, String(i + 1)),
            h("div", { style: "min-width:0" }, h("div", { class: "cname" }, c.card_name), h("div", { class: "cmeta" }, c.headline)),
            h("div", { class: "rate" }, chip(st.label, st.cls)),
          );
        }),
      ),
    );
  }
  const none = (data.cards || []).filter((c) => c.status === "not_offered").length;
  children.push(h("div", { class: "foot" }, h("span", {}, none ? `${none} cards have no lounge access` : ""), openButton(data, bridge)));
  root.replaceChildren(h("div", { class: "card" }, children));
}

function render(data, bridge) {
  rendered = true;
  if (data?.error) {
    root.replaceChildren(h("div", { class: "card" }, header("Lounge access"), h("div", { class: "state" }, data.error)));
  } else if (data?.airport_lounges) {
    renderAirport(data, bridge);
  } else {
    renderCards(data || {}, bridge);
  }
}

function renderLoading() {
  const title = args.airport ? `Lounges at ${args.airport}` : "Your lounge access";
  root.replaceChildren(
    h("div", { class: "card" }, header(title), h("div", { class: "state" }, h("div", { class: "spinner" }), "Checking your cards…")),
  );
}

const bridge = createBridge({
  name: "PayWise lounge access",
  version: "1.0.0",
  onToolInput: (a) => {
    args = a || {};
    if (!rendered) renderLoading();
  },
  onToolResult: (data) => render(data, bridge),
});

renderLoading();
bridge.connect().catch(() => {});

window.__paywiseRender = (data, a) => {
  args = a || {};
  render(data, bridge);
};
