#!/usr/bin/env python3
"""本地审片工具。只生成候选和分镜草稿，正式流程由 studio.py 管理。"""
from pathlib import Path
import argparse, csv, hashlib, json, math, os, re, subprocess, sys, tempfile, uuid

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(os.environ.get("STUDIO_TOOLS", ROOT / ".studio-tools")).expanduser().resolve()
sys.path.insert(0, str(ROOT / "scripts"))
import studio as v1

MODEL = "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b"
MODEL_PATH = TOOLS / "ggml-small.bin"
WHISPER = TOOLS / "whisper-cli"
FF = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file,pipe"]
def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def dependencies():
    try:
        import cv2, scenedetect
    except ImportError as error:
        raise ValueError("审片扩展缺失，请在当前 Python 环境安装 requirements-review.txt") from error
    cv2.setNumThreads(2)
    return cv2, scenedetect

def check_asr():
    need(WHISPER.is_file() and os.access(WHISPER,os.X_OK), "请先配置 whisper-cli")
    need(MODEL_PATH.is_file() and v1.digest(MODEL_PATH)==MODEL, "缺少 ggml-small.bin 或转写模型校验失败")

def doctor():
    for cmd in ["ffmpeg", "ffprobe"]:
        print(v1.call([v1.tool(cmd), "-version"], True).splitlines()[0].split(" Copyright")[0])
    encoders=v1.call([v1.tool("ffmpeg"), "-hide_banner", "-encoders"],True)
    need("libx264 " in encoders and " aac " in encoders,"请使用包含 libx264 和 AAC 编码器的 FFmpeg")
    print("核心剪辑工具可用")
    try:
        cv, sc = dependencies()
        print("分镜检测", sc.__version__, "· OpenCV", cv.__version__)
    except (ValueError,OSError) as error:
        print("选配 ·",error)
    if WHISPER.exists() and MODEL_PATH.exists():
        check_asr()
        print("本地转写 · 已找到可执行文件，small 多语言模型校验通过")
    else:
        print("选配 · 本地转写未配置")
    print("检查完成。未读取原片或改写项目。")

def safe_file(base, rel):
    p = Path(rel)
    need(not p.is_absolute() and p.parts and ".." not in p.parts, "路径越界")
    current = base
    for part in p.parts:
        current = current / part
        need(not current.is_symlink(), "不支持符号链接 " + str(rel))
    need(current.is_file() and current.resolve().is_relative_to(base.resolve()), "文件缺失或不在允许范围")
    return current

def read_project(pid):
    p = v1.project(pid)
    keys = ["state.json", "brief.md", "shotlist.csv"]
    frozen = {f:v1.digest(safe_file(p, f)) for f in keys}
    s = v1.load(p/"state.json")
    need(s["project"] == pid and s["version"] == 1 and s["fps"] == 30, "非对应的 Studio V1 项目")
    root = v1.source_root(s)
    need(Path(s["source_dir"]) == root, "原片目录已重定向，请复核授权")
    parent = p/v1.FOLDERS[1]
    need(not parent.is_symlink() and parent.is_dir() and parent.resolve().parent == p, "分镜目录不安全")
    need(not p.is_relative_to(root) and not parent.is_relative_to(root), "原片目录不能包含工作目录")
    return p, s, parent, frozen

def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)

def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.reader(f, strict=True) if any(v.strip() for v in r)]

def complete(tmp, dest, pid, frozen):
    need(read_project(pid)[3] == frozen, "项目有并发改动，已停止")
    need(not dest.exists() and not dest.is_symlink(), "目标已存在")
    tmp.rename(dest)
    print(dest)

def thumbnail(src, t, dest, cv):
    v1.call([*FF, "-ss", "%.6f" % t, "-i", str(src), "-map", "0:V:0",
             "-frames:v","1", "-vf","scale=480:270:force_original_aspect_ratio=decrease,pad=480:270:(ow-iw)/2:(oh-ih)/2,setsar=1",
             "-q:v","3",str(dest)], True)
    img = cv.imread(str(dest), cv.IMREAD_GRAYSCALE)
    need(img is not None, "无法提取缩略图，请检查片源 " + src.name)
    a = cv.resize(img,(9,8),interpolation=cv.INTER_AREA)
    h = sum(int(bit)<<i for i,bit in enumerate((a[:,1:]>a[:,:-1]).flat))
    return f"{h:016x}", round(float(img.mean()),1)

