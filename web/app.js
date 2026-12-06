const picker = document.querySelector("#game-file");
const status = document.querySelector("#file-status");
const playButton = document.querySelector("#play-game");
const stopButton = document.querySelector("#stop-game");
const runtimeStatus = document.querySelector("#runtime-status");
const gameStage = document.querySelector("#game-stage");
const gameCanvas = document.querySelector("#game-canvas");
const touchControls = document.querySelector("#touch-controls");
let verifiedFile = null;
const EXPECTED_BOOT = "SLUS_215.90";
const EXPECTED_SHA1 = "d1832508caf0990c2291c0f255c96a889cce9f88";
const SECTOR = 2048;

function u32(view, offset) {
  return view.getUint32(offset, true);
}

async function readSlice(file, offset, length) {
  if (offset < 0 || length < 0 || offset + length > file.size) {
    throw new Error("The ISO contains an out-of-range directory or file entry.");
  }
  return new DataView(await file.slice(offset, offset + length).arrayBuffer());
}

async function readText(file, lba, size) {
  const bytes = await file.slice(lba * SECTOR, lba * SECTOR + size).arrayBuffer();
  return new TextDecoder("ascii").decode(bytes);
}

async function findIsoFile(file, target) {
  const pvd = await readSlice(file, 16 * SECTOR, SECTOR);
  if (pvd.getUint8(0) !== 1 ||
      String.fromCharCode(...new Uint8Array(pvd.buffer, 1, 5)) !== "CD001") {
    throw new Error("This is not a readable ISO 9660 disc image.");
  }

  const root = 156;
  const rootLba = u32(pvd, root + 2);
  const rootSize = u32(pvd, root + 10);
  const pending = [{ lba: rootLba, size: rootSize }];
  const visited = new Set();
  let directoriesRead = 0;

  while (pending.length) {
    const dir = pending.pop();
    const key = dir.lba + ":" + dir.size;
    if (visited.has(key)) continue;
    visited.add(key);
    if (++directoriesRead > 4096) throw new Error("The ISO directory tree is unexpectedly large.");
    if (dir.size > 64 * 1024 * 1024) throw new Error("An ISO directory is too large to inspect safely.");

    const bytes = new Uint8Array(await file.slice(
      dir.lba * SECTOR, dir.lba * SECTOR + dir.size
    ).arrayBuffer());
    let pos = 0;
    while (pos < bytes.length) {
      const length = bytes[pos];
      if (length === 0) {
        pos = (Math.floor(pos / SECTOR) + 1) * SECTOR;
        continue;
      }
      if (length < 34 || pos + length > bytes.length) {
        throw new Error("The ISO has a malformed directory record.");
      }
      const record = new DataView(bytes.buffer, bytes.byteOffset + pos, length);
      const nameLength = record.getUint8(32);
      if (33 + nameLength > length) throw new Error("The ISO has a malformed filename.");
      const rawName = new TextDecoder("ascii").decode(
        new Uint8Array(bytes.buffer, bytes.byteOffset + pos + 33, nameLength)
      );
      const name = rawName.split(";")[0].toUpperCase();
      const lba = u32(record, 2);
      const size = u32(record, 10);
      const isDirectory = (record.getUint8(25) & 2) !== 0;
      if (name === target.toUpperCase() && !isDirectory) return { lba, size };
      if (isDirectory && name !== "\u0000" && name !== "\u0001") pending.push({ lba, size });
      pos += length;
    }
  }
  return null;
}

async function verifyVcsIso(file) {
  if (!file || file.size < 17 * SECTOR) throw new Error("The selected file is too small to be a DVD ISO.");
  const systemCnf = await findIsoFile(file, "SYSTEM.CNF");
  if (!systemCnf) throw new Error("No SYSTEM.CNF was found. This does not look like a supported PS2 game disc.");

  const config = await readText(file, systemCnf.lba, Math.min(systemCnf.size, 4096));
  const bootLine = config.split(/\r?\n/).find(line => /^\s*BOOT2\s*=/i.test(line));
  const boot = bootLine?.split(/[\\/]/).pop()?.split(";")[0].trim().toUpperCase();
  if (boot !== EXPECTED_BOOT) {
    if (boot === "SLES_546.22") throw new Error("This is the European release. The current recompilation supports the USA disc (SLUS_215.90) only.");
    throw new Error("Wrong game version. Expected the USA Vice City Stories executable SLUS_215.90; found " + (boot || "no BOOT2 entry") + ".");
  }

  const elf = await findIsoFile(file, EXPECTED_BOOT);
  if (!elf) throw new Error("SYSTEM.CNF points to SLUS_215.90, but that executable is missing.");
  if (elf.size > 64 * 1024 * 1024) throw new Error("The game executable is unexpectedly large.");
  status.textContent = "Checking the game executable locally…";
  const digest = await crypto.subtle.digest("SHA-1", await file.slice(
    elf.lba * SECTOR, elf.lba * SECTOR + elf.size
  ).arrayBuffer());
  const sha1 = [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, "0")).join("");
  if (sha1 !== EXPECTED_SHA1) throw new Error("The disc has the right title ID, but its executable hash does not match the supported USA v1.00 build.");
  return { boot, executableBytes: elf.size };
}

