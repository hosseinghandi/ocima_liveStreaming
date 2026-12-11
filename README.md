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

Camera settings, order and visibility are saved in `config.json` in the installed user's application-data directory, not in the installer. Uninstalling the app deletes the current user's application data, including these settings; updating the app preserves them. Older uninstallers do not have this cleanup behavior. Hidden cameras remain stopped after restarting the app. To reset app settings, close the app and remove this file; it is recreated on startup without factory-resetting the cameras. Manual choices remain saved. New cameras default to automatic exposure and white balance and manual gain at the middle of its supported range, when supported; maximum frame rate and centered framing are also enabled by default. Region changes require Apply and briefly interrupt the stream. Each camera gets a fixed slot the first time it is seen, kept across restarts and reorders. In the camera settings, "Ripristina predefiniti" restores the defaults above and applies them immediately.

Automatic exposure and gain display the camera's live readings; maximum frame-rate mode uses the camera's current limit. Manual exposure, gain and frame-rate values are stored separately and restored when manual mode is selected. Where no manual value exists, the initial value is the middle of the supported slider range, respecting camera increments and app limits. A manual frame rate or long exposure can reduce the achievable frame rate.
