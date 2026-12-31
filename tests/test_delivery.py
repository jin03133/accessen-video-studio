"""Exercise all gates exclusively on generated test patterns."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class Delivery(unittest.TestCase):
    def test_synthetic_delivery(self):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, STUDIO_PROJECTS=root)

            def call(*args, script="studio.py", fail=False):
                result = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *args],
                                        env=env, text=True, capture_output=True)
                if fail:
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            pid = "synthetic"
            project = Path(root) / pid
            def approve(stage, fail=False):
                call("approve", pid, stage, "--confirmed-by", "synthetic test only", fail=fail)
            def probe(file):
                return json.loads(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(file)]))["streams"]

            call(pid, script="demo.py")
            call(pid, script="demo.py", fail=True)
            self.assertEqual(json.loads(call("status", pid))["approvals"], {})
            call("render", pid, "preview", fail=True)
            approve("plan")
            preview = Path(call("render", pid, "preview"))
            self.assertEqual(int(probe(preview)[0]["nb_frames"]), 180)
            call("render", pid, "cut", fail=True)
            approve("preview")
            cut = Path(call("render", pid, "cut"))
            self.assertEqual(int(probe(cut)[0]["nb_frames"]), 300)
            approve("final", fail=True)
            self.assertTrue(json.loads(call("qc", pid))["pass"])
            approve("final", fail=True)
            review = project / "审核记录.md"
            review.write_text("Synthetic test only\n", encoding="utf-8")
            approve("final")
            review.write_text("Changed test record\n", encoding="utf-8")
            call("package", pid, fail=True)
            approve("final")
            package = Path(call("package", pid, "--cover-second", "1"))
            self.assertEqual(cut.read_bytes(), (package / "clean_master.mp4").read_bytes())
            self.assertIn("00:00:10,000", (package / "字幕.srt").read_text(encoding="utf-8"))
            for name in ("封面_横屏.jpg", "封面_竖屏.jpg"):
                self.assertGreater((package / name).stat().st_size, 0)
            mobile = Path(root) / "phone.mp4"
            call(cut, mobile, script="mobile_preview.py")
            stream, = probe(mobile)
            self.assertEqual((stream["width"], stream["height"], stream["pix_fmt"]), (1280, 720, "yuv420p"))
            first = mobile.read_bytes()
            self.assertLess(first.index(b"moov"), first.index(b"mdat"))
            call(cut, mobile, script="mobile_preview.py", fail=True)
            self.assertEqual(mobile.read_bytes(), first)
            tone = Path(root) / "tone.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=s=180x320:r=30:d=1", "-f", "lavfi", "-i", "sine=d=1",
                            "-c:v", "libx264", "-c:a", "aac", str(tone)], check=True)
            phone = Path(root) / "portrait.mp4"
            call(tone, phone, script="mobile_preview.py")
            video, audio = probe(phone)
            self.assertEqual((video["width"], video["height"], audio["codec_name"]), (720, 1280, "aac"))
            cut.with_suffix(".srt").write_text("changed", encoding="utf-8")
            call("package", pid, fail=True)


if __name__ == "__main__":
    unittest.main()
