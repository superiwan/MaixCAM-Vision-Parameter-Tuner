"""Application bootstrap for board and local mock mode."""

import argparse
import json
import os
import time

from .parameter_registry import ParameterRegistry
from .runtime import MockRuntime, RealRuntime
from .server import start_server
from .state import TunerState


def _load_defaults(project_root):
    path = os.path.join(project_root, "profiles", "default.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle).get("parameters", {})
    except (OSError, ValueError):
        return {}


def run(mock=False, host="0.0.0.0", port=8000):
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    registry = ParameterRegistry(initial=_load_defaults(project_root))
    state = TunerState(registry)
    runtime = MockRuntime(state) if mock else RealRuntime(state)
    server = start_server(state, os.path.join(project_root, "web"), host=host, port=port)
    print("Vision tuner: http://%s:%s" % (host, server.server_port))
    try:
        if mock:
            while True:
                runtime.tick()
        else:
            from maix import app
            while not app.need_exit():
                try:
                    runtime.tick()
                except Exception as exc:
                    state.publish_error(exc)
                    print("runtime error:", exc)
                    time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        runtime.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="MaixCAM Vision Pipeline Tuner")
    # Maix launcher appends "auto_start" when it starts the configured boot app.
    # Keep it optional so MaixVision and local command-line runs remain unchanged.
    parser.add_argument("launch_mode", nargs="?", help=argparse.SUPPRESS)
    parser.add_argument("--mock", action="store_true", help="run API and UI without importing maix")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    run(mock=args.mock, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
