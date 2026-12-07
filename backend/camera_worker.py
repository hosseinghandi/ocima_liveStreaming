import logging

logger = logging.getLogger(__name__)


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


def acquire(sender, stop, interface_id, device_id):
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
        converter = st.create_converter(st.EStConverterType.PixelFormat)
        converter.destination_pixel_format = st.EStPixelFormatNamingConvention.BGR8
        stream = device.create_datastream()
        stream.start_acquisition()
        stream_started = True
        device.acquisition_start()
        device_started = True
        sender.send(("state", ("running", None)))

        while not stop.is_set() and stream.is_grabbing:
            if device.is_device_lost:
                raise RuntimeError("Camera disconnected.")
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
        sender.close()
