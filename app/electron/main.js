const { app, BrowserWindow, ipcMain } = require("electron");
const path = require("path");
const { spawn } = require("child_process");
const http = require("http");

const PORT = 8765;
const ROOT = path.join(__dirname, "..");
const BACKEND_DIR = path.join(ROOT, "backend");
let backendProc = null;
let win = null;

function healthy(timeoutMs = 2000) {
  return new Promise((resolve) => {
    const req = http.get({ host: "127.0.0.1", port: PORT, path: "/api/health", timeout: timeoutMs }, (res) => {
      resolve(res.statusCode === 200);
      res.resume();
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => { req.destroy(); resolve(false); });
  });
}

async function waitForBackend(seconds = 40) {
  const deadline = Date.now() + seconds * 1000;
  while (Date.now() < deadline) {
    if (await healthy()) return true;
    await new Promise((r) => setTimeout(r, 800));
  }
  return false;
}

function startBackend() {
  const py = path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe");
  backendProc = spawn(py, ["-m", "uvicorn", "rea_api.main:app", "--host", "127.0.0.1", "--port", String(PORT)], {
    cwd: BACKEND_DIR, stdio: "ignore", windowsHide: true,
  });
  backendProc.on("error", (e) => console.error("backend spawn failed", e));
}

async function createWindow() {
  const ok = await healthy();
  if (!ok) startBackend();
  await waitForBackend();
  win = new BrowserWindow({
    width: 1680, height: 1000, minWidth: 1200, minHeight: 760,
    frame: false, backgroundColor: "#131315", show: false,
    title: "PixCake REA Studio",
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, nodeIntegration: false },
  });
  win.setMenuBarVisibility(false);
  const devUrl = process.env.REA_DEV_URL;
  if (!devUrl) await win.webContents.session.clearCache();
  await win.loadURL(devUrl || `http://127.0.0.1:${PORT}/`);
  win.once("ready-to-show", () => win.show());
  win.on("closed", () => { win = null; });
}

ipcMain.handle("win:minimize", () => win && win.minimize());
ipcMain.handle("win:maximize", () => {
  if (!win) return;
  if (win.isMaximized()) win.unmaximize(); else win.maximize();
});
ipcMain.handle("win:close", () => win && win.close());

app.whenReady().then(createWindow);

app.on("window-all-closed", () => {
  if (backendProc && backendProc.pid) {
    try { backendProc.kill(); } catch (_) {}
  }
  app.quit();
});

app.on("activate", () => { if (!win) createWindow(); });
