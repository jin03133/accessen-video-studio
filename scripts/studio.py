#!/usr/bin/env python3
"""Accessen Video Studio: local-only, human-gated video assembly."""
import argparse, csv, hashlib, json, math, os, pathlib, re, shutil, subprocess, sys, tempfile
from datetime import datetime, timezone
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=pathlib.Path(os.environ.get("STUDIO_PROJECTS", str(ROOT/"projects"))).expanduser().resolve()
EXT={".mp4",".mov",".m4v",".mkv",".avi",".webm",".mts",".mxf"}
FIELDS=["source","start_s","end_s","caption","description"]
FOLDERS=["01_原片","02_分镜与样片","03_初剪","04_发布版"]
def fail(msg): raise ValueError(msg)
def now(): return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
def dump(path,data):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        temp.write(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
    os.replace(temp.name, path)
def load(path): return json.loads(path.read_text(encoding="utf-8"))
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()
def tool(name):
    x=shutil.which(name)
    if not x: fail("找不到 "+name+"，请检查已有 FFmpeg 环境")
    return x
def call(args,capture=False):
    cp=subprocess.run(args,stdout=subprocess.PIPE if capture else None,stderr=subprocess.PIPE if capture else None,text=True)
    if cp.returncode: fail("命令失败: "+pathlib.Path(args[0]).name+" "+((cp.stderr or "")[-800:]))
    return cp.stdout if capture else None
def probe(path):
    d=json.loads(call([tool("ffprobe"),"-v","error","-protocol_whitelist","file,pipe","-show_streams","-show_format","-of","json",str(path)],True))
    v=next((v for v in d.get("streams",[]) if v.get("codec_type")=="video" and not v.get("disposition",{}).get("attached_pic")),None)
    if not v: fail("没有视频轨: "+path.name)
    duration=float(v.get("duration") or d["format"].get("duration") or 0)
    if not math.isfinite(duration) or duration<=0: fail("不能确认时长: "+path.name)
    return {"duration":duration,"width":v["width"],"height":v["height"],"codec":v["codec_name"],"fps":v.get("avg_frame_rate"),"audio":any(s.get("codec_type")=="audio" for s in d["streams"])}
def project(name,exists=True):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",name): fail("项目编号只能使用字母、数字、下划线、连字符，1～64 位")
    p=BASE/name
    if p.is_symlink() or p.resolve().parent!=BASE: fail("项目路径不安全")
    if exists and any((p/name).is_symlink() for name in [*FOLDERS, "state.json", "brief.md", "shotlist.csv", "审核记录.md", "QC报告.json", "平台文案草稿.md"]): fail("项目目录或配置文件包含链接")
    if exists and not (p/"state.json").is_file(): fail("项目未初始化")
    return p
def save(p,s): dump(p/"state.json",s)
def source_root(s):
    root=pathlib.Path(s["source_dir"]).resolve(strict=True)
    if root!=pathlib.Path(s["source_dir"]): fail("原片目录发生重定向")
    if not root.is_dir(): fail("指定源目录不可用")
    return root
def source_file(s,name):
    root=source_root(s); rel=pathlib.Path(name)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts: fail("素材路径必须位于指定原片目录")
    path=root/rel
    if path.resolve()!=path: fail("素材不能使用符号链接")
    if path.resolve().is_relative_to(root) is False or not path.is_file() or path.suffix.lower() not in EXT: fail("素材不可用或超出指定目录: "+name)
    return path
def init(a):
    if a.seconds<=0 or a.seconds>600: fail("V1 支持 1～600 秒")
    p=project(a.id,False)
    if p.exists(): fail("项目已存在，不覆盖")
    external=pathlib.Path(a.source_dir).expanduser().resolve(strict=True) if a.source_dir else None
    if external and p.is_relative_to(external): fail("项目目录不能位于原片目录内")
    if external and not external.is_dir(): fail("源目录必须是文件夹")
    p.mkdir(parents=True)
    for f in FOLDERS: (p/f).mkdir()
    size={"portrait":(1080,1920),"landscape":(1920,1080),"square":(1080,1080)}[a.profile]
    s={"version":1,"title":a.title,"project":a.id,"source_dir":str(external or p/FOLDERS[0]),"seconds":a.seconds,"width":size[0],"height":size[1],"fps":30,"audio":a.audio,"created":now(),"stage":"brief","approvals":{}}
    save(p,s)
    (p/"brief.md").write_text("# "+a.title+"\n\n- 受众待填写\n- 项目和期次待确认\n- 仅使用授权素材。批准前不渲染、不发布。\n- 目标时长 "+str(a.seconds)+" 秒\n",encoding="utf-8")
    (p/"shotlist.csv").write_text(",".join(FIELDS)+"\n",encoding="utf-8")
    (p/"平台文案草稿.md").write_text("# 平台文案（待审核）\n\n- 视频号：\n- 抖音：\n- 公众号：\n- LinkedIn（可选）：\n- 项目名、数据、客户标识与版权需人工确认。\n",encoding="utf-8")
    print(p)
def inspect(a,p,s):
    root=source_root(s); entries=[]; errors=[]
    for f in sorted(root.rglob("*")):
        if f.is_symlink() or not f.is_file() or f.suffix.lower() not in EXT: continue
        try:
            safe=source_file(s,str(f.relative_to(root)))
            entries.append({"source":str(f.relative_to(root)),**probe(safe)})
        except Exception as e: errors.append({"source":str(f.relative_to(root)),"error":str(e)})
    data={"generated":now(),"source_dir":str(root),"clips":entries,"errors":errors}
    dump(p/"media_index.json",data)
    print(json.dumps(data,ensure_ascii=False,indent=2))
def shots(p,s):
    rows=[]; total=0; cache={}
    with (p/"shotlist.csv").open(encoding="utf-8-sig",newline="") as f:
        rd=csv.DictReader(f)
        if not rd.fieldnames or any(k not in rd.fieldnames for k in FIELDS): fail("镜头表表头不正确")
        for idx,r in enumerate(rd,2):
            if not any(r.get(k) for k in FIELDS): continue
            name=r["source"].strip(); src=source_file(s,name)
            if src not in cache: cache[src]=probe(src)
            start,end=float(r["start_s"]),float(r["end_s"])
            if not all(math.isfinite(v) for v in (start,end)) or start<0 or end<=start or end>cache[src]["duration"]+0.02: fail("镜头时间越界，第 "+str(idx)+" 行")
            count=round((end-start)*s["fps"])
            if count<=0: fail("镜头不足一帧")
            if s["audio"]=="source" and not cache[src]["audio"]: fail("选择保留现场声，但某个镜头没有音轨；请先确认改为静音或换素材")
            total+=count
            rows.append({"source":name,"path":src,"start":start,"frames":count,"caption":r["caption"].strip(),"description":r["description"].strip()})
    if not rows: fail("镜头表为空")
    if abs(total-s["seconds"]*s["fps"])>1: fail("镜头表总时长与目标不符："+str(total/s["fps"])+" 秒")
    return rows
def plan_hash(p,s,rows):
    h=hashlib.sha256()
    h.update((p/"brief.md").read_bytes()); h.update(b"\x00"); h.update((p/"shotlist.csv").read_bytes())
    h.update(json.dumps({k:s[k] for k in ("source_dir","width","height","fps","seconds","audio")},sort_keys=True).encode())
    for src in sorted({r["path"] for r in rows}):
        h.update(str(src).encode()); h.update(bytes.fromhex(digest(src)))
    return h.hexdigest()
def require_plan(p,s):
    if not s["approvals"].get("plan"): fail("须先获得镜头表批准（approve plan）")
    rows=shots(p,s); h=plan_hash(p,s,rows)
    if s["approvals"]["plan"]["hash"]!=h: fail("镜头表、brief 或原片已变更，请重新批准 plan")
    return rows,h
def record(path): return {"file":str(path.relative_to(path.parents[1])),"sha256":digest(path)}
def valid_file(p,rec):
    f=p/rec["file"]
    if not f.is_file() or f.resolve().is_relative_to(p.resolve()) is False or digest(f)!=rec["sha256"]: fail("输出已变更或找不到，请重新渲染/审核")
    return f
def newversion(folder,prefix,ext):
    for n in range(1,10000):
        f=folder/(f"{prefix}_v{n:02d}."+ext)
        if not f.exists() and not f.is_symlink() and not f.with_suffix(".srt").exists() and not f.with_suffix(".srt").is_symlink(): return f
    fail("版本编号用完")
def approve(a,p,s):
    if not a.confirmed_by.strip(): fail("必须记录批准人")
    stamp={"by":a.confirmed_by,"time":now()}
    if a.gate=="plan":
        rows=shots(p,s); s["approvals"]={"plan":{**stamp,"hash":plan_hash(p,s,rows)}}; s["stage"]="plan_approved"
    elif a.gate=="preview":
        _,h=require_plan(p,s)
        rec=s.get("preview")
        if not rec or rec["plan"]!=h: fail("请先为当前方案生成样片")
        valid_file(p,rec); s["approvals"]["preview"]={**stamp,"hash":rec["sha256"]}
        s["approvals"].pop("final",None); s["stage"]="preview_approved"
    else:
        _,h=require_plan(p,s)
        require_preview(p,s,h)
        rec=s.get("cut")
        if not rec or rec["plan"]!=h or rec.get("preview")!=s["preview"]["sha256"]: fail("没有当前初剪")
        valid_file(p,rec); valid_file(p,rec["srt"])
        q=s.get("qc",{})
        if q.get("cut_sha256")!=rec["sha256"] or q.get("srt_sha256")!=rec["srt"]["sha256"] or not q.get("pass"): fail("须先完成当前初剪的技术质检")
        if not (p/"审核记录.md").is_file() or not (p/"审核记录.md").read_text(encoding="utf-8").strip(): fail("先保存人工审核记录.md")
        s["approvals"]["final"]={**stamp,"hash":rec["sha256"],"review_hash":digest(p/"审核记录.md")}
        s["stage"]="final_approved"
    save(p,s); print(s["stage"])
def require_preview(p,s,h):
    rec=s.get("preview")
    if not rec or rec.get("plan")!=h or s["approvals"].get("preview",{}).get("hash")!=rec["sha256"]: fail("须先批准当前样片")
    valid_file(p,rec)
def ts(frame,fps):
    ms=round(frame*1000/fps); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); sec,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"
