# OCIMA Live Streaming

On Windows, install the Omron Sentech SDK v1.2, then set up dependencies from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --include=dev
```

Run the app with `npm run desktop`. Run `npm run build:electron` to build the Windows installer.
If `tsc` or another npm build tool is missing, run `npm ci --include=dev` again from the repository root.

While the app is running, open `http://localhost:3020` on this computer or `http://<computer-IP>:3020` on the local network. Port 3020 must be free and allowed by the firewall. The app has no authentication: anyone with network access can view streams and control cameras, so use it only on a trusted network.

The root `node_modules` contains the npm workspace dependencies. Generated build files go to `build` and `dist`; installers go to `release`. These folders are not tracked by Git.

Camera settings, order and visibility are saved in `config.json` in the installed user's application-data directory, not in the installer. Hidden cameras remain stopped after restarting the app. Updating an older configuration to version 2 clears its saved camera settings and applies the new defaults; it does not reset the physical cameras. Maximum frame rate and centered framing are enabled by default, and automatic white balance is disabled by default. Region changes require Apply and briefly interrupt the stream.
