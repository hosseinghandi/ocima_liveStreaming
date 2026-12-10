import math


FEATURES = (
    "RegionSelector", "RegionMode", "Width", "Height", "OffsetX", "OffsetY",
    "AcquisitionFrameRateEnable", "AcquisitionFrameRate",
    "ExposureAuto", "ExposureTime", "GainAuto", "Gain",
    "BalanceWhiteAuto", "IrisAuto", "Iris",
)
REGION_FIELDS = frozenset(("RegionMode", "Width", "Height", "OffsetX", "OffsetY"))
GEOMETRY_FIELDS = frozenset(("Width", "Height", "OffsetX", "OffsetY"))
WHITE_BALANCE_FIELDS = frozenset(("BalanceRatioSelector", "BalanceRatio"))
MIN_PREVIEW_FRAME_RATE = 1
MAX_PREVIEW_EXPOSURE_US = 1_000_000 / MIN_PREVIEW_FRAME_RATE
FRAME_RATE_WARNING = "Il frame rate non può essere inferiore a 1 FPS; è stato impostato a 1 FPS."
FRAME_RATE_LIMIT_WARNING = "Frame rate adattato al limite attuale della telecamera."


class CameraRollbackError(RuntimeError):
    pass


def normalize_frame_rate(changes):
    rate = changes.get("AcquisitionFrameRate")
    if (isinstance(rate, (int, float)) and not isinstance(rate, bool)
            and math.isfinite(rate) and rate < MIN_PREVIEW_FRAME_RATE):
        return {**changes, "AcquisitionFrameRate": MIN_PREVIEW_FRAME_RATE}, True
    return changes, False


def limit_frame_rate(detail, value):
    if (detail["available"] and detail["type"] in ("integer", "float")
            and isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value > detail["max"]):
        maximum = detail["max"]
        if detail["step"]:
            maximum = detail["min"] + math.floor((maximum - detail["min"]) / detail["step"] + 1e-9) * detail["step"]
            if detail["type"] == "integer":
                maximum = int(maximum)
        if maximum < MIN_PREVIEW_FRAME_RATE:
            raise ValueError("Il frame rate massimo della telecamera è inferiore a 1 FPS; ridurre il tempo di esposizione.")
        return maximum
    return value


def describe_feature(nodemap, st, name, *, values_only=False):
    node = nodemap.get_node(name)
    if node is None or not node.is_implemented:
        return {"available": False}
    if not node.is_available or not node.is_readable:
        return {"available": False}
    kind = node.principal_interface_type
    result = {"available": True}
    if not values_only:
        result["writable"] = node.is_writable
    if kind == st.EGCInterfaceType.IEnumeration:
        feature = st.PyIEnumeration(node)
        result.update(type="enum", value=st.PyIEnumEntry(feature.current_entry).symbolic_value)
        if not values_only:
            result["options"] = [
                st.PyIEnumEntry(entry).symbolic_value
                for entry in feature.entries if entry.is_available
            ]
    elif kind in (st.EGCInterfaceType.IInteger, st.EGCInterfaceType.IFloat):
        feature = st.PyIInteger(node) if kind == st.EGCInterfaceType.IInteger else st.PyIFloat(node)
        result.update(type="integer" if kind == st.EGCInterfaceType.IInteger else "float", value=feature.value)
        if not values_only:
            result.update(
                min=feature.min, max=feature.max,
                step=feature.inc if feature.inc_mode == st.EGCIncMode.FixedIncrement else None,
            )
        elif name == "AcquisitionFrameRate":
            result["max"] = feature.max
        if name == "AcquisitionFrameRate" and not values_only:
            result["application_min"] = MIN_PREVIEW_FRAME_RATE
        elif name == "ExposureTime" and not values_only:
            result["application_max"] = MAX_PREVIEW_EXPOSURE_US
    elif kind == st.EGCInterfaceType.IBoolean:
        result.update(type="boolean", value=st.PyIBoolean(node).value)
    else:
        return {"available": False}
    return result


def describe_settings(nodemap, st):
    return {name: describe_feature(nodemap, st, name) for name in FEATURES}


