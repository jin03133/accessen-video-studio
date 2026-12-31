"""离线集成检查。合成夹具由 tests/run_review.py 提供。"""
import os, sys, json, csv, tempfile, subprocess, unittest, shutil, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=Path(os.environ['STUDIO_FIXTURES'])
sys.path.insert(0, str(ROOT/'scripts'))
import local_video as lv

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

class Local(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=CACHE)
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        self.root=base/'source'
        self.root.mkdir()
        self.p=base/'projects'/'trial'
        self.env=dict(os.environ,STUDIO_PROJECTS=str(self.p.parent),PYTHONDONTWRITEBYTECODE='1')
        for f in ('中文 试片.mp4','无声.mov'):
            shutil.copyfile(CACHE/f,self.root/f)
        (self.root/'sub').mkdir()
        shutil.copyfile(self.root/'无声.mov', self.root/'sub/无声.mov')
        self.cli('init','trial','--title','合成试验','--seconds','6','--profile','landscape','--source-dir',str(self.root))
        self.parent=self.p/'02_分镜与样片'
        self.before=self.snapshot()

    def snapshot(self):
        return {str(f):digest(f) for t in [self.root,self.p] for f in t.rglob('*')
                if f.is_file() and not f.is_symlink() and self.parent not in f.parents}

    def cli(self,*args,fail=False):
        script='local_video.py' if args[0] in ('prepare','draft','doctor') else 'studio.py'
        r=subprocess.run([sys.executable, '-B',str(ROOT/'scripts'/script), *args], capture_output=True,text=True,env=self.env)
        if fail:
            self.assertNotEqual(r.returncode,0,r.stdout)
            self.assertNotIn("Traceback",r.stderr)
            return r.stderr
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout.strip()

    def test_real_asr_roundtrip(self):
        self.cli('prepare','trial','--transcribe','--lang','zh','--source','中文 试片.mp4','--source','无声.mov','--source','sub/无声.mov')
        b=next(self.parent.glob('review_*'))
        idx=json.loads((b/'index.json').read_text())
        self.assertEqual(idx['media'][2]['duplicate'],'M0002')
        self.assertEqual(idx['media'][1]['speech'],'无音轨')
        self.assertFalse((b/'M0002/speech.srt').exists())
        self.assertEqual(len(idx['media'][0]['scenes']),3)
        self.assertEqual(len(list(b.glob('M*/*.jpg'))),9)
        self.assertNotIn("/*__INDEX__*/",(b/'审片.html').read_text())
        text=(b/'M0001/speech.srt').read_text()
        print("本机中文转写",text,flush=True)
        self.assertIn("-->",text)
        self.assertRegex(text,r"字幕|视频|視頻|车间|車間|画面|畫面")
        f=b/'M0001/LosslessCut.csv'
        rows=lv.read_csv(f)
        self.assertEqual(rows[0],["Start","End","Name"])
        self.assertEqual([float(r[0]) for r in rows[1:]],[0,4,8])
        pick=b/'keep.csv'
        lv.write_csv(pick,[rows[0],["0","4","车间"],["8","10","转场"]])
        cmd=['draft','trial',b.name,'--llc','M0001',str(pick)]
        self.cli(*cmd)
        self.cli(*cmd)
        drafts=list(self.parent.glob("draft_*"))
        self.assertEqual(len(drafts),2)
        for name in ('shotlist.csv','字幕草稿.srt'):
            self.assertEqual(digest(drafts[0]/name),digest(drafts[1]/name))
        self.assertTrue((drafts[0]/'字幕草稿.srt').read_text().strip())
        self.assertEqual(self.before,self.snapshot())
        self.assertIn('批准',self.cli('render','trial','preview',fail=True))
        for args in [('render','trial','cut'),('package','trial'),('qc','trial')]:
            self.assertIn("批准",self.cli(*args,fail=True))
        self.assertIn('编号不符',self.cli('draft','trial',b.name,'--llc','M0002',str(f),fail=True))
        manual=b/'manual.srt'
        manual.write_text('1\n00:00:01,000 --> 00:00:02,000\n校订后\n')
        dest=Path(self.cli(*cmd,'--srt','M0001',str(manual)).splitlines()[-1])
        self.assertIn("校订后",(dest/"字幕草稿.srt").read_text())
        self.assertEqual(json.loads((dest/"edl.json").read_text())["srt_sha256"]["M0001"],digest(manual))
        if os.environ.get("STUDIO_UI_CHECK"):
            subprocess.run(["node",os.environ['STUDIO_UI_CHECK'],str(b/'审片.html'),str(b/'selection.json')],check=True)
            self.cli("draft","trial",b.name,"--selection",str(b/"selection.json"))
        (self.root/'中文 试片.mp4').write_bytes(b"changed synthetic input")
        self.assertIn("原片已更改",self.cli(*cmd,fail=True))

    def test_invalid_cuts_and_project_scope(self):
        self.cli('prepare','trial','--source','无声.mov')
        b=next(self.parent.glob('review_*'))
        sel=b/'picks.json'
        def draft(x,y,proj="trial",key="M0001",fail=True):
            sel.write_text(json.dumps(dict(batch=b.name,project=proj,clips=[dict(id=key,start=x,end=y,label="复核")])))
            return self.cli("draft","trial",b.name,"--selection",str(sel),fail=fail)
        for x,y in [(0,13),(-1,5),(5,5),(float("nan"),6),(0,float("inf")),(0,0.01),(0,5)]:
            draft(x,y)
        draft(0,6,proj="else")
        draft(0,6,key="../other")
        self.assertFalse(list(self.parent.glob('draft_*')))
        draft(1,7,fail=False)
        self.assertEqual(self.before,self.snapshot())
        (self.root/"redirect.mp4").symlink_to(self.p/"brief.md")
        self.assertIn("符号链接",self.cli("prepare","trial","--source","redirect.mp4",fail=True))
        self.assertIn("越界",self.cli("prepare","trial","--source","../escape.mp4",fail=True))
        self.cli('draft','trial','../escape','--selection',str(sel),fail=True)
        self.assertEqual(len(list(self.parent.glob("review_*"))),1)
        self.assertEqual(self.before,self.snapshot())

    def test_interactive_existing_and_new(self):
        def menu(*steps):
            result=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/video_menu.py')],input='\n'.join([*map(str,steps),'0','']),
                  capture_output=True,text=True,env=self.env)
            self.assertEqual(result.returncode,0,result.stderr)
            return result.stdout
        intro=['1','menu-test','合成示例一期','测试片','内部','6','2',str(self.root),'n','0']
        project=self.p.parent/'menu-test'
        menu(*intro,'n')
        self.assertFalse(project.exists())
        out=menu(*intro,'y')
        self.assertNotIn('操作停止',out)
        folder=project/'02_分镜与样片'
        review=next(folder.glob('review_*'))
        sel=review/'picks.json'
        sel.write_text(json.dumps(dict(batch=review.name,project='menu-test',clips=[dict(id='M0001',start=0,end=6,label='只读检查')])))
        self.assertNotIn('操作停止',menu(3,sel,'menu-test','n'))
        draft=next(folder.glob('draft_*'))
        state=digest(project/'state.json')
        sheet=project/'shotlist.csv'
        initial=digest(sheet)
        self.assertIn('未选择写入',menu(7,'menu-test',draft,'取消'))
        self.assertEqual(initial,digest(sheet))
        self.assertIn('已填入',menu(7,'menu-test',draft,'填入'))
        self.assertIn('有效',self.cli('validate','menu-test'))
        self.assertEqual(state,digest(project/'state.json'))
        self.assertIn('批准',self.cli('render','menu-test','preview',fail=True))
        after=digest(sheet)
        self.assertIn('操作停止',menu(7,'menu-test',draft,'填入'))
        self.assertEqual(after,digest(sheet))
        self.assertEqual(self.before,self.snapshot())


    def test_caption_gaps_and_timecodes(self):
        log=[]
        rows=lv.fragment(dict(id="M0001",source="one.mp4"),3,9,"a",[(2,4,"首"),(5,6,"中"),(8,11,"尾")],30,log)
        self.assertEqual([r[3] for r in rows],["首","","中","","尾"])
        self.assertEqual([round((float(r[2])-float(r[1]))*30) for r in rows],[30,30,30,60,30])
        self.assertEqual(len(log),2)
        self.assertEqual(lv.seconds("01:02:03,125"),3723.125)
        with self.assertRaises(ValueError): lv.seconds("00:60:01")

if __name__=="__main__":unittest.main(verbosity=2)