def write_srt(path,rows,fps):
    out=[]; cur=0
    for row in rows:
        if row["caption"]: out.append(f'{len(out)+1}\n{ts(cur,fps)} --> {ts(cur+row["frames"],fps)}\n{row["caption"]}\n')
        cur+=row["frames"]
    path.write_text("\n".join(out),encoding="utf-8")
def render(a,p,s):
    rows,h=require_plan(p,s); preview=a.kind=="preview"
    if not preview: require_preview(p,s,h)
    else: rows=[{**r,"frames":min(r["frames"],2*s["fps"])} for r in rows[:3]]
    folder=p/(FOLDERS[1] if preview else FOLDERS[2])
    out=newversion(folder,"preview" if preview else "cut","mp4")
    ff=tool("ffmpeg"); w,height,fps=s["width"],s["height"],s["fps"]
    vf=f"scale={w}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps}"
    with tempfile.TemporaryDirectory(prefix="render-",dir=folder) as tmp:
        t=pathlib.Path(tmp); names=[]
        for i,r in enumerate(rows):
            name=f"seg{i:03d}.mp4"; names.append(name); dur=r["frames"]/fps
            cmd=[ff,"-hide_banner","-loglevel","error","-nostdin","-y","-ss",f'{r["start"]:.6f}',"-protocol_whitelist","file,pipe","-i",str(r["path"]),"-map","0:v:0","-t",f"{dur:.6f}","-vf",vf,"-frames:v",str(r["frames"]),"-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p"]
            if s["audio"]=="source": cmd+=["-map","0:a:0","-c:a","aac","-ar","48000","-ac","2"]
            else: cmd+=["-an"]
            call(cmd+[str(t/name)])
        (t/"concat.txt").write_text("".join("file '"+n+"'\n" for n in names),encoding="utf-8")
        combined=t/"combined.mp4"
        call([ff,"-hide_banner","-loglevel","error","-nostdin","-y","-f","concat","-safe","1","-i",str(t/"concat.txt"),"-c","copy","-movflags","+faststart",str(combined)])
        if plan_hash(p,s,shots(p,s))!=h: fail("渲染期间素材或方案变动，未提交输出")
        shutil.move(str(combined),str(out))
    rec={**record(out),"plan":h}
    if preview:
        s["preview"]=rec;s["approvals"].pop("preview",None);s["approvals"].pop("final",None);s["stage"]="preview_ready"
    else:
        srt=out.with_suffix(".srt"); write_srt(srt,rows,fps)
        s["cut"]={**rec,"preview":s["preview"]["sha256"],"srt":record(srt)}
        s["approvals"].pop("final",None);s.pop("qc",None);s["stage"]="cut_ready"
    save(p,s); print(out)
