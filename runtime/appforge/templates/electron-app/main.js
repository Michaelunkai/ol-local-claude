// Main process: owns the window and the JSON file on disk. The page never touches Node directly.
const { app, BrowserWindow, ipcMain } = require('electron');
const path = require('node:path');
const fs = require('node:fs');

const dataFile = () => path.join(app.getPath('userData'), 'items.json');

function loadItems() {
  try {
    const data = JSON.parse(fs.readFileSync(dataFile(), 'utf-8'));
    return Array.isArray(data) ? data : [];
  } catch (err) {
    if (err.code !== 'ENOENT') console.error('load failed:', err.message);
    return [];
  }
}

function saveItems(items) {
  if (!Array.isArray(items)) throw new Error('items must be an array');
  fs.mkdirSync(app.getPath('userData'), { recursive: true });
  const tmp = dataFile() + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(items, null, 2), 'utf-8');
  fs.renameSync(tmp, dataFile());
  return true;
}

ipcMain.handle('items:load', () => loadItems());
ipcMain.handle('items:save', (_event, items) => saveItems(items));

function createWindow() {
  const win = new BrowserWindow({
    width: 900,
    height: 700,
    minWidth: 480,
    minHeight: 420,
    title: '__APP_NAME__',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  win.loadFile(path.join(__dirname, 'index.html'));
}

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => app.quit());
