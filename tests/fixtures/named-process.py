"""Synthetic Linux process with an explicit kernel name for procfs journeys."""
import ctypes
import sys
import time

assert ctypes.CDLL(None).prctl(15, sys.argv[1].encode(), 0, 0, 0) == 0
time.sleep(float(sys.argv[2]))
