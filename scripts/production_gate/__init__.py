"""Part gate predicates.

Every module here answers ONE question about a mesh and returns check dicts
shaped {name, status, value, limit, note}. status is pass | fail | info | skip | waived.
No module claims physical evidence.

This package ships byte-identical in several repos under different folder names
(see GATE_MANIFEST.json); never hard-code the folder name in logic.
"""
import sys

sys.dont_write_bytecode = True

CHECKER_VERSION = "1.1.0"
# Folder name with dashes (production_gate -> production-gate): labels the
# entry script, STL header and manifest in whichever repo hosts this copy.
GATE_NAME = __name__.split(".")[0].replace("_", "-")
