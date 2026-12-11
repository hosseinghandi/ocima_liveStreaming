import copy
import json
import math
import os
import tempfile
import threading
from pathlib import Path

from backend.camera_settings import AUTOMATIC_CONTROLS, REGION_FIELDS

MANUAL_FIELDS = ("AcquisitionFrameRate", "ExposureTime", "Gain")


class ConfigStore:
    def __init__(self, directory):
        self.path = Path(directory) / "config.json"
        self._lock = threading.RLock()
        try:
            with self.path.open(encoding="utf-8") as file:
                self._data = json.load(file)
        except FileNotFoundError:
            self._save({"version": 3, "view": "grid", "cameras": {}, "order": [], "hidden": []})
        if (
            not isinstance(self._data, dict)
            or self._data.get("version") != 3
            or self._data.get("view") not in ("grid", "list")
            or not isinstance(self._data.get("cameras"), dict)
        ):
            raise ValueError(f"Configurazione dell'applicazione non valida: {self.path}")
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

    def assign_slots(self, keys):
        with self._lock:
            new = sorted(key for key in set(keys) if key not in self._data["order"])
            if not new:
                return False
            self._save({**self._data, "order": [*self._data["order"], *new]})
            return True

    def reset_camera(self, key):
        with self._lock:
            cameras = {name: value for name, value in self._data["cameras"].items() if name != key}
            self._save({**self._data, "cameras": cameras})

    def modes(self, key):
        modes = self.camera(key).get("modes", {})
        if not isinstance(modes, dict) or any(not isinstance(modes.get(name, default), bool)
                                              for name, default in (("MaxFrameRate", True), ("CenterRegion", True))):
            raise ValueError(f"Modalità salvate della telecamera non valide: {key}")
        return {"MaxFrameRate": modes.get("MaxFrameRate", True), "CenterRegion": modes.get("CenterRegion", True)}

    def manual_values(self, key):
        settings = self.camera(key)
        values = settings.get("manual_values", {})
        features = settings.get("features", {})
        if not isinstance(values, dict) or not isinstance(features, dict):
            raise ValueError(f"Valori manuali della telecamera non validi: {key}")
        values = {name: values.get(name, features.get(name)) for name in MANUAL_FIELDS}
        values = {name: value for name, value in values.items() if value is not None}
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in values.values()):
            raise ValueError(f"Valori manuali della telecamera non validi: {key}")
        return values

    def save_camera_defaults(self, key, initial):
        with self._lock:
            settings = self.camera(key)
            actual = initial["settings"]
            modes = settings.setdefault("modes", {})
            modes.setdefault("MaxFrameRate", True)
            modes.setdefault("CenterRegion", True)
            for name in AUTOMATIC_CONTROLS:
                feature = actual.get(name, {})
                if feature.get("available") and feature.get("value") == "Continuous":
                    settings.setdefault("features", {}).setdefault(name, "Continuous")
                elif name == "GainAuto" and feature.get("available") and feature.get("value") == "Off":
                    settings.setdefault("features", {}).setdefault(name, "Off")
            manual = settings.setdefault("manual_values", {})
            for name, value in initial["manual_values"].items():
                manual.setdefault(name, value)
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
            manual_values = settings.setdefault("manual_values", self.manual_values(key))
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
                    continue
                value = actual[name]
                if not value["available"]:
                    raise ValueError(f"Impossibile rileggere l'impostazione applicata: {name}.")
                if name in MANUAL_FIELDS:
                    manual_values[name] = value["value"]
                    features.pop(name, None)
                    continue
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
            for name in MANUAL_FIELDS:
                features.pop(name, None)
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
        features = {name: value for name, value in settings.get("features", {}).items() if name not in MANUAL_FIELDS}
        if features:
            steps.append(features)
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
