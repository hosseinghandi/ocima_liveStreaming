import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from backend.camera import CameraManager
from backend.sdk_path import find_sdk_path


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.environ["STAPI_BIN_PATH_V1_2"] = find_sdk_path()
    app.state.cameras = CameraManager()
    try:
        yield
    finally:
        app.state.cameras.close()


app = FastAPI(title="Sentech camera backend", lifespan=lifespan)
logger = logging.getLogger(__name__)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/cameras")
def list_cameras(request: Request):
    try:
        return request.app.state.cameras.list_cameras()
    except RuntimeError as exc:
        logger.exception("Camera discovery failed")
        raise HTTPException(status_code=503, detail="Ricerca telecamere non riuscita. Riprova.") from exc


@app.post("/api/cameras/{camera_id}/start")
def start_camera(camera_id: str, request: Request):
    try:
        stream = request.app.state.cameras.start(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Camera not found.")
    return stream.status()


@app.post("/api/cameras/{camera_id}/stop")
def stop_camera(camera_id: str, request: Request):
    try:
        request.app.state.cameras.stop(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Camera stream not found.")
    return {"state": "stopped"}


def mjpeg_frames(stream):
    sequence = 0
    while True:
        frame, next_sequence, active = stream.wait_for_frame(sequence)
        if not active:
            return
        if frame is None or next_sequence == sequence:
            continue
        sequence = next_sequence
        yield (
            b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
            + str(len(frame)).encode("ascii")
            + b"\r\n\r\n"
            + frame
            + b"\r\n"
        )


@app.get("/api/cameras/{camera_id}/stream")
def stream_camera(camera_id: str, request: Request):
    stream = request.app.state.cameras.get_stream(camera_id)
    if stream is None:
        raise HTTPException(status_code=404, detail="Camera stream not found. Start it first.")
    status = stream.status()
    if status["state"] not in ("starting", "running"):
        raise HTTPException(status_code=409, detail=status)
    return StreamingResponse(
        mjpeg_frames(stream),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/cameras/{camera_id}/frame")
def camera_frame(camera_id: str, request: Request):
    stream = request.app.state.cameras.get_stream(camera_id)
    if stream is None:
        raise HTTPException(status_code=404, detail="Camera stream not found.")
    frame = stream.latest_frame()
    if frame is None:
        raise HTTPException(status_code=503, detail="Camera frame not available.")
    return Response(frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
