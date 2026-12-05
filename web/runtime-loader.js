(() => {
  let worker = null;
  const keySources = new Map();

  function sendKey(key, down) {
    if (!worker) return;
    let sources = keySources.get(key);
    if (!sources) {
      sources = new Set();
      keySources.set(key, sources);
    }
    const wasDown = sources.size > 0;
    if (down) sources.add(sendKey.source);
    else sources.delete(sendKey.source);
    const isDown = sources.size > 0;
    if (isDown !== wasDown) worker.postMessage({ type: "key", key, down: isDown ? 1 : 0 });
    if (!isDown) keySources.delete(key);
  }

  function keyFromEvent(event) {
    const code = event.code || "";
    if (code.startsWith("Key") && code.length === 4) return code.charCodeAt(3);
    if (code.startsWith("Digit") && code.length === 6) return code.charCodeAt(5);
    const named = {
      Space: 32, Escape: 256, Enter: 257, Tab: 258, Backspace: 259,
      ArrowRight: 262, ArrowLeft: 263, ArrowDown: 264, ArrowUp: 265,
      ShiftLeft: 340, ShiftRight: 344, ControlLeft: 341, ControlRight: 345,
      AltLeft: 342, AltRight: 346
    };
    return named[code] ?? null;
  }

  const keyboardSource = {};
  function onKeyDown(event) {
    if (event.target?.closest?.("input, textarea, select")) return;
    const key = keyFromEvent(event);
    if (key === null) return;
    event.preventDefault();
    if (event.repeat) return;
    sendKey.source = keyboardSource;
    sendKey(key, true);
  }

  function onKeyUp(event) {
    const key = keyFromEvent(event);
    if (key === null) return;
    event.preventDefault();
    sendKey.source = keyboardSource;
    sendKey(key, false);
  }

  function releaseAll() {
    if (!worker) return;
    for (const key of keySources.keys())
      worker.postMessage({ type: "key", key, down: 0 });
    keySources.clear();
  }

  function start(file, canvas, onMessage) {
    if (!window.crossOriginIsolated) throw new Error("This browser tab is not cross-origin isolated; reload after the service worker activates.");
    if (!(file instanceof File)) throw new Error("Select a local VCS ISO first.");
    if (!canvas || typeof canvas.transferControlToOffscreen !== "function") {
      throw new Error("This browser does not support OffscreenCanvas.");
    }
    if (worker) worker.terminate();
    keySources.clear();

    const offscreen = canvas.transferControlToOffscreen();
    worker = new Worker("./runtime-worker.js");
    worker.onmessage = event => onMessage?.(event.data);
    worker.onerror = event => onMessage?.({ type: "error", message: event.message || "Runtime worker failed." });
    window.addEventListener("keydown", onKeyDown, true);
    window.addEventListener("keyup", onKeyUp, true);
    window.addEventListener("blur", releaseAll);
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) releaseAll();
    });
    worker.postMessage({ type: "start", file, canvas: offscreen }, [offscreen]);
    return worker;
  }

  function pressKey(key, source) {
    sendKey.source = source;
    sendKey(key, true);
  }

  function releaseKey(key, source) {
    sendKey.source = source;
    sendKey(key, false);
  }

  function stop() {
    releaseAll();
    window.removeEventListener("keydown", onKeyDown, true);
    window.removeEventListener("keyup", onKeyUp, true);
    window.removeEventListener("blur", releaseAll);
    worker?.terminate();
    worker = null;
  }

  window.VCSBrowserRuntime = { start, stop, pressKey, releaseKey };
})();
