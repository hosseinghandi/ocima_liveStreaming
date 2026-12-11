import copy
import json
import os
import tempfile
import threading
from pathlib import Path

from backend.camera_settings import REGION_FIELDS


class ConfigStore:
    def __init__(self, directory):
        self.path = Path(directory) / "config.json"
        self._lock = threading.RLock()
        try:
            with self.path.open(encoding="utf-8") as file:
                self._data = json.load(file)
        except FileNotFoundError:
            self._data = {"version": 2, "view": "grid", "cameras": {}, "order": [], "hidden": []}
        if (
            not isinstance(self._data, dict)
            or self._data.get("version") not in (1, 2)
            or self._data.get("view") not in ("grid", "list")
            or not isinstance(self._data.get("cameras"), dict)
        ):
            raise ValueError(f"Configurazione dell'applicazione non valida: {self.path}")
        if self._data["version"] == 1:
            self._save({"version": 2, "view": self._data["view"], "cameras": {}, "order": [], "hidden": []})
        if any(not isinstance(self._data.get(name), list) or
               any(not isinstance(item, str) for item in self._data[name])
               for name in ("order", "hidden")):
            raise ValueError(f"Configurazione dell'applicazione non valida: {self.path}")

    def view(self):
        with self._lock:
            return self._data["view"]

    def camera(self, key):
        with self._lock:
            return copy.deepcopy(self._data["cameras"].get(key, {}))

    def layout(self):
        with self._lock:
            return list(self._data["order"]), list(self._data["hidden"])

    def set_hidden(self, key, hidden):
        with self._lock:
            values = [item for item in self._data["hidden"] if item != key]
            if hidden:
                values.append(key)
            self._save({**self._data, "hidden": values})

    def set_order(self, keys):
        with self._lock:
            order = list(dict.fromkeys(keys))
            order.extend(key for key in self._data["order"] if key not in order)
            self._save({**self._data, "order": order})

    def modes(self, key):
        modes = self.camera(key).get("modes", {})
        if not isinstance(modes, dict) or any(not isinstance(modes.get(name, default), bool)
                                              for name, default in (("MaxFrameRate", True), ("CenterRegion", True))):
            raise ValueError(f"Modalità salvate della telecamera non valide: {key}")
        return {"MaxFrameRate": modes.get("MaxFrameRate", True), "CenterRegion": modes.get("CenterRegion", True)}

    def save_camera_defaults(self, key, actual):
        with self._lock:
            settings = self.camera(key)
            modes = settings.setdefault("modes", {})
            modes.setdefault("MaxFrameRate", True)
            modes.setdefault("CenterRegion", True)
            balance = actual.get("BalanceWhiteAuto", {})
            if balance.get("available") and balance.get("value") == "Off":
                settings.setdefault("features", {}).setdefault("BalanceWhiteAuto", "Off")
            cameras = {**self._data["cameras"], key: settings}
            self._save({**self._data, "cameras": cameras})

    def set_view(self, view):
        if view not in ("grid", "list"):
            raise ValueError("Vista delle telecamere non valida.")
        with self._lock:
            data = {**self._data, "view": view}
            self._save(data)

    def save_default_region(self, key, actual):
        changes = {name: actual[name]["value"] for name in ("Width", "Height")}
        if actual["RegionMode"]["available"]:
            changes["RegionMode"] = actual["RegionMode"]["value"]
        with self._lock:
            if not self.has_saved_region(key):
                self.save_camera_changes(key, changes, actual)

    def save_camera_changes(self, key, changes, actual):
        with self._lock:
            settings = self.camera(key)
            features = settings.setdefault("features", {})
            regions = settings.setdefault("regions", {})
            selected = actual["RegionSelector"]
            region = selected["value"] if selected["available"] else ""
            if selected["available"]:
                settings["selected_region"] = region
            for name in changes:
                if name == "RegionSelector":
                    continue
                if name in ("MaxFrameRate", "CenterRegion"):
                    settings.setdefault("modes", {})[name] = changes[name]
                    if name == "MaxFrameRate" and not changes[name]:
                        for feature_name in ("AcquisitionFrameRate", "AcquisitionFrameRateEnable"):
                            feature = actual.get(feature_name, {})
                            if feature.get("available"):
                                features[feature_name] = feature["value"]
                    continue
                value = actual[name]
                if not value["available"]:
                    raise ValueError(f"Impossibile rileggere l'impostazione applicata: {name}.")
                target = regions.setdefault(region, {}) if name in REGION_FIELDS else features
                if changes[name] == "Once" and value["type"] == "enum":
                    if "Off" in value["options"]:
                        target[name] = "Off"
                    else:
                        target.pop(name, None)
                else:
                    target[name] = value["value"]
            if set(changes) & REGION_FIELDS:
                target = regions.setdefault(region, {})
                for name in ("Width", "Height", "OffsetX", "OffsetY"):
                    if actual[name]["available"]:
                        target[name] = actual[name]["value"]
            for auto, manual in (("ExposureAuto", "ExposureTime"), ("GainAuto", "Gain")):
                if auto in changes and actual[auto]["available"] and actual[auto]["value"] == "Off" and actual[manual]["available"]:
                    features[manual] = actual[manual]["value"]
            if features.get("ExposureAuto") not in (None, "Off"):
                features.pop("ExposureTime", None)
            if features.get("GainAuto") not in (None, "Off"):
                features.pop("Gain", None)
            cameras = {**self._data["cameras"], key: settings}
            self._save({**self._data, "cameras": cameras})

    def camera_steps(self, key):
        settings = self.camera(key)
        if not settings:
            return []
        if not isinstance(settings, dict) or not isinstance(settings.get("features", {}), dict) or not isinstance(settings.get("regions", {}), dict):
            raise ValueError(f"Impostazioni salvate della telecamera non valide: {key}")
        steps = []
        for region, values in settings.get("regions", {}).items():
            if not isinstance(region, str) or not isinstance(values, dict):
                raise ValueError(f"Regione salvata non valida: {key}")
            changes = dict(values)
            if region:
                changes["RegionSelector"] = region
            if changes.get("RegionMode") == "Off":
                changes = {name: value for name, value in changes.items() if name in ("RegionSelector", "RegionMode")}
            if changes:
                steps.append(changes)
        selected = settings.get("selected_region")
        if selected is not None:
            if not isinstance(selected, str):
                raise ValueError(f"Regione selezionata non valida: {key}")
            steps.append({"RegionSelector": selected})
        if settings.get("features"):
            steps.append(settings["features"])
        return steps

    def has_saved_region(self, key):
        return bool(self.camera(key).get("regions"))

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=".config-", suffix=".tmp", delete=False,
            ) as file:
                name = file.name
                json.dump(data, file, indent=2, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.path)
            name = None
            self._data = data
        finally:
            if name is not None:
                os.unlink(name)
