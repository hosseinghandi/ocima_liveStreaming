import logging
import math
import time

from backend.camera_settings import AUTOMATIC_CONTROLS, CameraRollbackError, CameraSettingsError, FRAME_RATE_LIMIT_WARNING, FRAME_RATE_WARNING, GEOMETRY_FIELDS, REGION_FIELDS, apply_settings, capture_white_balance, describe_feature, describe_settings, limit_frame_rate, manual_midpoint, normalize_frame_rate, restore_white_balance

logger = logging.getLogger(__name__)

DEVICE_HEALTH_CHECK_INTERVAL = 1
MIN_FRAME_STALL_TIMEOUT = 5


class CameraAcquisitionError(RuntimeError):
    pass


def frame_stall_timeout(readings, manual_exposure):
    timeout = MIN_FRAME_STALL_TIMEOUT
    for name in ("AcquisitionFrameRate", "AcquisitionFrameRateMax"):
        rate = readings.get(name)
        if isinstance(rate, (int, float)) and not isinstance(rate, bool) and math.isfinite(rate) and rate > 0:
            timeout = max(timeout, 3 / rate)
    exposure = readings.get("ExposureTime", manual_exposure)
    if isinstance(exposure, (int, float)) and not isinstance(exposure, bool) and math.isfinite(exposure) and exposure > 0:
        timeout = max(timeout, 3 * exposure / 1_000_000)
    return timeout


def discover(sender):
    try:
        import stapipy as st

        st.initialize()
        system = st.create_system()
        try:
            system.update_interface_list()
            cameras = []
            for index in range(system.interface_count):
                interface = system.get_interface(index)
                interface.update_device_list()
                for device_index in range(interface.device_count):
                    info = interface.get_device_info(device_index)
                    cameras.append({
                        "interface_id": interface.info.interface_id,
                        "device_id": info.device_id,
                        "name": info.display_name,
                        "serial_number": info.serial_number,
                        "model": info.model,
                    })
        finally:
            system.release()
        sender.send(("result", cameras))
    except Exception as exc:
        logger.exception("Camera discovery failed")
        sender.send(("error", str(exc)))
    finally:
        sender.close()


