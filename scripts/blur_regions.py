"""Blur manually marked rectangles on a 30 fps cut before adding titles."""
import argparse
import csv
from pathlib import Path
import sys
import studio

HEADER = ["first_frame", "stop_frame", "x0", "y0", "x1", "y1", "width", "height"]


def read_boxes(path, width, height, count):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        if next(rows, None) != HEADER:
            raise ValueError("请使用 templates/regions.csv 的列名与顺序")
        for line, row in enumerate(rows, 2):
            if not row:
                continue
            start, stop, x0, y0, x1, y1, w, h = map(int, row)
            if not (0 <= start < stop <= count):
                raise ValueError(f"第 {line} 行帧范围越界")
            if min(w, h) < 16 or w % 2 or h % 2:
                raise ValueError(f"第 {line} 行宽高应为至少 16 的偶数")
            if min(x0, y0, x1, y1) < 0 or max(x0, x1) + w > width or max(y0, y1) + h > height:
                raise ValueError(f"第 {line} 行区域超出画面")
            yield start, stop, x0, y0, x1, y1, w, h


def graph(boxes):
    # Crop and overlay share the same normalized presentation time.
    filters = ["[0:V:0]setpts=PTS-STARTPTS,format=yuv420p[v0]"]
    for i, (start, stop, x0, y0, x1, y1, w, h) in enumerate(boxes):
        def pos(a, b):
            u = f"clip((t*30-{start})/{max(1,stop-1-start)},0,1)"
            return f"2*floor(({a}+({b-a})*{u})/2)"
        x, y = pos(x0, x1), pos(y0, y1)
        active = f"between(round(t*30),{start},{stop-1})"
        filters.extend([
            f"[v{i}]split=2[src{i}][patch{i}]",
            f"[patch{i}]crop={w}:{h}:'{x}':'{y}',gblur=sigma=24:steps=3[blur{i}]",
            f"[src{i}][blur{i}]overlay=x='{x}':y='{y}':enable='{active}'[v{i+1}]",
        ])
    return ";".join(filters)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("regions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    src, dest = args.source.resolve(strict=True), args.output.absolute()
    if not src.is_file() or src.suffix.lower() != ".mp4":
        parser.error("请提供 Studio 导出的 MP4")
    if dest.exists() or dest.is_symlink() or dest.suffix.lower() != ".mp4":
        parser.error("请指定新的 MP4 文件")
    info = studio.probe(src)
    if info["fps"] != "30/1" or info["codec"] != "h264":
        parser.error("只支持 Studio 的 30 fps 恒定帧率 H.264 母版")
    frames = round(info["duration"] * 30)
    boxes = list(read_boxes(args.regions, info["width"], info["height"], frames))
    if not boxes:
        parser.error("区域表为空，请在副本上标注需要模糊的片段")
    studio.call([studio.tool("ffmpeg"), "-v", "error", "-nostdin", "-n", "-protocol_whitelist",
                 "file,pipe", "-i", str(src), "-filter_complex", graph(boxes),
                 "-map", f"[v{len(boxes)}]", "-map", "0:a:0?", "-map_metadata", "-1",
                 "-map_chapters", "-1", "-c:a", "copy", "-c:v", "libx264", "-crf", "16",
                 "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dest)], True)
    result = studio.probe(dest)
    if round(result["duration"]*30) != frames or any(
            result[key] != info[key] for key in ("fps", "audio", "width", "height")):
        raise ValueError("输出与输入参数不一致，请复核")
    print(f"{dest} · 已应用 {len(boxes)} 段标注，请逐帧检查遮挡效果")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        sys.exit(f"处理停止 · {exc}")