def qc(a,p,s):
    _,h=require_plan(p,s);require_preview(p,s,h)
    r=s.get("cut")
    if not r or r["plan"]!=h or r.get("preview")!=s["preview"]["sha256"]: fail("请先渲染当前初剪")
    f=valid_file(p,r); valid_file(p,r["srt"]); info=probe(f)
    checks={"size":(info["width"],info["height"])==(s["width"],s["height"]),"duration":abs(info["duration"]-s["seconds"])<=0.15,"h264":info["codec"]=="h264","fps":info["fps"]=="30/1","audio":info["audio"]==(s["audio"]=="source")}
    call([tool("ffmpeg"),"-hide_banner","-v","error","-nostdin","-xerror","-i",str(f),"-map","0:v:0","-f","null","-"])
    checks["decode"]=True
    report={"time":now(),"cut_sha256":r["sha256"],"srt_sha256":r["srt"]["sha256"],"pass":all(checks.values()),"info":info,"checks":checks,"visual_review":"人工核验现场、构图、文字、音轨。技术通过不等于发布批准"}
    dump(p/"QC报告.json",report);s["qc"]=report;s["stage"]="qc_pass" if report["pass"] else "qc_failed";save(p,s);print(json.dumps(report,ensure_ascii=False,indent=2))
    if not report["pass"]: fail("质检未通过")
