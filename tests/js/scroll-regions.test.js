"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const regions = require("../../apps/web/assets/scroll-regions.js");

/* Elementos mínimos (synthetic): só o que sync e labelFor leem. */
function element({ tagName = "DIV", scrollWidth = 100, clientWidth = 100, text = "", previous = null, parent = null, caption = null } = {}) {
  const attrs = new Map();
  return {
    nodeType: 1, tagName, scrollWidth, clientWidth, textContent: text, previousElementSibling: previous, parentElement: parent,
    querySelector: (selector) => (selector === "caption" ? caption : null),
    getAttribute: (name) => (attrs.has(name) ? attrs.get(name) : null),
    hasAttribute: (name) => attrs.has(name),
    setAttribute: (name, value) => attrs.set(name, String(value)),
    removeAttribute: (name) => attrs.delete(name),
  };
}
const documentWith = (...elements) => ({ querySelectorAll: () => elements });

test("makes a scrolling table region focusable", () => {
  const region = element({ scrollWidth: 600, clientWidth: 320 });
  regions.sync(documentWith(region));
  assert.equal(region.getAttribute("tabindex"), "0");
});
test("names the region after the heading before it", () => {
  const heading = element({ tagName: "H2", text: "Competições" });
  assert.equal(regions.labelFor(element({ previous: heading })), "Tabela: Competições");
});
test("prefers the table caption for the name", () => {
  assert.equal(regions.labelFor(element({ caption: { textContent: "Probabilidades por clube" } })), "Probabilidades por clube");
});
test("leaves a table that fits out of the tab order", () => {
  const region = element({ scrollWidth: 300, clientWidth: 320 });
  regions.sync(documentWith(region));
  assert.equal(region.hasAttribute("tabindex"), false);
});
test("removes the tab stop when the table stops scrolling", () => {
  const region = element({ scrollWidth: 600, clientWidth: 320 });
  regions.sync(documentWith(region));
  region.clientWidth = 700;
  regions.sync(documentWith(region));
  assert.equal(region.hasAttribute("tabindex"), false);
});
test("keeps a tabindex set by the page", () => {
  const region = element({ scrollWidth: 600, clientWidth: 320 });
  region.setAttribute("tabindex", "-1");
  regions.sync(documentWith(region));
  assert.equal(region.getAttribute("tabindex"), "-1");
});
