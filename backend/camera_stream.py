import logging
import threading

from backend.camera_worker import acquire


logger = logging.getLogger(__name__)
STOP_TIMEOUT = 10


class CameraStream:
    def __init__(self, context, interface_id, device_id):
        self._condition = threading.Condition()
        self._state = "starting"
        self._error = None
        self._frame = None
        self._sequence = 0
        self._stopping = False
        self._stop = context.Event()
        self._receiver, sender = context.Pipe(duplex=False)
        self._sender = sender
        self._process = context.Process(
            target=acquire, args=(sender, self._stop, interface_id, device_id),
            daemon=True,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)

    def start(self):
        try:
            self._process.start()
        except Exception:
            self._receiver.close()
            self._sender.close()
            raise
        self._sender.close()
        self._reader.start()

    def _read(self):
        try:
            while True:
                kind, value = self._receiver.recv()
                with self._condition:
                    if kind == "frame":
                        self._frame = value
                        self._sequence += 1
                    elif kind == "state":
                        self._state, self._error = value
                        if self._state != "running":
                            self._frame = None
                    self._condition.notify_all()
        except EOFError:
            pass
        except (OSError, ValueError):
            logger.exception("Camera worker connection failed")
        finally:
            self._process.join()
            self._receiver.close()
            with self._condition:
                if self._process.exitcode != 0:
                    self._state = "error"
                    self._error = f"Camera process exited unexpectedly (code {self._process.exitcode})."
                    logger.error(self._error)
                elif self._state not in ("stopped", "error"):
                    self._state = "stopped" if self._stopping else "error"
                    self._error = None if self._stopping else "Camera process stopped unexpectedly."
                self._frame = None
                self._condition.notify_all()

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
            return {"state": self._state, "error": self._error}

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
