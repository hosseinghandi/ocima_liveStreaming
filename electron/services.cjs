const { spawn } = require("node:child_process")
const fs = require("node:fs")
const http = require("node:http")
const net = require("node:net")
const os = require("node:os")
const path = require("node:path")

const root = path.resolve(__dirname, "..")
const frontend = path.join(root, "frontend")
const children = []
let shuttingDown = false
let viteCache
let controlServer
let controlSocket

function availablePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer()
    server.once("error", reject)
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address()
      server.close(() => resolve(port))
    })
  })
}

function launch(name, executable, args, options, onFailure) {
  const child = spawn(executable, args, { ...options, stdio: ["pipe", "pipe", "pipe"], windowsHide: true })
  children.push(child)
  let details = ""
  child.stdout.on("data", (chunk) => process.stdout.write(`[${name}] ${chunk}`))
  child.stderr.on("data", (chunk) => {
    details = (details + chunk.toString()).slice(-4000)
    process.stderr.write(`[${name}] ${chunk}`)
  })
  child.on("error", (error) => {
    if (!shuttingDown) onFailure(new Error(`${name}: ${error.message}`))
  })
  child.on("exit", (code) => {
    if (!shuttingDown) onFailure(new Error(`${name} si è arrestato (codice ${code}).\n${details}`))
  })
  return child
}

function waitFor(url, child) {
  return new Promise((resolve, reject) => {
    const deadline = Date.now() + 30000
    let timer
    let request
    const cleanup = () => {
      clearTimeout(timer)
      child.removeListener("exit", exited)
      child.removeListener("error", failed)
    }
    const failed = (error) => { cleanup(); reject(error) }
    const exited = () => failed(new Error(`Il servizio ${url} si è arrestato durante l'avvio.`))
    child.once("exit", exited)
    child.once("error", failed)
    function check() {
      request = http.get(url, (response) => {
        response.resume()
        if (response.statusCode === 200) { cleanup(); resolve(); return }
        retry()
      })
      request.setTimeout(1000, () => request.destroy())
      request.on("error", retry)
    }
    function retry() {
      if (Date.now() >= deadline) {
        failed(new Error(`Timeout durante l'avvio di ${url}.`))
      } else {
        timer = setTimeout(check, 250)
      }
    }
    check()
  })
}

async function startServices(onFailure, userData, isPackaged = false) {
  controlServer = net.createServer((socket) => {
    if (controlSocket) { socket.destroy(); return }
    controlSocket = socket
    socket.on("error", (error) => {
      if (!shuttingDown) onFailure(new Error(`Connessione backend interrotta: ${error.message}`))
    })
  })
  await new Promise((resolve, reject) => {
    controlServer.once("error", reject)
    controlServer.listen(0, "127.0.0.1", resolve)
  })
  const controlPort = controlServer.address().port
  const backendPort = await availablePort()
  let frontendPort = await availablePort()
  while (frontendPort === backendPort) frontendPort = await availablePort()
  const backendExecutable = isPackaged
    ? path.join(process.resourcesPath, "backend", "ocima-backend.exe")
    : path.join(root, ".venv", "Scripts", "python.exe")
  const backendArgs = isPackaged
    ? ["--port", String(backendPort), "--control-port", String(controlPort)]
    : ["-m", "backend.desktop", "--port", String(backendPort), "--control-port", String(controlPort)]
  const backend = launch("Backend", backendExecutable, backendArgs, {
    cwd: isPackaged ? userData : root,
    env: {
      ...process.env,
      OCIMA_CONFIG_DIR: userData,
      ...(isPackaged ? { OCIMA_FRONTEND_DIR: path.join(process.resourcesPath, "frontend") } : {}),
    },
  }, onFailure)
  await waitFor(`http://127.0.0.1:${backendPort}/api/health`, backend)
  if (shuttingDown) throw new Error("Avvio interrotto.")
  if (isPackaged) return `http://127.0.0.1:${backendPort}`
  viteCache = fs.mkdtempSync(path.join(os.tmpdir(), "ocima-vite-"))
  const vite = launch("Frontend", process.execPath, [path.join(frontend, "node_modules", "vite", "bin", "vite.js"), "--host", "127.0.0.1", "--port", String(frontendPort), "--strictPort", "--bypass-lock"], {
    cwd: frontend,
    env: { ...process.env, ELECTRON_RUN_AS_NODE: "1", OCIMA_BACKEND_PORT: String(backendPort), OCIMA_VITE_CACHE: viteCache },
  }, onFailure)
  const url = `http://127.0.0.1:${frontendPort}`
  await waitFor(`${url}/`, vite)
  return url
}

async function stopServices() {
  shuttingDown = true
  if (controlSocket) controlSocket.end()
  if (controlServer) controlServer.close()
  await Promise.all(children.map((child) => new Promise((resolve) => {
    if (child.exitCode !== null || child.signalCode !== null || !child.pid) { resolve(); return }
    const timer = setTimeout(() => {
      console.error(`Il processo ${child.pid} non si è arrestato in tempo; arresto forzato.`)
      if (process.platform === "win32") {
        const killer = spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" })
        killer.on("error", (error) => { console.error("Impossibile arrestare il processo:", error); resolve() })
        killer.on("exit", () => resolve())
      } else {
        child.kill()
      }
    }, 60000)
    child.once("exit", () => { clearTimeout(timer); resolve() })
    child.stdin.end()
    if (child !== children[0]) child.kill()
  })))
  if (viteCache) fs.rmSync(viteCache, { recursive: true, force: true })
}

module.exports = { startServices, stopServices }
