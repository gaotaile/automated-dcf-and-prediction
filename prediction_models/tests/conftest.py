import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / p) for p in ("prediction_models", "dcf_builder", "dcf_builder/tests")]
