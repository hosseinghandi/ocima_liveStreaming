import logging
import math
import time

from backend.camera_settings import CameraRollbackError, FRAME_RATE_LIMIT_WARNING, FRAME_RATE_WARNING, GEOMETRY_FIELDS, REGION_FIELDS, apply_settings, capture_white_balance, describe_feature, describe_settings, limit_frame_rate, normalize_frame_rate, restore_white_balance

logger = logging.getLogger(__name__)

DEVICE_HEALTH_CHECK_INTERVAL = 1


def discover(sender):
    try:
        import stapipy as st

        st.initialize()
        system = st.create_system()
        try:
            system.update_interface_list()
            cameras = []
            for index in range(system.interface_count):
                try:
                    interface = system.get_interface(index)
                    interface.update_device_list()
                except st.PyStError:
                    logger.exception("Could not scan camera interface %s", index)
                    continue
                for device_index in range(interface.device_count):
                    try:
                        info = interface.get_device_info(device_index)
                        cameras.append({
                            "interface_id": interface.info.interface_id,
                            "device_id": info.device_id,
                            "name": info.display_name,
                            "serial_number": info.serial_number,
                            "model": info.model,
                        })
                    except st.PyStError:
                        logger.exception("Could not inspect camera %s on interface %s", device_index, index)
        finally:
            system.release()
        sender.send(("result", cameras))
    except Exception as exc:
        logger.exception("Camera discovery failed")
        sender.send(("error", str(exc)))
    finally:
        sender.close()


def acquire(sender, commands, stop, interface_id, device_id, saved_settings, use_default_region):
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
            raise RuntimeError("Camera interface not found.")
        interface.update_device_list()
        device = interface.create_device_by_id(device_id)
        nodemap = device.remote_port.nodemap
        for changes in saved_settings:
            changes, corrected = normalize_frame_rate(changes)
            rate = changes.get("AcquisitionFrameRate")
            other_changes = {name: value for name, value in changes.items() if name != "AcquisitionFrameRate"}
            if other_changes:
                apply_settings(nodemap, st, other_changes)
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
        rate = describe_feature(nodemap, st, "AcquisitionFrameRate")
        if rate["available"]:
            changes, corrected = normalize_frame_rate({"AcquisitionFrameRate": rate["value"]})
            if corrected:
                actual = apply_settings(nodemap, st, changes)
                sender.send(("corrected_rate", actual))
        converter = st.create_converter(st.EStConverterType.PixelFormat)
        converter.destination_pixel_format = st.EStPixelFormatNamingConvention.BGR8
        stream = device.create_datastream()
        stream.start_acquisition()
        stream_started = True
        device.acquisition_start()
        device_started = True
        previous_automatic = None
        sender.send(("state", ("running", None)))
        metrics_started = time.monotonic()
        metrics_frames = 0
        automatic_started = 0
        health_checked = time.monotonic() - DEVICE_HEALTH_CHECK_INTERVAL
        previous_automatic = None

        while True:
            if stop.is_set():
                break
            if time.monotonic() - health_checked >= DEVICE_HEALTH_CHECK_INTERVAL:
                health_checked = time.monotonic()
                if not stream.is_grabbing:
                    break
                if device.is_device_lost:
                    raise RuntimeError("Camera disconnected.")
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
            if commands.poll():
                identifier, action, changes = commands.recv()
                if action == "read":
                    try:
                        sender.send(("response", (identifier, True, describe_settings(nodemap, st))))
                    except Exception as exc:
                        logger.exception("Could not read camera settings")
                        sender.send(("response", (identifier, False, str(exc))))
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
                        sender.send(("response", (identifier, False, str(exc))))
                elif action == "apply":
                    changes, corrected = normalize_frame_rate(changes)
                    pause = bool(set(changes) & (GEOMETRY_FIELDS | REGION_FIELDS | {"RegionSelector"}))
                    if pause:
                        device.acquisition_stop()
                        device_started = False
                        stream.stop_acquisition()
                        stream_started = False
                        sender.send(("state", ("starting", None)))
                    try:
                        result = apply_settings(nodemap, st, changes)
                        response = (True, result)
                    except CameraRollbackError as exc:
                        sender.send(("response", (identifier, False, str(exc))))
                        raise
                    except Exception as exc:
                        logger.exception("Could not apply camera settings")
                        response = (False, str(exc))
                    finally:
                        if pause:
                            stream.start_acquisition()
                            stream_started = True
                            device.acquisition_start()
                            device_started = True
                            sender.send(("state", ("running", None)))
                    if pause and response[0]:
                        try:
                            response = (True, describe_settings(nodemap, st))
                        except Exception as exc:
                            logger.exception("Could not read settings after applying them")
                            response = (False, f"Settings were applied but could not be read back: {exc}")
                    if response[0]:
                        warning = FRAME_RATE_WARNING if corrected else None
                        requested = changes.get("AcquisitionFrameRate")
                        actual_rate = response[1].get("AcquisitionFrameRate", {})
                        if actual_rate.get("available") and actual_rate.get("type") in ("integer", "float"):
                            readings = dict(previous_automatic or {})
                            readings["AcquisitionFrameRate"] = actual_rate["value"]
                            readings["AcquisitionFrameRateMax"] = actual_rate["max"]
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
                    sender.send(("response", (identifier, False, f"Unknown camera command: {action}")))
            buffer = stream.retrieve_buffer(1000, st.EStTimeoutHandling.Return)
            if buffer is None:
                continue
            with buffer:
                if not buffer.info.is_image_present:
                    logger.warning("Camera buffer does not contain an image.")
                    continue
                image = converter.convert(buffer.get_image())
                pixels = np.frombuffer(image.get_image_data(), np.uint8)
                pixels = pixels.reshape(image.height, image.width, 3)
                success, encoded = cv2.imencode(".jpg", pixels)
                if not success:
                    raise RuntimeError("JPEG encoding failed.")
                sender.send(("frame", encoded.tobytes()))
                metrics_frames += 1
                elapsed = time.monotonic() - metrics_started
                if elapsed >= 1:
                    sender.send(("metrics", {
                        "width": image.width, "height": image.height,
                        "fps": round(metrics_frames / elapsed, 1),
                    }))
                    metrics_started = time.monotonic()
                    metrics_frames = 0
        if not stop.is_set():
            raise RuntimeError("Camera acquisition stopped unexpectedly.")
    except Exception as exc:
        logger.exception("Camera acquisition failed")
        failure = str(exc)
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
                except Exception as exc:
                    logger.exception("Camera cleanup failed")
                    if failure is None:
                        failure = str(exc)
                        sender.send(("state", ("error", failure)))
        if failure is None:
            sender.send(("state", ("stopped", None)))
        commands.close()
        sender.close()