def write_feature(nodemap, st, name, value):
    if name not in FEATURES and name not in WHITE_BALANCE_FIELDS:
        raise ValueError(f"Unsupported setting: {name}")
    detail = describe_feature(nodemap, st, name)
    if not detail["available"]:
        raise ValueError(f"{name} is not writable on this camera.")
    if detail["type"] == "enum" and (not isinstance(value, str) or value not in detail["options"]):
        raise ValueError(f"Invalid value for {name}.")
    if detail["type"] == "boolean" and not isinstance(value, bool):
        raise ValueError(f"Invalid value for {name}.")
    if detail["type"] in ("integer", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"Invalid value for {name}.")
        if detail["type"] == "integer" and not isinstance(value, int):
            raise ValueError(f"{name} must be an integer.")
    if detail["value"] == value:
        return
    if not detail["writable"]:
        raise ValueError(f"{name} is not writable on this camera.")
    node = nodemap.get_node(name)
    if detail["type"] == "enum":
        feature = st.PyIEnumeration(node)
        for entry in feature.entries:
            if entry.is_available and st.PyIEnumEntry(entry).symbolic_value == value:
                feature.set_int_value(entry.value)
                return
        raise ValueError(f"Invalid value for {name}.")
    if detail["type"] == "boolean":
        st.PyIBoolean(node).value = value
        return
    if not detail["min"] <= value <= detail["max"]:
        raise ValueError(f"{name} must be between {detail['min']} and {detail['max']}.")
    step = detail["step"]
    if step and not math.isclose((value - detail["min"]) / step, round((value - detail["min"]) / step), abs_tol=1e-7):
        raise ValueError(f"{name} must use increments of {step}.")
    feature = st.PyIInteger(node) if detail["type"] == "integer" else st.PyIFloat(node)
    feature.value = value


def capture_white_balance(nodemap, st):
    mode = describe_feature(nodemap, st, "BalanceWhiteAuto")
    selector = describe_feature(nodemap, st, "BalanceRatioSelector")
    if not mode["available"] or mode["value"] != "Off" or not selector["available"] or selector["type"] != "enum":
        raise ValueError("Impossibile acquisire i valori del bilanciamento del bianco.")
    original = selector["value"]
    ratios = {}
    try:
        for option in selector["options"]:
            write_feature(nodemap, st, "BalanceRatioSelector", option)
            ratio = describe_feature(nodemap, st, "BalanceRatio")
            if not ratio["available"] or not ratio["writable"] or ratio["type"] not in ("integer", "float"):
                raise ValueError("Impossibile ripristinare i valori del bilanciamento del bianco.")
            ratios[option] = ratio["value"]
    finally:
        write_feature(nodemap, st, "BalanceRatioSelector", original)
    if not ratios:
        raise ValueError("Nessun valore di bilanciamento del bianco disponibile.")
    return {"selector": original, "ratios": ratios}


def restore_white_balance(nodemap, st, snapshot):
    mode = describe_feature(nodemap, st, "BalanceWhiteAuto")
    if not mode["available"] or mode["value"] != "Off":
        raise ValueError("Disattivare il bilanciamento automatico prima del ripristino.")
    selector = snapshot["selector"]
    try:
        for option, value in snapshot["ratios"].items():
            write_feature(nodemap, st, "BalanceRatioSelector", option)
            write_feature(nodemap, st, "BalanceRatio", value)
    finally:
        write_feature(nodemap, st, "BalanceRatioSelector", selector)


def apply_geometry(nodemap, st, changes, center=False):
    original = {}
    for name in ("Width", "Height", "OffsetX", "OffsetY"):
        detail = describe_feature(nodemap, st, name)
        if detail["available"]:
            original[name] = detail["value"]
    for name in ("OffsetX", "OffsetY"):
        detail = describe_feature(nodemap, st, name)
        if detail["available"] and detail["writable"] and detail["value"] != detail["min"]:
            write_feature(nodemap, st, name, detail["min"])
    for name in ("Width", "Height"):
        if name in changes:
            write_feature(nodemap, st, name, changes[name])
    for name in ("OffsetX", "OffsetY"):
        if name in original:
            detail = describe_feature(nodemap, st, name)
            if center:
                step = detail["step"] or 1
                desired = detail["min"] + int((detail["max"] - detail["min"]) / (2 * step)) * step
            else:
                desired = changes.get(name, original[name])
            if describe_feature(nodemap, st, name)["value"] != desired:
                write_feature(nodemap, st, name, desired)


