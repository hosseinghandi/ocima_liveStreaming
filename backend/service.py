import asyncio
import os
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.camera import CameraManager
from backend.config import ConfigStore
from backend.sdk_path import find_sdk_path


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.environ["STAPI_BIN_PATH_V1_2"] = find_sdk_path()
    user_data = os.environ.get("OCIMA_CONFIG_DIR")
    if not user_data:
        user_data = str(Path(os.environ.get("APPDATA", Path.home() / ".config")) / "ocima-live-streaming")
    app.state.cameras = CameraManager(ConfigStore(user_data))
    app.state.cameras.start_monitoring()
    try:
        yield
    finally:
        app.state.cameras.close()


app = FastAPI(title="Sentech camera backend", lifespan=lifespan)
logger = logging.getLogger(__name__)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    logger.warning("Richiesta non valida %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=422, content={"detail": "La richiesta contiene dati non validi."})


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
        raise HTTPException(status_code=404, detail="Telecamera non trovata.")
    except (OSError, RuntimeError) as exc:
        logger.exception("Impossibile avviare la telecamera")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, RuntimeError) else "Impossibile avviare la telecamera.") from exc
    return stream.status()


@app.post("/api/cameras/{camera_id}/stop")
def stop_camera(camera_id: str, request: Request):
    try:
        request.app.state.cameras.stop(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError) as exc:
        logger.exception("Impossibile arrestare la telecamera")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, RuntimeError) else "Impossibile arrestare la telecamera.") from exc
    return {"state": "stopped"}


class CameraSettingsRequest(BaseModel):
    changes: dict[str, bool | int | float | str]


class ViewRequest(BaseModel):
    view: Literal["grid", "list"]


class OrderRequest(BaseModel):
    cameras: list[str]


class VisibilityRequest(BaseModel):
    hidden: bool


class WhiteBalanceSnapshot(BaseModel):
    selector: str
    ratios: dict[str, int | float]


@app.get("/api/cameras/{camera_id}/settings")
def camera_settings(camera_id: str, request: Request):
    try:
        return request.app.state.cameras.settings(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError) as exc:
        logger.exception("Could not read camera settings")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, RuntimeError) else "Impossibile leggere le impostazioni della telecamera.") from exc


@app.post("/api/cameras/{camera_id}/white-balance/capture")
def read_white_balance(camera_id: str, request: Request):
    try:
        return request.app.state.cameras.white_balance(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not capture white balance")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Impossibile acquisire il bilanciamento del bianco.") from exc


@app.post("/api/cameras/{camera_id}/white-balance")
def reset_white_balance(camera_id: str, body: WhiteBalanceSnapshot, request: Request):
    try:
        return request.app.state.cameras.white_balance(camera_id, body.model_dump())
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not restore white balance")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Impossibile ripristinare il bilanciamento del bianco.") from exc


@app.post("/api/cameras/{camera_id}/settings")
def set_camera_settings(camera_id: str, body: CameraSettingsRequest, request: Request):
    try:
        return request.app.state.cameras.apply_settings(camera_id, body.changes)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not apply camera settings")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Impossibile applicare le impostazioni della telecamera.") from exc


@app.post("/api/cameras/{camera_id}/settings/reset")
def reset_camera_settings(camera_id: str, request: Request):
    try:
        return request.app.state.cameras.reset_settings(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not reset camera settings")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Impossibile ripristinare le impostazioni predefinite.") from exc


@app.post("/api/cameras/{camera_id}/settings/preview")
def preview_camera_settings(camera_id: str, body: CameraSettingsRequest, request: Request):
    try:
        return request.app.state.cameras.apply_settings(camera_id, body.changes, persist=False)
    except KeyError:
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not preview camera settings")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, (RuntimeError, ValueError)) else "Impossibile applicare l'anteprima delle impostazioni.") from exc


@app.put("/api/cameras/view")
def set_camera_view(body: ViewRequest, request: Request):
    try:
        request.app.state.cameras.set_view(body.view)
    except OSError as exc:
        logger.exception("Could not save camera view")
        raise HTTPException(status_code=500, detail="Impossibile salvare la vista.") from exc
    return {"view": body.view}


