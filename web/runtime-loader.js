(() => {
  let worker = null;

  function start(file, canvas, onMessage) {
    if (!window.crossOriginIsolated) throw new Error("This browser tab is not cross-origin isolated; reload after the service worker activates.");
    if (!(file instanceof File)) throw new Error("Select a local VCS ISO first.");
    if (!canvas || typeof canvas.transferControlToOffscreen !== "function") {
      throw new Error("This browser does not support OffscreenCanvas.");
    }
    if (worker) worker.terminate();

    const offscreen = canvas.transferControlToOffscreen();
    worker = new Worker("./runtime-worker.js");
    worker.onmessage = event => onMessage?.(event.data);
    worker.onerror = event => onMessage?.({ type: "error", message: event.message || "Runtime worker failed." });
    worker.postMessage({ type: "start", file, canvas: offscreen }, [offscreen]);
    return worker;
  }

  function stop() {
    worker?.terminate();
    worker = null;
  }

  window.VCSBrowserRuntime = { start, stop };
})();
