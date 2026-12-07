import hashlib
import multiprocessing
import threading

from backend.camera_stream import CameraStream
from backend.camera_worker import discover


DISCOVERY_TIMEOUT = 15


def camera_id(interface_id: str, device_id: str) -> str:
    key = f"{len(interface_id)}:{interface_id}{device_id}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class CameraManager:
    def __init__(self):
        self._context = multiprocessing.get_context("spawn")
        self._lock = threading.RLock()
        self._discovery_lock = threading.Lock()
        self._camera_locks = {}
        self._streams = {}
        self._camera_details = {}

    def _discover(self):
        with self._discovery_lock:
            receiver, sender = self._context.Pipe(duplex=False)
            process = self._context.Process(target=discover, args=(sender,), daemon=True)
            try:
                process.start()
                sender.close()
                if not receiver.poll(DISCOVERY_TIMEOUT):
                    raise RuntimeError("Camera discovery timed out.")
                try:
                    kind, result = receiver.recv()
                except EOFError as exc:
                    raise RuntimeError("Camera discovery process exited unexpectedly.") from exc
                if kind == "error":
                    raise RuntimeError(f"Camera discovery failed: {result}")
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
        cameras = self._discover()
        with self._lock:
            for identifier, info in cameras.items():
                self._camera_details[identifier] = info
            return [
                self._describe(identifier, info, self._streams.get(identifier), identifier in cameras)
                for identifier, info in self._camera_details.items()
            ]

    @staticmethod
    def _describe(identifier, info, stream, present):
        return {
            "id": identifier,
            "name": info["name"],
            "serial_number": info["serial_number"],
            "model": info["model"],
            "present": present,
            **(stream.status() if stream else {"state": "stopped", "error": None}),
        }

    def start(self, identifier):
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                current = self._streams.get(identifier)
                if current is not None and current.status()["state"] in ("starting", "running"):
                    return current
                info = self._camera_details.get(identifier)
                if info is None:
                    raise KeyError(identifier)
            if current is not None:
                current.stop()
            stream = CameraStream(self._context, info["interface_id"], info["device_id"])
            stream.start()
            with self._lock:
                self._streams[identifier] = stream
            return stream

    def get_stream(self, identifier):
        with self._lock:
            return self._streams.get(identifier)

    def stop(self, identifier):
        with self._lock:
            camera_lock = self._camera_locks.setdefault(identifier, threading.Lock())
        with camera_lock:
            with self._lock:
                stream = self._streams.get(identifier)
                if stream is None:
                    raise KeyError(identifier)
                del self._streams[identifier]
            stream.stop()

    def close(self):
        with self._lock:
            streams = list(self._streams.values())
            self._streams.clear()
        for stream in streams:
            stream.stop()