@app.put("/api/cameras/order")
def set_camera_order(body: OrderRequest, request: Request):
    try:
        request.app.state.cameras.set_order(body.cameras)
    except (OSError, ValueError) as exc:
        logger.exception("Could not save camera order")
        raise HTTPException(status_code=409, detail="Impossibile salvare l'ordine delle telecamere.") from exc
    return {"ok": True}


@app.put("/api/cameras/{camera_id}/visibility")
def set_camera_visibility(camera_id: str, body: VisibilityRequest, request: Request):
    try:
        request.app.state.cameras.set_hidden(camera_id, body.hidden)
    except KeyError:
        raise HTTPException(status_code=404, detail="Telecamera non trovata.")
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Could not change camera visibility")
        raise HTTPException(status_code=409, detail=str(exc) if isinstance(exc, RuntimeError) else "Impossibile salvare la visibilità della telecamera.") from exc
    return {"ok": True}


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
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata. Avviare prima la telecamera.")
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
        raise HTTPException(status_code=404, detail="Diretta della telecamera non trovata.")
    frame = stream.latest_frame()
    if frame is None:
        raise HTTPException(status_code=503, detail="Fotogramma della telecamera non disponibile.")
    return Response(frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.websocket("/api/cameras/state")
async def camera_state(websocket: WebSocket):
    await websocket.accept()
    manager = websocket.app.state.cameras
    version = -1
    receive_task = asyncio.create_task(websocket.receive())
    update_task = None
    try:
        while True:
            update_task = asyncio.create_task(asyncio.to_thread(manager.wait_for_update, version))
            done, _ = await asyncio.wait(
                (update_task, receive_task), return_when=asyncio.FIRST_COMPLETED,
            )
            if receive_task in done:
                message = receive_task.result()
                if message["type"] != "websocket.disconnect":
                    await websocket.close(code=1008, reason="Messaggio inatteso.")
                return
            snapshot, next_version, active = update_task.result()
            update_task = None
            if not active:
                await websocket.close(code=1000, reason="Gestione delle telecamere arrestata.")
                return
            if next_version != version:
                version = next_version
                await websocket.send_json(snapshot)
    except WebSocketDisconnect:
        pass
    finally:
        receive_task.cancel()
        if update_task is not None:
            update_task.cancel()


@app.websocket("/api/cameras/{camera_id}/live")
async def camera_live(websocket: WebSocket, camera_id: str):
    stream = websocket.app.state.cameras.get_stream(camera_id)
    if stream is None or stream.status()["state"] not in ("starting", "running"):
        await websocket.close(code=1008, reason="La diretta della telecamera non è attiva.")
        return

    await websocket.accept()
    sequence = 0
    receive_task = asyncio.create_task(websocket.receive())
    frame_task = None
    try:
        while True:
            frame_task = asyncio.create_task(asyncio.to_thread(stream.wait_for_frame, sequence))
            done, _ = await asyncio.wait(
                (frame_task, receive_task), return_when=asyncio.FIRST_COMPLETED,
            )
            if receive_task in done:
                message = receive_task.result()
                if message["type"] != "websocket.disconnect":
                    await websocket.close(code=1008, reason="Messaggio inatteso.")
                return
            frame, next_sequence, active = frame_task.result()
            frame_task = None
            if not active:
                await websocket.close(code=1000, reason="Diretta della telecamera arrestata.")
                return
            if frame is None or next_sequence == sequence:
                continue
            sequence = next_sequence
            await websocket.send_bytes(frame)
            message = await asyncio.wait_for(receive_task, timeout=15)
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") != "ready":
                await websocket.close(code=1008, reason="Conferma del fotogramma non ricevuta.")
                return
            receive_task = asyncio.create_task(websocket.receive())
    except WebSocketDisconnect:
        pass
    except asyncio.TimeoutError:
        await websocket.close(code=1008, reason="Tempo di attesa per la conferma del fotogramma scaduto.")
    finally:
        receive_task.cancel()
        if frame_task is not None:
            frame_task.cancel()


frontend_dir = os.environ.get("OCIMA_FRONTEND_DIR")
if frontend_dir:
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
