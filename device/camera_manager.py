"""Compatibility wrapper around MaixPy camera controls."""


class CameraManager:
    def __init__(self, registry):
        from maix import camera

        self.registry = registry
        values = registry.values()
        self.camera = camera.Camera(
            values["camera.width"],
            values["camera.height"],
            fps=values["camera.fps"],
            buff_num=values["camera.buffer_count"],
        )
        self._applied_revision = -1
        self.capabilities = {}

    def read(self):
        self.apply_dynamic_controls()
        return self.camera.read()

    def apply_dynamic_controls(self):
        if self._applied_revision == self.registry.revision:
            return
        values = self.registry.values()
        controls = {
            "hmirror": int(values["camera.hmirror"]),
            "vflip": int(values["camera.vflip"]),
            "luma": values["camera.luma"],
            # Current MaixPy exposes this historical typo in its public API.
            "constrast": values["camera.contrast"],
            "saturation": values["camera.saturation"],
        }
        self.capabilities = {}
        for name, value in controls.items():
            method = getattr(self.camera, name, None)
            if method is None:
                self.capabilities[name] = False
                continue
            try:
                method(value)
                self.capabilities[name] = True
            except Exception:
                self.capabilities[name] = False

        self._apply_exposure(values)
        self._applied_revision = self.registry.revision

    def _apply_exposure(self, values):
        try:
            from maix import camera
            mode = camera.AeMode.Auto if values["camera.auto_exposure"] else camera.AeMode.Manual
            self.camera.exp_mode(mode)
            self.capabilities["exp_mode"] = True
            if not values["camera.auto_exposure"]:
                self.camera.exposure(values["camera.exposure"])
                self.camera.gain(values["camera.gain"])
        except Exception:
            self.capabilities["exp_mode"] = False

    def close(self):
        self.camera.close()

