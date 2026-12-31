import os,subprocess,hashlib,pathlib,tempfile,json
p=pathlib.Path(os.environ["STUDIO_FIXTURES"])
def run(*cmd):
    subprocess.run(cmd,check=True,cwd=p)
if not (p/"fixtures.json").exists():
    with tempfile.TemporaryDirectory(dir=p) as scratch:
        a=pathlib.Path(scratch)/"test.aiff"
        run("/usr/bin/say","-v","Tingting","-r","185","-o",str(a),"你好，欢迎来到生产车间。现在开始视频测试，请检查画面和字幕。")
        run("ffmpeg","-hide_banner","-loglevel","error","-nostdin","-f","lavfi","-i","color=c=0x14334a:s=640x360:r=30:d=4","-f","lavfi","-i","testsrc2=s=640x360:r=30:d=4","-f","lavfi","-i","color=c=0xe7cd9a:s=640x360:r=30:d=4","-i",str(a),"-filter_complex","[0:v][1:v][2:v]concat=n=3:v=1:a=0[v];[3:a]apad,atrim=end=12[a]","-map","[v]","-map","[a]","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-ar","48000","中文 试片.mp4")
        run("ffmpeg","-v","error","-nostdin","-i","中文 试片.mp4","-an","-c","copy","无声.mov")
    (p/"fixtures.json").write_text(json.dumps({f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir()}))
d=json.loads((p/"fixtures.json").read_text())
assert all(hashlib.sha256((p/k).read_bytes()).hexdigest()==v for k,v in d.items())
print(len(d),"synthetic fixtures verified")