def apply_settings(nodemap, st, changes, center=False):
    if not isinstance(changes, dict) or not changes:
        raise ValueError("No camera settings supplied.")
    unknown = set(changes) - set(FEATURES)
    if unknown:
        raise ValueError(f"Unsupported camera settings: {', '.join(sorted(unknown))}")
    frame_rate = changes.get("AcquisitionFrameRate")
    if (isinstance(frame_rate, (int, float)) and not isinstance(frame_rate, bool)
            and math.isfinite(frame_rate) and frame_rate < MIN_PREVIEW_FRAME_RATE):
        raise ValueError(f"Frame rate minimo dell'app: {MIN_PREVIEW_FRAME_RATE} FPS.")
    exposure = changes.get("ExposureTime")
    if (isinstance(exposure, (int, float)) and not isinstance(exposure, bool)
            and math.isfinite(exposure) and exposure > MAX_PREVIEW_EXPOSURE_US):
        raise ValueError("Tempo di esposizione troppo lungo: il frame rate scenderebbe sotto 1 FPS.")
    before = describe_settings(nodemap, st)
    geometry_before = None
    previous_region_mode = None
    applied = []
    try:
        if "RegionSelector" in changes:
            write_feature(nodemap, st, "RegionSelector", changes["RegionSelector"])
            applied.append("RegionSelector")
        if "RegionMode" in changes:
            previous_region_mode = describe_feature(nodemap, st, "RegionMode")
            write_feature(nodemap, st, "RegionMode", changes["RegionMode"])
            applied.append("RegionMode")
        geometry = {key: changes[key] for key in GEOMETRY_FIELDS if key in changes}
        if geometry:
            current = describe_settings(nodemap, st)
            if center and any(not current[name]["available"] for name in ("Width", "Height", "OffsetX", "OffsetY")):
                raise ValueError("Centered 1920 × 1080 region is not supported by this camera.")
            geometry_before = {
                name: current[name]["value"] for name in GEOMETRY_FIELDS
                if current[name]["available"]
            }
            center = center or not ({"OffsetX", "OffsetY"} & set(geometry))
            apply_geometry(nodemap, st, geometry, center=center)
        for name in FEATURES:
            if name in changes and name not in REGION_FIELDS and name not in ("RegionSelector", "AcquisitionFrameRate"):
                write_feature(nodemap, st, name, changes[name])
                applied.append(name)
        if "ExposureTime" in changes:
            rate = describe_feature(nodemap, st, "AcquisitionFrameRate")
            if rate["available"] and rate["max"] < MIN_PREVIEW_FRAME_RATE:
                raise ValueError("Tempo di esposizione troppo lungo: il frame rate scenderebbe sotto 1 FPS.")
        if "AcquisitionFrameRate" in changes:
            detail = describe_feature(nodemap, st, "AcquisitionFrameRate")
            write_feature(nodemap, st, "AcquisitionFrameRate", limit_frame_rate(detail, frame_rate))
            applied.append("AcquisitionFrameRate")
    except Exception as exc:
        try:
            for name in reversed(applied):
                if name not in ("RegionSelector", "RegionMode", "AcquisitionFrameRate") and before[name]["available"]:
                    write_feature(nodemap, st, name, before[name]["value"])
            if previous_region_mode and previous_region_mode["available"] and previous_region_mode["value"] != "Off":
                write_feature(nodemap, st, "RegionMode", previous_region_mode["value"])
            if geometry_before is not None:
                apply_geometry(nodemap, st, geometry_before)
            if previous_region_mode and previous_region_mode["available"] and previous_region_mode["value"] == "Off":
                write_feature(nodemap, st, "RegionMode", previous_region_mode["value"])
            if "RegionSelector" in applied and before["RegionSelector"]["available"]:
                write_feature(nodemap, st, "RegionSelector", before["RegionSelector"]["value"])
            if "AcquisitionFrameRate" in applied and before["AcquisitionFrameRate"]["available"]:
                write_feature(nodemap, st, "AcquisitionFrameRate", before["AcquisitionFrameRate"]["value"])
        except Exception as rollback_error:
            raise CameraRollbackError(f"{exc}; rollback failed: {rollback_error}. Check camera settings.") from exc
        raise
    return describe_settings(nodemap, st)