def acquire(sender, commands, stop, interface_id, device_id, saved_settings, use_default_region, modes, saved_manual):
    device = None
    stream = None
    system = None
    device_started = False
    stream_started = False
    failure = None
    try:
        import cv2
        import numpy as np
        import stapipy as st

        st.initialize()
        system = st.create_system()
        system.update_interface_list()
        interface = None
        for index in range(system.interface_count):
            candidate = system.get_interface(index)
            if candidate.info.interface_id == interface_id:
                interface = candidate
                break
        if interface is None:
            raise CameraAcquisitionError("Interfaccia della telecamera non trovata.")
        interface.update_device_list()
        device = interface.create_device_by_id(device_id)
        nodemap = device.remote_port.nodemap
        modes = dict(modes)

        def settings_with_modes():
            result = describe_settings(nodemap, st)
            for name, value in modes.items():
                result[name] = {"available": True, "writable": True, "type": "boolean", "value": value}
            return result

        def set_max_rate():
            detail = describe_feature(nodemap, st, "AcquisitionFrameRate")
            if not detail["available"] or detail["type"] not in ("integer", "float"):
                return
            enable = describe_feature(nodemap, st, "AcquisitionFrameRateEnable")
            if enable["available"] and enable["type"] == "boolean" and not enable["value"]:
                apply_settings(nodemap, st, {"AcquisitionFrameRateEnable": True})
                detail = describe_feature(nodemap, st, "AcquisitionFrameRate")
            maximum = limit_frame_rate(detail, detail["max"] + 1)
            if not math.isclose(detail["value"], maximum, rel_tol=1e-6, abs_tol=1e-6):
                apply_settings(nodemap, st, {"AcquisitionFrameRate": maximum})

        automatic_modes = {name: "Continuous" for name in AUTOMATIC_CONTROLS}
        automatic_modes["GainAuto"] = "Off"
        saved_gain_mode = any("GainAuto" in changes for changes in saved_settings)
        for changes in saved_settings:
            changes, corrected = normalize_frame_rate(changes)
            rate = changes.get("AcquisitionFrameRate")
            automatic_modes.update({name: changes[name] for name in AUTOMATIC_CONTROLS if name in changes})
            other_changes = {name: value for name, value in changes.items()
                             if name != "AcquisitionFrameRate" and name not in AUTOMATIC_CONTROLS}
            if other_changes:
                apply_settings(nodemap, st, other_changes, center=modes["CenterRegion"])
            if "AcquisitionFrameRate" in changes:
                detail = describe_feature(nodemap, st, "AcquisitionFrameRate")
                requested_rate = rate
                rate = limit_frame_rate(detail, rate)
                actual = apply_settings(nodemap, st, {"AcquisitionFrameRate": rate})
                if requested_rate != rate:
                    sender.send(("adjusted_rate", actual))
            if corrected:
                sender.send(("corrected_rate", actual))
        if use_default_region:
            changes = {"Width": 1920, "Height": 1080}
            mode = describe_feature(nodemap, st, "RegionMode")
            if mode["available"] and mode["value"] == "Off":
                changes["RegionMode"] = "On"
            actual = apply_settings(nodemap, st, changes, center=True)
            sender.send(("default_region", actual))
        for name, requested in automatic_modes.items():
            if requested != "Continuous":
                if name == "GainAuto" and not saved_gain_mode:
                    try:
                        feature = describe_feature(nodemap, st, name)
                        if not feature["available"]:
                            continue
                        apply_settings(nodemap, st, {name: "Off"})
                    except (st.PyStError, CameraSettingsError):
                        logger.exception("Impossibile attivare il guadagno manuale")
                        sender.send(("settings_warning", (name, "Impossibile attivare il guadagno manuale.")))
                    continue
                apply_settings(nodemap, st, {name: requested})
                continue
            try:
                feature = describe_feature(nodemap, st, name)
                if (not feature["available"] or feature["type"] != "enum"
                        or "Continuous" not in feature["options"]
                        or (feature["value"] != "Continuous" and not feature["writable"])):
                    message = f"{AUTOMATIC_CONTROLS[name]} non disponibile su questa telecamera."
                    logger.warning(message)
                    sender.send(("settings_warning", (name, message)))
                elif feature["value"] != "Continuous":
                    apply_settings(nodemap, st, {name: "Continuous"})
            except (st.PyStError, CameraSettingsError):
                logger.exception("Impossibile attivare %s", AUTOMATIC_CONTROLS[name])
                sender.send(("settings_warning", (name, f"Impossibile attivare {AUTOMATIC_CONTROLS[name].lower()}.")))
        manual_values = dict(saved_manual or {})
        if saved_manual is not None or not saved_gain_mode:
            initial = settings_with_modes()
            manual_names = ("ExposureTime", "Gain", "AcquisitionFrameRate") if saved_manual is not None else ("Gain",)
            for name in manual_names:
                if name not in manual_values:
                    value = manual_midpoint(name, initial[name])
                    if value is not None:
                        manual_values[name] = value
            for mode, name in (("ExposureAuto", "ExposureTime"), ("GainAuto", "Gain")):
                if name not in manual_names:
                    continue
                feature = initial[name]
                auto = initial[mode]
                if (name in manual_values and feature["available"] and feature["writable"]
                        and (not auto["available"] or auto["value"] == "Off")):
                    apply_settings(nodemap, st, {name: manual_values[name]})
                elif name == "Gain" and not saved_gain_mode and (not auto["available"] or auto["value"] == "Off"):
                    if name not in manual_values or not feature["available"] or feature["value"] != manual_values[name]:
                        message = "Impossibile impostare il guadagno manuale al valore predefinito."
                        logger.warning(message)
                        sender.send(("settings_warning", ("GainAuto", message)))
            if saved_manual is not None and not modes["MaxFrameRate"] and "AcquisitionFrameRate" in manual_values:
                rate = describe_feature(nodemap, st, "AcquisitionFrameRate")
                if rate["available"] and rate["writable"]:
                    requested = manual_values["AcquisitionFrameRate"]
                    actual = apply_settings(nodemap, st, {"AcquisitionFrameRate": requested})
                    if requested != actual["AcquisitionFrameRate"]["value"]:
                        manual_values["AcquisitionFrameRate"] = actual["AcquisitionFrameRate"]["value"]
                        sender.send(("adjusted_rate", actual))
        max_rate_failed = False
        if modes["MaxFrameRate"]:
            try:
                set_max_rate()
            except (st.PyStError, CameraSettingsError):
                logger.exception("Impossibile impostare il frame rate massimo")
                max_rate_failed = True
                sender.send(("settings_warning", ("rate", "Impossibile impostare il frame rate massimo.")))
        sender.send(("initial_settings", {"settings": settings_with_modes(), "manual_values": manual_values}))
        rate = describe_feature(nodemap, st, "AcquisitionFrameRate")
        if rate["available"]:
            changes, corrected = normalize_frame_rate({"AcquisitionFrameRate": rate["value"]})
            if corrected:
                actual = apply_settings(nodemap, st, changes)
                sender.send(("corrected_rate", actual))
        try:
            exposure = describe_feature(nodemap, st, "ExposureTime", values_only=True)
            manual_exposure = exposure.get("value") if exposure["available"] else None
        except st.PyStError:
            logger.exception("Could not read camera exposure for frame monitoring")
            manual_exposure = None
        converter = st.create_converter(st.EStConverterType.PixelFormat)
        converter.destination_pixel_format = st.EStPixelFormatNamingConvention.BGR8
        stream = device.create_datastream()
        stream_nodemap = stream.port.nodemap

        def stream_statistic(read):
            try:
                return read()
            except (st.PyStError, AttributeError):
                return None

        stream.start_acquisition()
        stream_started = True
        device.acquisition_start()
        device_started = True
        previous_automatic = None
        max_rate_checked = time.monotonic()
        sender.send(("state", ("running", None)))
        metrics_started = time.monotonic()
        metrics_frames = 0
        automatic_started = 0
        health_checked = time.monotonic() - DEVICE_HEALTH_CHECK_INTERVAL
        last_frame = time.monotonic()
        last_loss_check = 0
        frame_stalled = False
        previous_automatic = None

        while True:
            if stop.is_set():
                break
            if time.monotonic() - health_checked >= DEVICE_HEALTH_CHECK_INTERVAL:
                health_checked = time.monotonic()
                if not stream.is_grabbing:
                    break
            now = time.monotonic()
            if now - last_frame >= frame_stall_timeout(previous_automatic or {}, manual_exposure):
                if not frame_stalled:
                    frame_stalled = True
                    sender.send(("frame_stalled", True))
                if now - last_loss_check >= DEVICE_HEALTH_CHECK_INTERVAL:
                    last_loss_check = now
                    if device.is_device_lost:
                        sender.send(("device_lost", True))
                        raise CameraAcquisitionError("Telecamera scollegata.")
            if time.monotonic() - automatic_started >= 0.25:
                automatic_started = time.monotonic()
                try:
                    automatic = {}
                    rate = describe_feature(nodemap, st, "AcquisitionFrameRate")
                    if rate["available"] and rate["type"] in ("integer", "float"):
                        automatic["AcquisitionFrameRate"] = rate["value"]
                        automatic["AcquisitionFrameRateMax"] = rate["max"]
                    for auto_name, value_name in (("ExposureAuto", "ExposureTime"), ("GainAuto", "Gain"), ("BalanceWhiteAuto", "BalanceRatio")):
                        mode = describe_feature(nodemap, st, auto_name, values_only=True)
                        if mode["available"] and mode["value"] != "Off":
                            value = describe_feature(nodemap, st, value_name, values_only=True)
                            if value["available"]:
                                automatic[value_name] = value["value"]
                                if value_name == "BalanceRatio":
                                    selector = describe_feature(nodemap, st, "BalanceRatioSelector", values_only=True)
                                    if selector["available"]:
                                        automatic["BalanceRatioSelector"] = selector["value"]
                except st.PyStError:
                    logger.exception("Could not read automatic camera values")
                    automatic = {}
                if automatic != previous_automatic:
                    sender.send(("automatic", automatic))
                    previous_automatic = automatic
            if modes["MaxFrameRate"] and time.monotonic() - max_rate_checked >= (30 if max_rate_failed else 5):
                max_rate_checked = time.monotonic()
                try:
                    set_max_rate()
                    if max_rate_failed:
                        max_rate_failed = False
                        sender.send(("settings_warning", ("rate", None)))
                except (st.PyStError, CameraSettingsError):
                    logger.exception("Impossibile aggiornare il frame rate massimo")
                    if not max_rate_failed:
                        max_rate_failed = True
                        sender.send(("settings_warning", ("rate", "Impossibile impostare il frame rate massimo.")))
            if commands.poll():
                identifier, action, changes = commands.recv()
                if action == "read":
                    try:
                        sender.send(("response", (identifier, True, settings_with_modes())))
                    except Exception:
                        logger.exception("Could not read camera settings")
                        sender.send(("response", (identifier, False, "Impossibile leggere le impostazioni della telecamera.")))
                elif action in ("read_white_balance", "restore_white_balance"):
                    try:
                        if action == "read_white_balance":
                            result = capture_white_balance(nodemap, st)
                        else:
                            restore_white_balance(nodemap, st, changes)
                            result = describe_settings(nodemap, st)
                        sender.send(("response", (identifier, True, result)))
                    except Exception as exc:
                        logger.exception("Could not handle white balance")
                        message = str(exc) if isinstance(exc, CameraSettingsError) else "Impossibile gestire il bilanciamento del bianco."
                        sender.send(("response", (identifier, False, message)))
                elif action == "apply":
                    changes, corrected = normalize_frame_rate(changes)
                    requested_modes = {name: changes[name] for name in modes if name in changes}
                    if any(not isinstance(value, bool) for value in requested_modes.values()):
                        sender.send(("response", (identifier, False, "Modalità della telecamera non valida.")))
                        continue
                    camera_changes = {name: value for name, value in changes.items() if name not in modes}
                    center = requested_modes.get("CenterRegion", modes["CenterRegion"])
                    if requested_modes.get("CenterRegion") and not modes["CenterRegion"]:
                        geometry = describe_settings(nodemap, st)
                        for name in ("Width", "Height"):
                            if geometry[name]["available"]:
                                camera_changes.setdefault(name, geometry[name]["value"])
                    if not center and set(camera_changes) & {"Width", "Height"}:
                        geometry = describe_settings(nodemap, st)
                        for name in ("OffsetX", "OffsetY"):
                            if geometry[name]["available"]:
                                camera_changes.setdefault(name, geometry[name]["value"])
                    pause = bool(set(camera_changes) & (GEOMETRY_FIELDS | REGION_FIELDS | {"RegionSelector"}))
                    if pause:
                        device.acquisition_stop()
                        device_started = False
                        stream.stop_acquisition()
                        stream_started = False
                        sender.send(("state", ("starting", None)))
                    try:
                        if camera_changes:
                            apply_settings(nodemap, st, camera_changes, center=center)
                        if requested_modes.get("MaxFrameRate"):
                            set_max_rate()
                        modes.update(requested_modes)
                        if "MaxFrameRate" in requested_modes:
                            max_rate_failed = False
                            sender.send(("settings_warning", ("rate", None)))
                        for name in AUTOMATIC_CONTROLS:
                            if name in camera_changes:
                                sender.send(("settings_warning", (name, None)))
                        result = settings_with_modes()
                        response = (True, result)
                    except CameraRollbackError as exc:
                        sender.send(("response", (identifier, False, str(exc))))
                        raise
                    except Exception as exc:
                        logger.exception("Could not apply camera settings")
                        response = (False, str(exc) if isinstance(exc, CameraSettingsError) else "Impossibile applicare le impostazioni della telecamera.")
                    finally:
                        if pause:
                            stream.start_acquisition()
                            stream_started = True
                            device.acquisition_start()
                            device_started = True
                            last_frame = time.monotonic()
                            if frame_stalled:
                                frame_stalled = False
                                sender.send(("frame_stalled", False))
                            sender.send(("state", ("running", None)))
                    if pause and response[0]:
                        try:
                            response = (True, settings_with_modes())
                        except Exception:
                            logger.exception("Could not read settings after applying them")
                            response = (False, "Impostazioni applicate, ma impossibile leggere i valori aggiornati.")
                    if response[0]:
                        warning = FRAME_RATE_WARNING if corrected else None
                        requested = changes.get("AcquisitionFrameRate")
                        actual_exposure = response[1].get("ExposureTime", {})
                        if actual_exposure.get("available"):
                            manual_exposure = actual_exposure["value"]
                        actual_rate = response[1].get("AcquisitionFrameRate", {})
                        readings = dict(previous_automatic or {})
                        if actual_rate.get("available") and actual_rate.get("type") in ("integer", "float"):
                            readings["AcquisitionFrameRate"] = actual_rate["value"]
                            readings["AcquisitionFrameRateMax"] = actual_rate["max"]
                        for auto_name, value_name in (("ExposureAuto", "ExposureTime"), ("GainAuto", "Gain")):
                            auto = response[1].get(auto_name, {})
                            value = response[1].get(value_name, {})
                            if auto.get("available") and auto.get("value") != "Off" and value.get("available"):
                                readings[value_name] = value["value"]
                            else:
                                readings.pop(value_name, None)
                        if readings != previous_automatic:
                            sender.send(("automatic", readings))
                            previous_automatic = readings
                        if (not corrected and isinstance(requested, (int, float)) and not isinstance(requested, bool)
                                and math.isfinite(requested) and actual_rate.get("available")
                                and actual_rate.get("type") in ("integer", "float")
                                and requested > actual_rate["max"]):
                            warning = FRAME_RATE_LIMIT_WARNING
                        response = (True, {"settings": response[1], "warning": warning})
                    sender.send(("response", (identifier, *response)))
                else:
                    sender.send(("response", (identifier, False, f"Comando della telecamera sconosciuto: {action}.")))
            buffer = stream.retrieve_buffer(1000, st.EStTimeoutHandling.Return)
            if buffer is None:
                continue
            with buffer:
                if not buffer.info.is_image_present:
                    logger.warning("Camera buffer does not contain an image.")
                    continue
                last_frame = time.monotonic()
                if frame_stalled:
                    frame_stalled = False
                    sender.send(("frame_stalled", False))
                    metrics_started = last_frame
                    metrics_frames = 0
                image = converter.convert(buffer.get_image())
                pixels = np.frombuffer(image.get_image_data(), np.uint8)
                pixels = pixels.reshape(image.height, image.width, 3)
                success, encoded = cv2.imencode(".jpg", pixels)
                if not success:
                    raise CameraAcquisitionError("Impossibile codificare il fotogramma JPEG.")
                sender.send(("frame", encoded.tobytes()))
                metrics_frames += 1
                elapsed = time.monotonic() - metrics_started
                if elapsed >= 1:
                    sender.send(("metrics", {
                        "width": image.width, "height": image.height,
                        "fps": round(metrics_frames / elapsed, 1),
                        "mbps": stream_statistic(lambda: round(stream.current_bps * 8 / 1_000_000, 1)),
                        "frames_received": stream_statistic(lambda: int(stream_nodemap.get_node("StreamDeliveredFrameCount").value)),
                        "frames_lost": stream_statistic(lambda: int(stream_nodemap.get_node("StreamLostFrameCount").value)),
                    }))
                    metrics_started = time.monotonic()
                    metrics_frames = 0
        if not stop.is_set():
            raise CameraAcquisitionError("L'acquisizione della telecamera si è interrotta in modo imprevisto.")
    except Exception as exc:
        logger.exception("Camera acquisition failed")
        failure = str(exc) if isinstance(exc, (CameraAcquisitionError, CameraSettingsError, CameraRollbackError)) else "Errore durante l'acquisizione della telecamera. Verificare la connessione e riprovare."
        sender.send(("state", ("error", failure)))
    finally:
        for operation, enabled in (
            (device.acquisition_stop if device is not None else None, device_started),
            (stream.stop_acquisition if stream is not None else None, stream_started),
            (stream.release if stream is not None else None, stream is not None),
            (device.release if device is not None else None, device is not None),
            (system.release if system is not None else None, system is not None),
        ):
            if enabled:
                try:
                    operation()
                except Exception:
                    logger.exception("Camera cleanup failed")
                    if failure is None:
                        failure = "Impossibile arrestare correttamente la telecamera."
                        sender.send(("state", ("error", failure)))
        if failure is None:
            sender.send(("state", ("stopped", None)))
        commands.close()
        sender.close()