async function hasLocalRuntime() {
  try {
    const [js, wasm] = await Promise.all([
      fetch("./runtime/vcs.js", { method: "HEAD", cache: "no-store" }),
      fetch("./runtime/vcs.wasm", { method: "HEAD", cache: "no-store" })
    ]);
    return js.ok && wasm.ok;
  } catch {
    return false;
  }
}

picker.addEventListener("change", async () => {
  const file = picker.files?.[0];
  verifiedFile = null;
  playButton.disabled = true;
  if (!file) {
    status.textContent = "No file selected.";
    runtimeStatus.textContent = "Select a supported ISO to continue.";
    return;
  }
  status.textContent = "Inspecting ISO structure locally…";
  runtimeStatus.textContent = "Checking for the private WebAssembly runtime…";
  try {
    const result = await verifyVcsIso(file);
    verifiedFile = file;
    status.textContent = `Verified: supported GTA Vice City Stories USA v1.00 · ${(file.size / 1024 ** 3).toFixed(2)} GB · executable ${result.boot}. The file stayed on this device.`;
    const available = await hasLocalRuntime();
    if (!available) {
      runtimeStatus.textContent = "ISO verified. Build your private runtime with porting/emscripten/build_browser.py; the game binary is not hosted in this repository.";
    } else if (!window.crossOriginIsolated) {
      runtimeStatus.textContent = "The isolation service worker is activating. Reload the page, select the ISO again, then launch.";
    } else {
      runtimeStatus.textContent = "Private runtime found. Ready to launch.";
      playButton.disabled = false;
    }
  } catch (error) {
    status.textContent = "ISO check failed: " + error.message;
    runtimeStatus.textContent = "Choose a supported USA v1.00 disc image.";
  }
});

touchControls.querySelectorAll("[data-vcs-key]").forEach(button => {
  const key = Number(button.dataset.vcsKey);
  const press = event => {
    event.preventDefault();
    button.setPointerCapture?.(event.pointerId);
    window.VCSBrowserRuntime?.pressKey(key, button);
  };
  const release = event => {
    event.preventDefault();
    window.VCSBrowserRuntime?.releaseKey(key, button);
  };
  button.addEventListener("pointerdown", press);
  button.addEventListener("pointerup", release);
  button.addEventListener("pointercancel", release);
  button.addEventListener("lostpointercapture", release);
  button.addEventListener("contextmenu", event => event.preventDefault());
});

playButton.addEventListener("click", () => {
  if (!verifiedFile || !window.crossOriginIsolated || !window.VCSBrowserRuntime) return;
  playButton.disabled = true;
  gameStage.hidden = false;
  touchControls.hidden = false;
  runtimeStatus.textContent = "Starting the native recompilation in a browser worker…";
  try {
    window.VCSBrowserRuntime.start(verifiedFile, gameCanvas, message => {
      if (message.type === "runtime-ready") {
        runtimeStatus.textContent = "WebAssembly runtime initialized. Loading Vice City Stories…";
        stopButton.hidden = false;
      } else if (message.type === "runtime-exited") {
        runtimeStatus.textContent = "Game closed and save data synchronized to this browser. Reload the page to play again.";
        touchControls.hidden = true;
        stopButton.hidden = true;
      } else if (message.type === "error") {
        runtimeStatus.textContent = "Runtime error: " + message.message + " Reload the page before retrying.";
        touchControls.hidden = true;
        stopButton.hidden = true;
        playButton.disabled = true;
      }
    });
  } catch (error) {
    runtimeStatus.textContent = "Could not start the runtime: " + error.message + " Reload the page before retrying.";
    playButton.disabled = true;
  }
});

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  let isolationReloaded = false;
  const reloadForIsolation = () => {
    if (window.crossOriginIsolated || isolationReloaded || sessionStorage.getItem("vcs-coi-reload") === "1") return;
    isolationReloaded = true;
    sessionStorage.setItem("vcs-coi-reload", "1");
    location.reload();
  };
  navigator.serviceWorker.addEventListener("controllerchange", reloadForIsolation);
  window.addEventListener("load", async () => {
    try {
      await navigator.serviceWorker.register("./sw.js");
      await navigator.serviceWorker.ready;
      if (!window.crossOriginIsolated && navigator.serviceWorker.controller) reloadForIsolation();
      if (window.crossOriginIsolated) sessionStorage.removeItem("vcs-coi-reload");
    } catch (error) {
      console.warn("Cross-origin isolation service worker could not start:", error);
    }
  });
}

stopButton.addEventListener("click", () => {
  stopButton.disabled = true;
  runtimeStatus.textContent = "Closing the game and saving to IndexedDB…";
  window.VCSBrowserRuntime?.stop();
});
