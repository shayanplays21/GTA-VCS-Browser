let started = false;

self.onmessage = event => {
  if (started || event.data?.type !== "start") return;
  started = true;

  const { file, canvas } = event.data;
  if (!file || !canvas) {
    self.postMessage({ type: "error", message: "The game image or OffscreenCanvas was not provided." });
    return;
  }

  self.Module = {
    canvas,
    mainScriptUrlOrBlob: new URL("./runtime/vcs.js", self.location.href).href,
    locateFile: (path, prefix) => new URL("./runtime/" + path, self.location.href).href,
    arguments: ["/disc/" + file.name],
    print: (...args) => self.postMessage({ type: "log", message: args.join(" ") }),
    printErr: (...args) => self.postMessage({ type: "log", message: args.join(" ") }),
    onAbort: reason => self.postMessage({ type: "error", message: String(reason) }),
    preRun: [() => {
      try {
        // WORKERFS is read-only and reads the selected File lazily; the ISO is never copied into Wasm memory.
        FS.mkdir("/disc");
        FS.mount(WORKERFS, { files: [file] }, "/disc");

        // Saves and memory-card data persist in IndexedDB.
        FS.mkdir("/userdata");
        FS.mount(IDBFS, {}, "/userdata");
        ENV.XDG_DATA_HOME = "/userdata";

        addRunDependency("vcs-idbfs");
        FS.syncfs(true, error => {
          if (error) self.postMessage({ type: "error", message: "Could not restore browser saves: " + error });
          removeRunDependency("vcs-idbfs");
        });
      } catch (error) {
        self.postMessage({ type: "error", message: "Browser filesystem setup failed: " + error });
        throw error;
      }
    }],
    onRuntimeInitialized: () => self.postMessage({ type: "runtime-ready" })
  };

  try {
    importScripts("./runtime/vcs.js");
  } catch (error) {
    self.postMessage({ type: "error", message: "Could not load the WebAssembly runtime: " + error });
  }
};
