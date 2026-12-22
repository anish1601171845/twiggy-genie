"""Convenience wrapper. The implementation lives in backend/scripts/generate_demo_data.py (run from backend/)."""
import os
import runpy
import sys

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
runpy.run_module("scripts.generate_demo_data", run_name="__main__")
