(function visualMotion(root) {
  "use strict";
  const finite = (value) => typeof value === "number" && Number.isFinite(value);
  const probability = (value) => finite(value) && value >= 0 && value <= 1;
  const ease = (progress) => 1 - (1 - Math.max(0, Math.min(1, progress))) ** 3;
  const interpolate = (from, to, progress) => from + (to - from) * ease(progress);
  const frames = new WeakMap();
  function formatProbability(value) {
    if (!probability(value)) return "–";
    if (value > 0 && value < .001) return "<0,1%";
    if (value < 1 && value > .999) return ">99,9%";
    return `${(value * 100).toFixed(1).replace(".", ",")}%`;
  }
  function split(values) {
    const segments = [];
    let segment = [];
    values.forEach((value, index) => {
      if (finite(value)) segment.push({ index, value });
      else if (segment.length) { segments.push(segment); segment = []; }
    });
    if (segment.length) segments.push(segment);
    return segments;
  }
  function comparableDelta(current, previous, currentVersion, previousVersion, currentRound, previousRound) {
    return probability(current) && probability(previous) && Boolean(currentVersion) && currentVersion === previousVersion && currentRound - previousRound === 1 ? (current - previous) * 100 : null;
  }
  function animate(element, target, format, options = {}) {
    if (!element) return;
    let state = frames.get(element);
    if (state?.frame != null) root.cancelAnimationFrame(state.frame);
    const initial = state?.current ?? options.from;
    const visible = element.querySelector("[data-metric-visible]");
    const accessible = element.querySelector("[data-metric-final]");
    if (!visible || !accessible) return;
    accessible.textContent = format(target);
    const finish = () => { visible.textContent = format(target); frames.set(element, { current: target, frame: null }); };
    if (!finite(initial) || !finite(target) || initial === target || options.enabled === false || root.matchMedia?.("(prefers-reduced-motion: reduce)").matches || typeof root.requestAnimationFrame !== "function") { finish(); return; }
    const duration = 380;
    const start = root.performance.now();
    visible.textContent = format(initial);
    state = { current: initial, frame: null };
    frames.set(element, state);
    function step(now) {
      if (!element.isConnected || frames.get(element) !== state) return;
      const progress = Math.min(1, (now - start) / duration);
      if (progress >= 1 || root.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { finish(); return; }
      state.current = interpolate(initial, target, progress);
      visible.textContent = format(state.current);
      state.frame = root.requestAnimationFrame(step);
    }
    state.frame = root.requestAnimationFrame(step);
  }
  root.AIndaDaVisual = { finite, probability, ease, interpolate, split, comparableDelta, formatProbability, animate };
})(typeof window !== "undefined" ? window : globalThis);
