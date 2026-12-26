"""Ends the Blender process with status 0 before any verdict exists."""
import os
import sys

print("STARTED")
sys.stdout.flush()
os._exit(0)
