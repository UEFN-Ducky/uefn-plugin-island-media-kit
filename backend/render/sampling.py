"""Source frame sampling follows the last presentation timestamp at the clock."""
import math
def frame_filter(clock):
    clock=float(clock)
    if not math.isfinite(clock) or clock<0:
        raise ValueError("Invalid source clock.")
    return "setpts=PTS-STARTPTS,fps=1:round=up:start_time="+format(clock,".12g")
