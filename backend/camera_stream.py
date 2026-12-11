import logging
import threading

from backend.camera_settings import FRAME_RATE_LIMIT_WARNING, FRAME_RATE_WARNING
from backend.camera_worker import acquire


logger = logging.getLogger(__name__)
STOP_TIMEOUT = 10
COMMAND_TIMEOUT = 20


class CameraStream:
    def __init__(self, context, interface_id, device_id, on_state_change, on_default_region, on_corrected_rate, on_defaults, settings, use_default_region, modes, manual_values, on_unexpected_exit, recovering=False):
        self._condition = threading.Condition()
        self._state = "starting"
        self._error = None
        self._frame = None
        self._metrics = None
        self._automatic = {}
        self._warning = "La diretta si è interrotta. Ripristino automatico con le impostazioni salvate." if recovering else None
        self._settings_warnings = {}
        self._frame_stalled = False
        self._disconnected = False
        self._sequence = 0
        self._stopping = False
        self._on_state_change = on_state_change
        self._on_default_region = on_default_region
        self._on_corrected_rate = on_corrected_rate
        self._on_defaults = on_defaults
        self._on_unexpected_exit = on_unexpected_exit
        self._was_running = False
        self._startup_error = None
        self._command_lock = threading.Lock()
        self._response = None
        self._command_sequence = 0
        self._pending_command = None
        self._pending_rate_change = False
        self._stop = context.Event()
        self._receiver, sender = context.Pipe(duplex=False)
        self._sender = sender
        command_receiver, self._command_sender = context.Pipe(duplex=False)
        self._command_receiver = command_receiver
        self._process = context.Process(
            target=acquire, args=(sender, command_receiver, self._stop, interface_id, device_id, settings, use_default_region, modes, manual_values),
            daemon=True,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)

    def start(self):
        try:
            self._process.start()
        except Exception:
            self._receiver.close()
            self._sender.close()
            self._command_receiver.close()
            self._command_sender.close()
            raise
        self._sender.close()
        self._command_receiver.close()
        self._reader.start()

    def _read(self):
        try:
            while True:
                kind, value = self._receiver.recv()
                callback = self._on_default_region if kind == "default_region" else self._on_corrected_rate if kind in ("corrected_rate", "adjusted_rate") else self._on_defaults if kind == "initial_settings" else None
                if callback is not None:
                    try:
                        callback(value)
                    except Exception:
                        logger.exception("Could not save startup camera settings")
                        self._startup_error = "Impostazioni della telecamera applicate, ma il salvataggio è fallito."
                        self._stop.set()
                with self._condition:
                    if kind == "frame":
                        self._frame = value
                        self._sequence += 1
                    elif kind == "state":
                        self._state, self._error = ("error", self._startup_error) if self._startup_error else value
                        if self._state == "running":
                            self._was_running = True
                        if self._state != "running":
                            self._frame = None
                            self._metrics = None
                            self._automatic = {}
                    elif kind == "metrics":
                        self._metrics = value
                    elif kind == "automatic":
                        self._automatic = value
                    elif kind == "frame_stalled":
                        self._frame_stalled = value
                        if value:
                            self._metrics = None
                    elif kind == "device_lost":
                        self._disconnected = value
                    elif kind == "settings_warning":
                        name, message = value
                        if message:
                            self._settings_warnings[name] = message
                        else:
                            self._settings_warnings.pop(name, None)
                    elif kind == "response":
                        identifier, success, result = value
                        if identifier == self._pending_command:
                            self._response = (success, result)
                            if success and self._pending_rate_change:
                                self._warning = result["warning"]
                    if kind == "corrected_rate":
                        self._warning = FRAME_RATE_WARNING
                    elif kind == "adjusted_rate":
                        self._warning = FRAME_RATE_LIMIT_WARNING
                    if kind in ("default_region", "corrected_rate", "adjusted_rate", "initial_settings") and self._startup_error:
                        self._state, self._error = "error", self._startup_error
                    self._condition.notify_all()
                if kind in ("state", "metrics", "automatic", "frame_stalled", "device_lost", "settings_warning", "corrected_rate", "adjusted_rate", "response") or (kind in ("default_region", "initial_settings") and self._startup_error):
                    self._on_state_change()
        except EOFError:
            pass
        except (OSError, ValueError):
            logger.exception("Camera worker connection failed")
        finally:
            self._process.join()
            self._receiver.close()
            self._command_sender.close()
            with self._condition:
                if self._process.exitcode != 0:
                    self._state = "error"
                    self._error = f"Camera process exited unexpectedly (code {self._process.exitcode})."
                    logger.error(self._error)
                elif self._state not in ("stopped", "error"):
                    self._state = "stopped" if self._stopping else "error"
                    self._error = None if self._stopping else "Camera process stopped unexpectedly."
                self._frame = None
                self._metrics = None
                self._automatic = {}
                self._frame_stalled = False
                unexpected = self._was_running and not self._stopping
                self._condition.notify_all()
            self._on_state_change()
            if unexpected:
                self._on_unexpected_exit()

    def stop(self):
        with self._condition:
            self._stopping = True
        self._stop.set()
        self._reader.join(STOP_TIMEOUT)
        if self._reader.is_alive():
            logger.error("Camera process did not stop; terminating it")
            self._process.terminate()
            self._reader.join(STOP_TIMEOUT)
            if self._reader.is_alive():
                raise RuntimeError("Camera process could not be stopped.")

    def status(self):
        with self._condition:
            warnings = [self._warning] if self._warning else []
            warnings.extend(self._settings_warnings.values())
            if self._frame_stalled:
                warnings.append("Nessun fotogramma ricevuto dalla telecamera. Verifica della connessione in corso.")
            return {"state": self._state, "error": self._error, "metrics": self._metrics, "warning": " ".join(warnings) or None, "automatic": self._automatic}

    def is_disconnected(self):
        with self._condition:
            return self._disconnected

    def has_exited(self):
        return not self._reader.is_alive()

    def frame_sequence(self):
        with self._condition:
            return self._sequence

    def command(self, action, changes=None):
        with self._command_lock:
            with self._condition:
                if self._state != "running":
                    raise RuntimeError("Camera is not running.")
                self._response = None
                self._command_sequence += 1
                self._pending_command = self._command_sequence
                self._pending_rate_change = action == "apply" and changes is not None and "AcquisitionFrameRate" in changes
                try:
                    self._command_sender.send((self._pending_command, action, changes))
                    completed = self._condition.wait_for(
                        lambda: self._response is not None or self._state in ("stopped", "error"),
                        timeout=COMMAND_TIMEOUT,
                    )
                    if not completed:
                        raise RuntimeError("Camera settings request timed out; camera state may have changed.")
                    if self._response is None:
                        raise RuntimeError(self._error or "Camera stopped while applying settings.")
                    success, value = self._response
                    if not success:
                        raise RuntimeError(value)
                    return value
                finally:
                    self._pending_command = None
                    self._pending_rate_change = False

    def latest_frame(self):
        with self._condition:
            return self._frame if self._state == "running" else None

    def wait_for_frame(self, sequence):
        with self._condition:
            self._condition.wait_for(
                lambda: self._sequence != sequence or self._state in ("stopped", "error"),
                timeout=1,
            )
            if self._state in ("stopped", "error"):
                return None, sequence, False
            return self._frame, self._sequence, True
