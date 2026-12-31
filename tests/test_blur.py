import csv
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Masks(unittest.TestCase):
    def test_position_time_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            video, out, sheet = (folder / f for f in ("demo.mp4", "review.mp4", "regions.csv"))
            pattern = "nullsrc=s=320x180:r=30:d=1,geq=lum='if(mod(floor(X/4),2),230,20)':cb=128:cr=128"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", pattern,
                            "-f", "lavfi", "-i", "sine=d=1", "-c:v", "libx264",
                            "-c:a", "aac", str(video)], check=True)

            def mark(*rows):
                with sheet.open("w", newline="") as f:
                    f.write((ROOT / "templates/regions.csv").read_text())
                    csv.writer(f).writerows(rows)
                return subprocess.run([sys.executable, "-B", str(ROOT / "scripts/blur_regions.py"),
                                       video, sheet, out], capture_output=True, text=True)
            self.assertNotEqual(mark([0, 31, 0, 0, 0, 0, 80, 80]).returncode, 0)
            self.assertNotEqual(mark([0, 30, 0, 0, 250, 0, 80, 80]).returncode, 0)
            self.assertFalse(out.exists())
            result = mark([5, 25, 0, 20, 240, 20, 80, 80], [0, 30, 0, 110, 0, 110, 40, 40])
            self.assertEqual(result.returncode, 0, result.stderr)
            raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out),
                                           "-pix_fmt", "gray", "-f", "rawvideo", "-"])
            self.assertEqual(len(raw), 320*180*30)
            def contrast(n, x, y=60):
                start = (n*180+y)*320+x
                return statistics.pstdev(raw[start:start+32])
            self.assertGreater(contrast(4, 20), 80)
            self.assertLess(contrast(5, 20), 15)
            self.assertLess(contrast(15, 148), 15)
            self.assertGreater(contrast(24, 20), 80)
            self.assertLess(contrast(24, 260), 15)
            self.assertGreater(contrast(25, 260), 80)
            self.assertLess(contrast(0, 4, 130), 15)
            self.assertNotEqual(mark([0, 30, 0, 0, 0, 0, 80, 80]).returncode, 0)
