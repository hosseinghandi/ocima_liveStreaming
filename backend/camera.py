import hashlib
import logging
import multiprocessing
import threading

from backend.camera_stream import CameraStream
from backend.camera_settings import MIN_PREVIEW_FRAME_RATE, REGION_FIELDS, manual_midpoint
from backend.camera_worker import discover


DISCOVERY_TIMEOUT = 15
DISCOVERY_INTERVAL = 1
logger = logging.getLogger(__name__)


def camera_id(interface_id: str, device_id: str) -> str:
    key = f"{len(interface_id)}:{interface_id}{device_id}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class CameraManager:
    def __init__(self, config):
        self._config = config
        self._context = multiprocessing.get_context("spawn")
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._discovery_lock = threading.Lock()
        self._camera_locks = {}
        self._streams = {}
        self._camera_details = {}
        self._present = set()
        self._attempted = set()
        self._disabled = set()
        self._recovery_attempted = set()
        self._reconnecting = {}
        self._start_errors = {}
        self._discovery_error = None
        self._ready = False
        self._version = 0
        self._stop_monitor = threading.Event()
        self._monitor_thread = threading.Thread(target=self._monitor, daemon=True)

    def start_monitoring(self):
        self._monitor_thread.start()

    def _notify(self):
        with self._changed:
            self._version += 1
            self._changed.notify_all()

    def _monitor(self):
        while not self._stop_monitor.is_set():
            try:
                cameras = self._discover()
            except Exception:
                logger.exception("Camera discovery failed")
                with self._changed:
                    error = "Ricerca telecamere non riuscita. Riprova."
                    if self._discovery_error != error or not self._ready:
                        self._discovery_error = error
                        self._ready = True
                        self._notify()
            else:
                if self._stop_monitor.is_set():
                    break
                with self._changed:
                    present = set(cameras)
                    changed = (
                        self._present != present or self._discovery_error is not None
                        or not self._ready
                        or any(self._camera_details.get(key) != value for key, value in cameras.items())
                    )
                    self._camera_details.update(cameras)
                    try:
                        if self._config.assign_slots(self._layout_key(identifier, info) for identifier, info in cameras.items()):
                            changed = True
                    except OSError:
                        logger.exception("Could not save camera positions")
                    hidden = set(self._config.layout()[1])
                    for identifier in (self._present - present) - self._disabled:
                        self._mark_reconnecting(identifier)
                    self._present = present
                    self._attempted.intersection_update(present)
                    self._recovery_attempted.intersection_update(present)
                    self._discovery_error = None
                    self._ready = True
                    if changed:
                        self._notify()
                    to_start = {identifier for identifier in present - self._attempted - self._disabled
                                if self._layout_key(identifier, cameras[identifier]) not in hidden}
                    for identifier in (self._reconnecting.keys() & present) - self._disabled:
                        if self._layout_key(identifier, cameras[identifier]) in hidden:
                            continue
                        stream = self._streams.get(identifier)
                        lost_stream, sequence = self._reconnecting[identifier]
                        if (stream is not None and stream.latest_frame() is not None
                                and (stream is not lost_stream or stream.frame_sequence() > sequence)):
                            self._reconnecting.pop(identifier)
                        elif stream is None or (stream.status()["state"] in ("stopped", "error") and stream.has_exited()):
                            to_start.add(identifier)
                        elif stream.status()["state"] in ("stopped", "error"):
                            to_start.discard(identifier)
                    self._attempted.update(to_start)
                for identifier in to_start:
                    if self._stop_monitor.is_set():
                        break
                    try:
                        self.start(identifier, automatic=True)
                    except Exception:
                        logger.exception("Could not start camera %s", identifier)
            self._stop_monitor.wait(DISCOVERY_INTERVAL)

    def _discover(self):
        with self._discovery_lock:
            receiver, sender = self._context.Pipe(duplex=False)
            process = self._context.Process(target=discover, args=(sender,), daemon=True)
            try:
                process.start()
                sender.close()
                if not receiver.poll(DISCOVERY_TIMEOUT):
                    raise RuntimeError("Tempo di attesa per la ricerca delle telecamere scaduto.")
                try:
                    kind, result = receiver.recv()
                except EOFError as exc:
                    raise RuntimeError("Il processo di ricerca delle telecamere si è interrotto in modo imprevisto.") from exc
                if kind == "error":
                    raise RuntimeError(f"Ricerca delle telecamere non riuscita: {result}")
                return {
                    camera_id(info["interface_id"], info["device_id"]): info
                    for info in result
                }
            finally:
                sender.close()
                receiver.close()
                if process.pid is not None:
                    process.join(timeout=1)
                    if process.is_alive():
                        process.terminate()
                        process.join()

    def list_cameras(self):
        with self._lock:
            if self._discovery_error is not None:
                raise RuntimeError(self._discovery_error)
            return [
                self._describe_camera(identifier, info)
                for identifier, info in self._camera_details.items()
            ]

    def _describe_camera(self, identifier, info):
        stream = self._streams.get(identifier)
        camera = self._describe(
            identifier, info, stream,
            identifier in self._present and not (stream and stream.is_disconnected()),
        )
        if identifier in self._start_errors:
            camera.update(state="error", error=self._start_errors[identifier])
        return camera

    def wait_for_update(self, version):
        with self._changed:
            self._changed.wait_for(
                lambda: self._version != version or self._stop_monitor.is_set(), timeout=1,
            )
            order, hidden = self._config.layout()
            identifiers = {self._layout_key(identifier, info): identifier for identifier, info in self._camera_details.items()}
            return {
                "cameras": [
                    self._describe_camera(identifier, info)
                    for identifier, info in self._camera_details.items()
                ],
                "loading": not self._ready,
                "error": self._discovery_error,
                "view": self._config.view(),
                "order": [identifiers[key] for key in order if key in identifiers],
                "hidden": [identifiers[key] for key in hidden if key in identifiers],
            }, self._version, not self._stop_monitor.is_set()

    @staticmethod
    def _describe(identifier, info, stream, present):
        return {
            "id": identifier,
            "name": info["name"],
            "serial_number": info["serial_number"],
            "model": info["model"],
            "present": present,
            **(stream.status() if stream else {"state": "stopped", "error": None, "metrics": None}),
        }

    def start(self, identifier, automatic=False, recovering=False):
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                info = self._camera_details.get(identifier)
                if info is not None and self._layout_key(identifier, info) in self._config.layout()[1]:
                    if automatic:
                        return None
                    raise RuntimeError("La telecamera è nascosta. Renderla visibile prima di avviarla.")
                if automatic and (self._stop_monitor.is_set() or identifier not in self._present or identifier in self._disabled):
                    return None
                self._disabled.discard(identifier)
                self._attempted.add(identifier)
                current = self._streams.get(identifier)
                if current is not None and current.status()["state"] in ("starting", "running"):
                    return current
                if not automatic:
                    self._recovery_attempted.discard(identifier)
                info = self._camera_details.get(identifier)
                if info is None:
                    raise KeyError(identifier)
                self._start_errors.pop(identifier, None)
            try:
                if current is not None:
                    current.stop()
                key = self._camera_key(info) if info["serial_number"] else None
                settings = self._config.camera_steps(key) if key else []
                use_default_region = not self._config.has_saved_region(key) if key else True
                with self._lock:
                    if self._stop_monitor.is_set():
                        return None
                    stream = CameraStream(
                        self._context, info["interface_id"], info["device_id"], self._notify,
                        (lambda actual: self._config.save_default_region(key, actual)) if key else None,
                        (lambda actual: self._config.save_camera_changes(key, {"AcquisitionFrameRate": MIN_PREVIEW_FRAME_RATE}, actual)) if key else None,
                        (lambda actual: self._config.save_camera_defaults(key, actual)) if key else None,
                        settings, use_default_region, self._config.modes(key), self._config.manual_values(key) if key else None,
                        lambda: self._recover(identifier, stream), recovering,
                    )
                    stream.start()
                    self._streams[identifier] = stream
                    self._notify()
            except Exception as exc:
                logger.exception("Impossibile avviare la telecamera %s", identifier)
                message = str(exc) if isinstance(exc, ValueError) else "Impossibile avviare la telecamera. Riprovare."
                with self._lock:
                    self._start_errors[identifier] = message
                    self._notify()
                raise RuntimeError(message) from exc
            return stream

    def _mark_reconnecting(self, identifier):
        if identifier not in self._reconnecting:
            stream = self._streams.get(identifier)
            self._reconnecting[identifier] = (stream, stream.frame_sequence() if stream else 0)

    def _recover(self, identifier, stream):
        with self._lock:
            if (self._stop_monitor.is_set() or self._streams.get(identifier) is not stream
                    or identifier in self._disabled):
                return
            if stream.is_disconnected():
                self._mark_reconnecting(identifier)
                return
            if identifier not in self._present or identifier in self._recovery_attempted:
                return
            self._recovery_attempted.add(identifier)

        def restart():
            try:
                self.start(identifier, automatic=True, recovering=True)
            except Exception:
                logger.exception("Automatic camera recovery failed for %s", identifier)

        logger.warning("Camera %s stopped unexpectedly; attempting one recovery", identifier)
        threading.Thread(target=restart, daemon=True).start()

    def get_stream(self, identifier):
        with self._lock:
            return self._streams.get(identifier)

    @staticmethod
    def _camera_key(info):
        if not info["serial_number"]:
            raise ValueError("La telecamera non ha un numero di serie; impossibile salvare le impostazioni in sicurezza.")
        return f'{len(info["model"])}:{info["model"]}{info["serial_number"]}'

    def _layout_key(self, identifier, info):
        return self._camera_key(info) if info["serial_number"] else f"id:{identifier}"

    def settings(self, identifier):
        with self._lock:
            stream = self._streams.get(identifier)
            if stream is None:
                raise KeyError(identifier)
        return stream.command("read")

    def white_balance(self, identifier, snapshot=None):
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                stream = self._streams.get(identifier)
                if stream is None:
                    raise KeyError(identifier)
            return stream.command("restore_white_balance" if snapshot is not None else "read_white_balance", snapshot)

    def apply_settings(self, identifier, changes, persist=True):
        if not persist and set(changes) & (REGION_FIELDS | {"RegionSelector", "CenterRegion"}):
            raise ValueError("Le modifiche alla regione richiedono Applica.")
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                stream = self._streams.get(identifier)
                info = self._camera_details.get(identifier)
                if stream is None or info is None:
                    raise KeyError(identifier)
                key = self._camera_key(info)
            effective = dict(changes)
            manual_values = self._config.manual_values(key)
            for mode, manual, manual_mode in (
                ("ExposureAuto", "ExposureTime", "Off"),
                ("GainAuto", "Gain", "Off"),
                ("MaxFrameRate", "AcquisitionFrameRate", False),
            ):
                if mode in changes and changes[mode] == manual_mode and manual in manual_values:
                    effective.setdefault(manual, manual_values[manual])
            result = stream.command("apply", effective)
            actual = result["settings"]
            if persist:
                try:
                    self._config.save_camera_changes(key, effective, actual)
                except Exception as exc:
                    logger.exception("Camera settings applied but could not be saved")
                    raise RuntimeError("Impostazioni applicate, ma il salvataggio è fallito.") from exc
            return result

    def reset_settings(self, identifier):
        with self._lock:
            info = self._camera_details.get(identifier)
            if info is None:
                raise KeyError(identifier)
            key = self._camera_key(info)
        current = self.settings(identifier)
        changes = {"MaxFrameRate": True, "CenterRegion": True}
        for name in ("ExposureAuto", "BalanceWhiteAuto"):
            feature = current.get(name, {})
            if feature.get("available") and feature["type"] == "enum" and "Continuous" in feature["options"]:
                changes[name] = "Continuous"
        gain_mode = current.get("GainAuto", {})
        if gain_mode.get("available") and gain_mode["type"] == "enum" and "Off" in gain_mode["options"]:
            gain = manual_midpoint("Gain", current.get("Gain", {"available": False}))
            if gain is not None:
                changes.update(GainAuto="Off", Gain=gain)
        for name, size in (("Width", 1920), ("Height", 1080)):
            feature = current.get(name, {})
            if feature.get("available") and feature["type"] in ("integer", "float"):
                changes[name] = min(size, feature["max"])
        mode = current.get("RegionMode", {})
        if mode.get("available") and mode["value"] == "Off":
            changes["RegionMode"] = "On"
        self._config.reset_camera(key)
        return self.apply_settings(identifier, changes)

    def set_view(self, view):
        self._config.set_view(view)
        self._notify()

    def set_order(self, identifiers):
        with self._lock:
            if len(set(identifiers)) != len(identifiers) or any(identifier not in self._camera_details for identifier in identifiers):
                raise ValueError("Ordine delle telecamere non valido.")
            keys = [self._layout_key(identifier, self._camera_details[identifier]) for identifier in identifiers]
            self._config.set_order(keys)
            self._notify()

    def set_hidden(self, identifier, hidden):
        with self._lock:
            info = self._camera_details.get(identifier)
            if info is None:
                raise KeyError(identifier)
            self._config.set_hidden(self._layout_key(identifier, info), hidden)
            self._notify()
        if hidden:
            self.stop(identifier)
        else:
            self.start(identifier)

    def stop(self, identifier):
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                stream = self._streams.get(identifier)
                if identifier not in self._camera_details:
                    raise KeyError(identifier)
                self._disabled.add(identifier)
                self._reconnecting.pop(identifier, None)
                self._start_errors.pop(identifier, None)
                self._notify()
            if stream is not None:
                stream.stop()
                with self._lock:
                    del self._streams[identifier]
                    self._notify()

    def close(self):
        self._stop_monitor.set()
        self._notify()
        if self._monitor_thread.ident is not None:
            self._monitor_thread.join()
        with self._lock:
            streams = list(self._streams.values())
            self._streams.clear()
        for stream in streams:
            stream.stop()
