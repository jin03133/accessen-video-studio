"""Export a separate SDR phone preview from a local review copy."""
import argparse
import sys
from pathlib import Path
import studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    src, dest = args.source.resolve(strict=True), args.output.absolute()
    if not src.is_file() or src.suffix.lower() not in studio.EXT:
        parser.error("请选择本地视频")
    if dest.suffix.lower() != ".mp4" or dest.is_symlink() or dest.exists():
        parser.error("请指定新的 MP4 文件名")
    info = studio.probe(src)
    if info["width"] == info["height"]:
        w, h = 720, 720
    elif info["width"] > info["height"]:
        w, h = 1280, 720
    else:
        w, h = 720, 1280
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30")
    studio.call([studio.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                 "-n", "-protocol_whitelist", "file,pipe", "-i", str(src),
                 "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
                 "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                 "-maxrate", "3000k", "-bufsize", "6000k", "-pix_fmt", "yuv420p",
                 "-profile:v", "main", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
                 "-ac", "2", "-movflags", "+faststart", str(dest)], True)
    output = studio.probe(dest)
    if ((output["width"], output["height"]) != (w, h) or output["codec"] != "h264"
            or output["audio"] != info["audio"] or abs(output["duration"] - info["duration"]) > 0.15):
        raise ValueError("预览版参数异常，请复查源文件与导出文件")
    print(dest)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(f"导出停止 · {exc}")
