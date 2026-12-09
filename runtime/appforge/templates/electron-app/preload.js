// Bridge: the only way the page reaches the main process. Exposes two functions as window.api.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('api', {
  loadItems: () => ipcRenderer.invoke('items:load'),
  saveItems: (items) => ipcRenderer.invoke('items:save', items),
});
