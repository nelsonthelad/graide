import importlib.util
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "psa_scan_overrides.py"
spec = importlib.util.spec_from_file_location("psa_scan_overrides", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_fixes_shift_only_the_named_edges():
    quad = np.float32([[10, 20], [110, 20], [110, 160], [10, 160]])
    fixed = module.apply_fixes(quad, {"top": 5, "left": -3})
    assert fixed.tolist() == [[7, 25], [110, 25], [110, 160], [7, 160]]
    assert quad.tolist()[0] == [10, 20]  # original untouched
