import subprocess, sys, tempfile, unittest, pathlib, csv, json, os
ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "studio.py"
class Workflow(unittest.TestCase):
    def test_new_projects_and_approval_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, STUDIO_PROJECTS=tmp)
            def run(*args):
                return subprocess.run([sys.executable,str(CLI),*args],env=env,capture_output=True,text=True)
            r=run("init","test-one","--title","Synthetic test","--seconds","30")
            self.assertEqual(r.returncode,0,r.stderr)
            p=pathlib.Path(tmp)/"test-one"
            self.assertTrue((p/"state.json").is_file())
            self.assertTrue((p/"shotlist.csv").is_file())
            self.assertNotEqual(run("init","test-one","--title","New").returncode,0)
            r=run("render","test-one","preview")
            self.assertNotEqual(r.returncode,0)
            self.assertIn("批准",r.stderr)
            self.assertNotEqual(run("init","../escape","--title","invalid").returncode,0)
            self.assertFalse((pathlib.Path(tmp).parent/"escape").is_dir())
    def test_changed_shotlist_revokes_and_invalid_paths_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, STUDIO_PROJECTS=tmp)
            def run(*args):
                return subprocess.run([sys.executable,str(CLI),*args],env=env,capture_output=True,text=True)
            source = pathlib.Path(tmp)/"source"
            source.mkdir()
            subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                            "testsrc2=s=160x90:r=30:d=10","-c:v","libx264",str(source/"shot-1.mp4")],check=True)
            self.assertEqual(run("init","gate-test","--title","Synthetic gate test","--seconds","10","--source-dir",str(source)).returncode,0)
            p=pathlib.Path(tmp)/"gate-test"
            shot=p/"shotlist.csv"
            header="source,start_s,end_s,caption,description\n"
            shot.write_text(header+"../shot-1.mp4,0,10,,escape\n")
            self.assertNotEqual(run("validate","gate-test").returncode,0)
            shot.write_text(header+"shot-1.mp4,0,11,,out of bounds\n")
            self.assertNotEqual(run("validate","gate-test").returncode,0)
            shot.write_text(header+"shot-1.mp4,0,10,,approved test\n")
            a=run("approve","gate-test","plan","--confirmed-by","test fixture")
            self.assertEqual(a.returncode,0,a.stderr)
            self.assertNotEqual(run("render","gate-test","cut").returncode,0)
            shot.write_text(header+"shot-1.mp4,0,10,changed,changed test\n")
            r=run("render","gate-test","preview")
            self.assertNotEqual(r.returncode,0)
            self.assertIn("已变更",r.stderr)
            self.assertEqual(list((p/"02_分镜与样片").iterdir()),[])
            self.assertNotEqual(run("package","gate-test").returncode,0)
if __name__=="__main__": unittest.main()
