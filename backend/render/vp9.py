"""Shared VP9 settings for exports and explicit lossless parity checks."""
import os
import math

def arguments(output, lossless=False):
    cores=max(1,os.cpu_count() or 1)
    width=int(output["width"])
    tiles=min(6,max(0,int(math.log2(max(1,width//256)))))
    return ["-c:v","libvpx-vp9","-threads",str(cores),"-row-mt","1",
        "-tile-columns",str(tiles),"-pix_fmt","yuv444p","-deadline","good",
        "-cpu-used","4","-b:v","0",
        *(["-lossless","1"] if lossless else ["-crf","18"]),
        "-colorspace","bt709","-color_primaries","bt709",
        "-color_trc","iec61966-2-1","-color_range","tv"]
