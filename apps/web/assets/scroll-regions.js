/* Tabelas com rolagem horizontal precisam ser alcançáveis pelo teclado (WCAG 2.1.1).
   Só a região que de fato rola entra na ordem de Tab; as demais ficam como estão. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.AIndaDaScrollRegions = api;
  if (typeof document !== "undefined" && typeof window !== "undefined") api.watch(window, document);
})(typeof window !== "undefined" ? window : globalThis, function () {
  const SELECTOR = ".table-scroll, .tv-table-scroll";
  const MARK = "data-scroll-region";

  function labelFor(element) {
    const caption = element.querySelector("caption");
    if (caption && caption.textContent.trim()) return caption.textContent.trim();
    let node = element;
    while (node && node.nodeType === 1) {
      let sibling = node.previousElementSibling;
      while (sibling) {
        const heading = /^H[1-6]$/.test(sibling.tagName) ? sibling : sibling.querySelector && sibling.querySelector("h1, h2, h3, h4, h5, h6");
        if (heading && heading.textContent.trim()) return `Tabela: ${heading.textContent.trim()}`;
        sibling = sibling.previousElementSibling;
      }
      node = node.parentElement;
    }
    return "Tabela";
  }

  /* Devolve quantas regiões ficaram focáveis; idempotente. */
  function sync(documentRef) {
    let focusable = 0;
    documentRef.querySelectorAll(SELECTOR).forEach((element) => {
      const scrolls = element.scrollWidth > element.clientWidth + 1;
      const managed = element.getAttribute(MARK) === "1";
      if (scrolls) {
        focusable += 1;
        if (managed || element.hasAttribute("tabindex")) return;
        element.setAttribute("tabindex", "0");
        if (!element.hasAttribute("role")) element.setAttribute("role", "region");
        if (!element.hasAttribute("aria-label") && !element.hasAttribute("aria-labelledby")) element.setAttribute("aria-label", labelFor(element));
        element.setAttribute(MARK, "1");
      } else if (managed) {
        element.removeAttribute("tabindex");
        element.removeAttribute("role");
        element.removeAttribute("aria-label");
        element.removeAttribute(MARK);
      }
    });
    return focusable;
  }

  function watch(win, documentRef) {
    let queued = false;
    const schedule = () => {
      if (queued) return;
      queued = true;
      win.requestAnimationFrame(() => {
        queued = false;
        sync(documentRef);
      });
    };
    const begin = () => {
      schedule();
      if (win.MutationObserver) new win.MutationObserver(schedule).observe(documentRef.body, { childList: true, subtree: true });
      win.addEventListener("resize", schedule);
    };
    if (documentRef.readyState === "loading") documentRef.addEventListener("DOMContentLoaded", begin, { once: true });
    else begin();
  }

  return { sync, labelFor, watch, SELECTOR };
});
