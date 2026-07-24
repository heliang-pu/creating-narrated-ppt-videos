import importlib.util
import sys
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "creating-narrated-ppt-videos" / "scripts"


def _load(name):
    path = SCRIPTS / f"{name}.py"
    if not path.exists():
        class MissingModule:
            def __getattr__(self, attribute):
                raise AssertionError(f"missing implementation: {path}")

        return MissingModule()
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ppt_notes = _load("ppt_notes")
pronunciation = _load("pronunciation")
subtitle_alignment = _load("subtitle_alignment")
verify_outputs = _load("verify_outputs")
render_subtitle_overlay = _load("render_subtitle_overlay")
write_social_copy = _load("write_social_copy")