def package(a,p,s):
    _,h=require_plan(p,s);require_preview(p,s,h);r=s.get("cut",{})
    approved=s["approvals"].get("final",{})
    if not r or r["plan"]!=h or r.get("preview")!=s["preview"]["sha256"] or approved.get("hash")!=r["sha256"] or approved.get("review_hash")!=digest(p/"审核记录.md"): fail("须先完成当前成片的定稿批准")
    if s.get("qc",{}).get("cut_sha256")!=r["sha256"] or not s["qc"]["pass"]: fail("缺少通过的技术质检")
    src=valid_file(p,r); sr=valid_file(p,r["srt"])
    folder=p/FOLDERS[3]
    dest=next((folder/f"release_v{n:02d}" for n in range(1,10000) if not (folder/f"release_v{n:02d}").exists()),None)
    if dest is None: fail("发布包版本编号用完")
    with tempfile.TemporaryDirectory(prefix="package-",dir=folder) as tmp:
        t=pathlib.Path(tmp); shutil.copy2(src,t/"clean_master.mp4"); shutil.copy2(sr,t/"字幕.srt")
        for suffix,w,he in [("竖屏",1080,1920),("横屏",1920,1080)]:
            call([tool("ffmpeg"),"-hide_banner","-v","error","-nostdin","-y","-ss",str(a.cover_second),"-i",str(src),"-frames:v","1","-vf",f"scale={w}:{he}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{he}:(ow-iw)/2:(oh-ih)/2",str(t/("封面_"+suffix+".jpg"))])
            if not (t/("封面_"+suffix+".jpg")).exists(): fail("封面时间超出视频")
        for f in ["brief.md","shotlist.csv","平台文案草稿.md","QC报告.json","审核记录.md"]: shutil.copy2(p/f,t/f)
        dest.mkdir()
        for child in t.iterdir(): shutil.move(str(child),str(dest/child.name))
    s["stage"]="packaged";s["last_package"]=str(dest.relative_to(p));save(p,s);print(dest)
def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest="cmd",required=True)
    i=sub.add_parser("init");i.add_argument("id");i.add_argument("--title",required=True);i.add_argument("--seconds",type=int,default=30);i.add_argument("--profile",choices=["portrait","landscape","square"],default="portrait");i.add_argument("--source-dir");i.add_argument("--audio",choices=["silent","source"],default="silent")
    for cmd in ("status","scan","validate","approve","render","qc","package"):
        x=sub.add_parser(cmd);x.add_argument("id")
        if cmd=="approve": x.add_argument("gate",choices=["plan","preview","final"]);x.add_argument("--confirmed-by",required=True)
        if cmd=="render":x.add_argument("kind",choices=["preview","cut"])
        if cmd=="package":x.add_argument("--cover-second",type=float,default=1)
    a=parser.parse_args()
    try:
        if a.cmd=="init":init(a);return
        p=project(a.id);s=load(p/"state.json")
        if a.cmd=="status":print(json.dumps(s,ensure_ascii=False,indent=2));return
        if a.cmd=="validate":rows=shots(p,s); print(f'镜头表有效：{len(rows)} 镜，{sum(r["frames"] for r in rows)/s["fps"]} 秒');return
        {"scan":inspect,"approve":approve,"render":render,"qc":qc,"package":package}[a.cmd](a,p,s)
    except (ValueError,OSError,KeyError,TypeError,OverflowError) as e:
        print("停止："+str(e),file=sys.stderr);sys.exit(1)
if __name__=="__main__":main()
