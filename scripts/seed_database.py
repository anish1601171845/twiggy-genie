"""Convenience wrapper. The implementation lives in backend/scripts/seed_database.py (run from backend/)."""
import os
import runpy
import sys

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
runpy.run_module("scripts.seed_database", run_name="__main__")
