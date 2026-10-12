/* Acceptance-only helper: invoke inside the visible mounted panel, not in Node. */
(function(root) {
  'use strict';
  function start(isVisible) {
    if (typeof isVisible !== 'function' || !isVisible()) throw Error('Visible panel required.');
    let last = performance.now(), hidden = false, stopped = false;
    const gaps = [];
    const timer = setInterval(() => {
      const now = performance.now();
      gaps.push(now - last); last = now;
      hidden = hidden || !isVisible();
    }, 50);
    return {
      stop() {
        if (stopped) throw Error('Heartbeat already stopped.');
        stopped = true; clearInterval(timer);
        const ordered = [...gaps].sort((a,b) => a-b);
        return {ticks:gaps.length, max_gap_ms:ordered.at(-1) || 0,
          p95_gap_ms:ordered[Math.max(0,Math.ceil(ordered.length*.95)-1)] || 0,
          gaps_over_250ms:gaps.filter(gap => gap > 250), visible:!hidden && isVisible()};
      }
    };
  }
  const api = {start};
  if (typeof module !== 'undefined') module.exports = api;
  else root.IMKLargeMediaHeartbeat = api;
})(globalThis);
