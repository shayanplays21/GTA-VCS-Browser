const picker = document.querySelector("#game-file");
const status = document.querySelector("#file-status");

picker.addEventListener("change", () => {
  const file = picker.files && picker.files[0];
  if (!file) {
    status.textContent = "No file selected.";
    return;
  }
  const size = (file.size / (1024 ** 3)).toFixed(2);
  status.textContent = `Selected locally: ${file.name} · ${size} GB. The game runtime is not connected yet; this file has not been read or uploaded.`;
});

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  });
}