#!/usr/bin/env python3
"""双击入口，保留 Studio 的人工审批边界。"""
from pathlib import Path
import os, shlex, subprocess, sys, json, argparse, re
sys.dont_write_bytecode=True
import local_video as local
v1=local.v1

def ask(label,default=""):
    val=input(label+(" ["+default+"]" if default else "")+"　").strip() or default
    local.need(val,"输入为空，已取消")
    return val

def drag(label):
    raw=ask(label+"（可从访达拖入）")
    if not Path(raw).expanduser().exists():
        words=shlex.split(raw)
        local.need(len(words)==1,"请每次只拖入一个路径")
        raw=words[0]
    path=Path(raw).expanduser()
    local.need(path.exists() and not path.is_symlink(),"找不到路径或选择了链接")
    return path.resolve()

def show(path):
    print("已保存到",path)
    if sys.stdin.isatty() and sys.platform=="darwin":
        subprocess.run(["/usr/bin/open",str(path)],check=False)

def tool(*args):
    cmd=[sys.executable,"-B",str(local.ROOT/"scripts/local_video.py"),*args]
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True)
    last=""
    for line in p.stdout:
        print(line.rstrip())
        last=line.strip()
    local.need(p.wait()==0,"本次未生成新版本")
    return Path(last)

def pid():
    code=ask("项目编号（英文、数字、连字符或下划线）")
    v1.project(code,False)
    return code

def prepare(new):
    code=pid()
    if new:
        dest=v1.project(code,False)
        local.need(not dest.exists(),"此项目已存在，请用菜单 2")
        title=ask("项目名称和期次")
        kind=ask("片型，例如车间实拍或展会采访")
        viewer=ask("目标受众")
        seconds=int(ask("目标秒数，1 至 600","30"))
        profile={"1":"portrait","2":"landscape","3":"square"}[ask("画幅　1 竖屏　2 横屏　3 正方形","1")]
        src=drag("只选本项目获准处理的原片文件夹")
        local.need(src.is_dir() and not dest.is_relative_to(src) and src not in
            [Path.home(),Path.home()/"Documents",Path.home()/"Desktop",Path.home()/"Downloads", Path("/"), Path("/Volumes")],
            "请指定本项目的原片子目录")
        audio="source" if ask("是否有权且需要在成片中保留所有现场声？输入 y 才保留","n").lower()=="y" else "silent"
    else:
        dest,s,_,_=local.read_project(code)
        src=v1.source_root(s)
        print("续用",s["title"],"·",s["seconds"],"秒 ·",s["stage"])
    language=ask("字幕　0 不转写　1 中文　2 英文　3 自动判断","0")
    lang={"0":None,"1":"zh","2":"en","3":"auto"}[language]
    print("将只读检查以下目录及其子文件夹，结果另存到本项目。")
    print(src)
    if ask("确认此目录均已授权？输入 y 继续","n").lower()!="y": return
    if new:
        v1.init(argparse.Namespace(id=code,title=title,seconds=seconds,profile=profile,source_dir=str(src),audio=audio))
        with (dest/"项目说明.txt").open('x',encoding='utf-8') as f:
            f.write(f"项目和期次　{title}\n片型　{kind}\n受众　{viewer}\n")
        print("项目已建立。正式方案前请将项目说明补进 brief.md。")
    directory=tool("prepare",code,*(["--transcribe","--lang",lang] if lang else []))
    show(directory/"审片.html")
    print("在审片页保存选段 JSON 后，回到菜单 3 生成镜头表草稿。")

def draft(use_csv):
    other=[]
    if use_csv:
        code=pid()
        batch=ask("审片批次名，例如 review_1234567890")
        _,_,parent,_=local.read_project(code)
        local.need(re.fullmatch(r"review_[0-9a-f]{10}",batch),"批次格式有误")
        data=v1.load(local.safe_file(parent,Path(batch)/"index.json"))
        for clip in data["media"]: print(clip["id"],clip["source"])
        while True:
            key=ask("原片编号，例如 M0001")
            path=drag("在 LosslessCut 另存的秒制 CSV")
            other+=["--llc",key,str(path)]
            if ask("再追加一条素材的选段？输入 y 追加","n").lower()!="y":break
    else:
        path=drag("审片页保存的 JSON")
        local.need(path.suffix.lower()=='.json' and path.is_file(),"请选择选段 JSON")
        obj=v1.load(path)
        code=ask("请核对并输入这份选段所属项目的编号")
        local.need(code==obj["project"],"项目不匹配")
        batch=obj["batch"]
        other=["--selection",str(path)]
    while ask("是否另有校订过的原片 SRT？输入 y 加入","n").lower()=="y":
        other+=["--srt",ask("原片编号，例如 M0001"),str(drag("校订后的 SRT"))]
    folder=tool("draft",code,batch,*other)
    show(folder)
    print("先核对复核.txt、镜头表和字幕。此步骤不会改正式镜头表，也不会记录任何批准。")

def main():
    while True:
        print("\n  ACCESSEN  /  本地视频工作流\n")
        print("  1   新项目 · 选择获准原片，生成审片页")
        print("  2   已有项目 · 新建审片批次")
        print("  3   审片页 JSON → 镜头表草稿")
        print("  4   LosslessCut CSV → 镜头表草稿")
        print("  5   查看本地操作指南")
        print("  6   检查工具和字幕模型")
        print("  7   把已复核草稿填入空白镜头表 · 不代为审批")
        print("  0   退出\n")
        try:
            n=ask("输入编号","0")
            if n=="0": return
            elif n in ("1","2"): prepare(n=="1")
            elif n in ("3","4"): draft(n=="4")
            elif n=="5": show(local.ROOT/"workflows/本地视频工作流.html")
            elif n=="6": tool("doctor")
            elif n=="7":
                code=pid()
                folder=drag("所选 draft_ 草稿文件夹")
                print(code,folder.name)
                local.insert_into_empty_sheet(code,folder,lambda: ask("仅对空白镜头表追加此草稿。确认请完整输入 填入","取消")=="填入")
            else: print("请输入 0 至 7")
        except (OSError,TypeError,ValueError,KeyError,subprocess.CalledProcessError) as err:
            print("操作停止 ·",err)
if __name__=="__main__":
    try: main()
    except (EOFError,KeyboardInterrupt): print("\n已退出")
