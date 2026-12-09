const { app, BrowserWindow, dialog } = require("electron")
const { startServices, stopServices } = require("./services.cjs")

let quitting = false
let mainWindow

async function quit() {
  if (quitting) return
  quitting = true
  try {
    await stopServices()
  } catch (error) {
    console.error(error)
    dialog.showErrorBox("Errore di arresto", error.message)
  } finally {
    app.quit()
  }
}

function fail(error) {
  if (quitting) return
  console.error(error)
  dialog.showErrorBox("Errore di avvio", error.message)
  void quit()
}

app.whenReady().then(async () => {
  try {
    const url = await startServices(fail, app.getPath("userData"), app.isPackaged)
    if (quitting) return
    mainWindow = new BrowserWindow({
      width: 1440,
      height: 900,
      minWidth: 800,
      minHeight: 600,
      title: "OCIMA Live Streaming",
      webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
    })
    mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }))
    mainWindow.webContents.on("will-navigate", (event, url) => {
      if (new URL(url).origin !== new URL(mainWindow.webContents.getURL()).origin) event.preventDefault()
    })
    await mainWindow.loadURL(url)
  } catch (error) {
    fail(error)
  }
})

app.on("window-all-closed", () => { void quit() })
app.on("before-quit", (event) => {
  if (!quitting) { event.preventDefault(); void quit() }
})