def transcribe(src, folder, lang):
    with tempfile.TemporaryDirectory(dir=folder) as cache:
        wav = Path(cache)/"speech.wav"
        v1.call([*FF,"-i",str(src),"-map","0:a:0","-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)],True)
        v1.call([str(WHISPER), "-m", str(MODEL_PATH), "-l", lang, "-t", "6", "-osrt",
                 "-of", str(folder/"speech"), "-f", str(wav)],True)
    need((folder/"speech.srt").is_file(), "未生成字幕")
    return "待校对" if (folder/"speech.srt").read_text().strip() else "未识别到对白"

def prepare(a):
    cv, sc = dependencies()
    p, s, parent, frozen = read_project(a.id)
    root = v1.source_root(s)
    if a.transcribe:
        check_asr()
    sources = a.source or [str(f.relative_to(root)) for f in sorted(root.rglob("*"))
                if f.suffix.lower() in v1.EXT and not f.is_symlink() and f.is_file()
                and not any(c.startswith(".") for c in f.relative_to(root).parts)]
    need(sources and len(sources)==len(set(sources)), "未找到视频或重复指定文件")
    name = "review_" + uuid.uuid4().hex[:10]
    data = dict(project=a.id, batch=name, target=s["seconds"], fps=s["fps"], created=v1.now(), media=[])
    hashes, signatures = {}, []
    with tempfile.TemporaryDirectory(dir=parent, prefix=".prepare-") as d:
        tmp = Path(d)
        for i, rel in enumerate(sources, 1):
            src = safe_file(root,rel)
            need(src==v1.source_file(s,rel) and rel.strip()==rel, "原片路径不兼容")
            print(f"检查 {i}/{len(sources)}  {rel}", flush=True)
            stat = src.stat()
            info = v1.probe(src)
            sha = v1.digest(src)
            key = f"M{i:04d}"
            folder = tmp/key
            folder.mkdir()
            item = dict(id=key,source=rel,sha256=sha,duplicate=hashes.get(sha),**info,scenes=[])
            hashes.setdefault(sha,key)
            found = sc.detect(str(src),sc.ContentDetector(),start_in_scene=True)
            need(found,"分镜解码失败 " + rel)
            end = info["duration"]
            need(abs(found[-1][1].seconds-end)<max(.5,end*.015), "分镜与原片时长不符，请人工核查 " + rel)
            cuts = [0.0]+[round(x.seconds,6) for x,_ in found[1:] if 0<x.seconds<end]+[end]
            lines = [["Start","End","Name"]]
            for j, (left,right) in enumerate(zip(cuts,cuts[1:]),1):
                tag = f"{key}-{j:04d}"
                stamp = (left+right)/2
                image = folder/(tag+".jpg")
                sig, lum = thumbnail(src,stamp,image,cv)
                similar = next((k for k,v,b in signatures if abs(b-lum)<20 and
                                bin(int(sig,16)^v).count("1")<=5),None)
                signatures.append((tag,int(sig,16),lum))
                item["scenes"].append(dict(id=tag,start=left,end=right,thumb=image.name,
                    midpoint=stamp,dhash=sig,thumbnail_luma=lum,similar=similar))
                lines.append([left,right,tag])
            write_csv(folder/"LosslessCut.csv",lines)
            item["speech"] = "无音轨" if not info["audio"] else "未请求"
            if info["audio"] and a.transcribe:
                item["speech"] = transcribe(src,folder,a.lang)
            if (folder/"speech.srt").exists():
                item["srt_sha256"] = v1.digest(folder/"speech.srt")
            need((stat.st_size,stat.st_mtime_ns)==(src.stat().st_size,src.stat().st_mtime_ns), "处理时原片已变化")
            data["media"].append(item)
        v1.dump(tmp/"index.json",data)
        encoded = json.dumps(data,ensure_ascii=False).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
        page = (ROOT/"workflows/review.html").read_text().replace("/*__INDEX__*/", encoded)
        (tmp/"审片.html").write_text(page, encoding="utf-8")
        complete(tmp,parent/name,a.id,frozen)

def seconds(value):
    value=value.strip().replace(",",".")
    need(re.fullmatch(r"(?:\d+:)?(?:\d+:)?\d+(?:\.\d+)?",value), "时间码格式有误 " + value)
    parts=[float(x) for x in value.split(":")]
    need(all(t<60 for t in parts[1:]),"分秒超出范围")
    return sum(t*60**i for i,t in enumerate(reversed(parts)))

def cues(path):
    last=0
    for block in re.split(r"\n[ \t]*\n", path.read_text(encoding="utf-8-sig").strip()):
        if not block: continue
        lines=block.splitlines()
        if lines[0].strip().isdigit(): lines.pop(0)
        need(len(lines)>=2 and " --> " in lines[0],"SRT 格式有误")
        start,end = map(seconds,lines[0].split(" --> "))
        need(start>=last and end>start,"SRT 重叠或顺序有误")
        last=end
        yield start,end," ".join(lines[1:]).strip()

def chosen(a,batch):
    # No input file can supply a source path. Only the batch's clip IDs are accepted.
    if a.selection:
        path=Path(a.selection).expanduser()
        need(path.is_file() and not path.is_symlink() and path.suffix.lower()==".json","请选择审片页保存的 JSON")
        obj=v1.load(path)
        need(obj["batch"]==batch["batch"] and obj["project"]==a.id,"选段来自其他项目或批次")
        for r in obj["clips"]:
            yield r["id"],float(r["start"]),float(r["end"]),r["label"]
    else:
        for key,filename in a.llc:
            path=Path(filename).expanduser()
            need(path.is_file() and not path.is_symlink() and path.suffix.lower()==".csv","请选择秒制 CSV")
            identified=re.fullmatch(r"(M[0-9]{4,})",path.parent.name)
            if identified:
                need(identified[1]==key, "选段表所在目录与原片编号不符")
                if path.parent.parent.name.startswith("review_"):
                    need(path.parent.parent.name==batch["batch"],"选段表来自不同批次")
            rows=read_csv(path)
            if rows and rows[0][:3]==["Start","End","Name"]: rows.pop(0)
            need(rows,"CSV 为空")
            for r in rows:
                need(len(r)>=2 and r[0] and r[1], "缺起止时间，不能把单点标记当成区间")
                auto=re.fullmatch(r"(M[0-9]{4,})-[0-9]{4,}",r[2]) if len(r)>2 else None
                need(not auto or auto[1]==key, "选段标签与原片编号不符")
                yield key,seconds(r[0]),seconds(r[1]),r[2] if len(r)>2 else ""

def fragment(item,start,end,label,subtitles,fps,warnings):
    length=round((end-start)*fps)
    need(length>0,"所选区间不足一帧")
    parts=[]
    cur=0
    def add(stop,text):
        nonlocal cur
        if stop>cur:
            left=start+cur/fps
            right=end if stop==length else start+stop/fps
            parts.append([item["source"],f"{left:.9f}",f"{right:.9f}",text,label])
            cur=stop
    for x,y,text in subtitles:
        if x>=end or y<=start: continue
        l=max(0,round((x-start)*fps))
        r=min(length,round((y-start)*fps))
        if x<start or y>end or r<=l:
            warnings.append(f'{item["id"]} {x:.3f}–{y:.3f} 字幕跨切点或不足一帧，需复听 "{text}"')
        add(l,"")
        add(r,text)
    add(length,"")
    return parts

def draft(a):
    p,s,parent,frozen=read_project(a.id)
    need(re.fullmatch(r"review_[0-9a-f]{10}", a.batch),"批次名错误")
    idx=safe_file(parent,Path(a.batch)/"index.json")
    batch=v1.load(idx)
    need(batch["project"]==a.id and batch["batch"]==a.batch,"批次与项目不匹配")
    media={m["id"]:m for m in batch["media"]}
    seen,rows,notes,edl={},[],[],[]
    corrected=dict(a.srt or [])
    need(len(corrected)==len(a.srt or []),"同一原片指定了多份校订稿")
    srt_hashes={}
    if a.llc:
        for key,fn in a.llc:
            need(key in media, "原片编号不在批次中")
            notes.append("核对秒制 CSV 与原片的对应关系 · "+Path(fn).name+" → "+media[key]["source"])
    for key,start,end,label in chosen(a,batch):
        need(re.fullmatch(r"M[0-9]{4,}",key) and key in media,"编号不属于本批次")
        m=media[key]
        if key not in seen:
            src=safe_file(v1.source_root(s),m["source"])
            need(src==v1.source_file(s,m["source"]) and v1.digest(src)==m["sha256"],"原片已更改，请重新选段")
            seen[key]=[]
            if key in corrected:
                speech=Path(corrected[key]).expanduser()
                need(speech.is_file() and not speech.is_symlink() and speech.suffix.lower()==".srt","校订稿必须是 SRT 文件")
                seen[key]=list(cues(speech))
                srt_hashes[key]=v1.digest(speech)
                notes.append(key+" 已采用指定的校订稿，请复核")
            elif m.get("srt_sha256"):
                speech=safe_file(idx.parent,key+"/speech.srt")
                srt_hashes[key]=v1.digest(speech)
                if srt_hashes[key]!=m["srt_sha256"]: notes.append(key+" 转写稿有人工修改，请复核")
                seen[key]=list(cues(speech))
        need(all(map(math.isfinite,[start,end])) and 0<=start<end<=m["duration"], "选段越界")
        need(isinstance(label,str) and not any(x in label for x in "\r\n\0"), "镜头说明需为单行")
        edl.append(dict(id=key,start=start,end=end,label=label,sha256=m["sha256"]))
        rows.extend(fragment(m,start,end,label,seen[key],s["fps"],notes))
    need(rows,"请至少选择一段")
    need(set(corrected)<=seen.keys(), "校订稿编号与选段不符")
    with tempfile.TemporaryDirectory(dir=parent,prefix=".draft-") as d:
        tmp=Path(d)
        write_csv(tmp/"shotlist.csv",[v1.FIELDS,*rows])
        result=v1.shots(tmp,s)
        v1.write_srt(tmp/"字幕草稿.srt",result,s["fps"])
        v1.dump(tmp/"edl.json",dict(batch=a.batch,project=a.id,segments=edl,srt_sha256=srt_hashes,
                    project_snapshot=frozen,sources={media[k]["source"]:media[k]["sha256"] for k in seen},
                    shotlist_sha256=v1.digest(tmp/"shotlist.csv")))
        (tmp/"复核.txt").write_text("未批准的候选稿。请核对镜头顺序、动作、专有名词、跨切点对白及字幕空档。\n"+"\n".join(notes)+"\n")
        print(f"校验通过，{len(edl)} 段 · {len(result)} 个含字幕或空档的分段 · {len(notes)} 项提醒")
        complete(tmp,parent/("draft_"+uuid.uuid4().hex[:10]),a.id,frozen)

def insert_into_empty_sheet(project, folder, confirmation):
    """Only after a person's explicit choice. Never replace edited rows or grants."""
    import fcntl
    p,s,parent,frozen=read_project(project)
    need(folder.parent==parent and re.fullmatch(r"draft_[a-f0-9]{10}",folder.name)
         and not folder.is_symlink(), "所选草稿不属于此项目")
    need(s["stage"]=="brief" and not s["approvals"], "已有进度，请由主导演核对并手动合并")
    edl=v1.load(safe_file(folder,"edl.json"))
    csv_file=safe_file(folder,"shotlist.csv")
    need(edl["project"]==project and v1.digest(csv_file)==edl["shotlist_sha256"]
         and edl["project_snapshot"]==frozen, "草稿或项目已变更，请复核并重新生成")
    rows=v1.shots(folder,s)
    need({r["source"]:v1.digest(r["path"]) for r in {i["source"]:i for i in rows}.values()}
         ==edl["sources"], "原片已变化，请重新审片")
    body=csv_file.read_bytes()
    expected=(",".join(v1.FIELDS)+"\n").encode()
    need(body.startswith(expected[:-1]+b"\r\n") and hashlib.sha256(body).hexdigest()==edl["shotlist_sha256"],"无法验证镜头表")
    official=p/"shotlist.csv"
    need(official.read_bytes()==expected,"正式镜头表已有内容，禁止覆盖")
    need(confirmation(),"用户未选择写入，已保留草稿")
    fd=os.open(official,os.O_RDWR|os.O_NOFOLLOW|os.O_APPEND)
    with os.fdopen(fd,"a+b",buffering=0) as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        f.seek(0)
        need(f.read()==expected and os.fstat(fd).st_nlink==1 and os.path.samestat(os.fstat(fd),official.stat())
             and read_project(project)[3]==frozen, "正式镜头表或项目有变动，停止写入")
        content=body.split(b"\n",1)[1]
        need(f.write(content)==len(content), "写入未完成，保留原草稿供核对")
        os.fsync(fd)
    print(f"已填入 {len(rows)} 行。尚未批准方案，请先补全 brief.md 并由本人复核。")

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="cmd",required=True)
    sub.add_parser("doctor",help="检查工具，不扫描素材")
    b=sub.add_parser("prepare",help="仅处理本项目已授权目录，生成可交互审片页")
    b.add_argument("id")
    b.add_argument("--source",action="append",help="仅处理指定的相对文件，可重复")
    b.add_argument("--transcribe",action="store_true",help="本地转写第一条音轨")
    b.add_argument("--lang",default="zh",choices=["zh","en","auto"])
    d=sub.add_parser("draft",help="从人工选择生成独立草稿，不写入正式镜头表")
    d.add_argument("id")
    d.add_argument("batch")
    d.add_argument("--srt",nargs=2,metavar=("编号","SRT"),action="append",help="选用人工校订的原片字幕，可重复")
    g=d.add_mutually_exclusive_group(required=True)
    g.add_argument("--selection",help="审片页导出的 JSON")
    g.add_argument("--llc",nargs=2,metavar=("编号","CSV"),action="append",help="编号和 LosslessCut 秒制 CSV，可重复")
    a=cli.parse_args()
    if a.cmd=="doctor": doctor()
    elif a.cmd=="prepare": prepare(a)
    else: draft(a)

if __name__=="__main__":
    try: main()
    except (ValueError,TypeError,KeyError,IndexError,OSError,OverflowError,RuntimeError,ImportError,csv.Error,subprocess.CalledProcessError) as e:
        sys.exit("停止处理 · "+str(e))
