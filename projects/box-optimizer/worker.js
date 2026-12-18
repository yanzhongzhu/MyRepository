/* Worker：在后台跑 24 方案优化，避免阻塞 UI */
importScripts("optimizer.js");

self.onmessage = function (e) {
  var d = e.data;
  try {
    var result = BoxOptimizer.optimize(
      d.products,
      d.weightLimit,
      d.volumeLimit,
      d.minRate,
      function (done, total) {
        self.postMessage({ type: "progress", done: done, total: total });
      }
    );
    self.postMessage({ type: "done", result: result });
  } catch (err) {
    self.postMessage({ type: "error", message: (err && err.message) || String(err) });
  }
};
