"""VP9 export defaults and explicit parity settings."""
import unittest
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend/render'))
from vp9 import arguments
class VP9Tests(unittest.TestCase):
    def test_parallel_quality_and_lossless(self):
        with patch("vp9.os.cpu_count",return_value=16):
            normal=arguments({"width":1280})
            parity=arguments({"width":1280},lossless=True)
        self.assertEqual(normal[normal.index("-threads")+1],"16")
        self.assertEqual(normal[normal.index("-row-mt")+1],"1")
        self.assertEqual(normal[normal.index("-tile-columns")+1],"2")
        self.assertNotIn("-lossless",normal)
        self.assertEqual(normal[normal.index("-crf")+1],"18")
        self.assertEqual(parity[parity.index("-lossless")+1],"1")
        self.assertNotIn("-crf",parity)
    def test_small_width_no_tiles(self):
        with patch("vp9.os.cpu_count",return_value=None):
            args=arguments({"width":64})
        self.assertEqual(args[args.index("-threads")+1],"1")
        self.assertEqual(args[args.index("-tile-columns")+1],"0")
if __name__=="__main__": unittest.main()
