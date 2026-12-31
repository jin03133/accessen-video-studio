"""Create a synthetic ten-second plan. Leave the first approval to the user."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path
import studio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?", default="DEMO-001")
    args = parser.parse_args()
    cli = [sys.executable, "-B", str(Path(__file__).with_name("studio.py"))]
    subprocess.run([*cli, "init", args.id, "--title", "合成演示", "--seconds", "10",
                    "--profile", "landscape"], check=True)
    project = studio.project(args.id)
    source = project / studio.FOLDERS[0]
    rows = []
    for i, (pattern, length, title) in enumerate([
        ("color=c=0x15283d", 3, "开场"),
        ("testsrc2", 4, "运动测试"),
        ("color=c=0xd2dacb", 3, "结束"),
    ], start=1):
        clip = f"shot-{i}.mp4"
        settings = f"s=640x360:r=30:d={length}"
        spec = pattern + (":" if "=" in pattern else "=") + settings
        subprocess.run([studio.tool("ffmpeg"), "-v", "error", "-nostdin", "-n", "-f",
                        "lavfi", "-i", spec, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        str(source / clip)], check=True)
        rows.append([clip, 0, length, title, "FFmpeg 合成测试画面"])
    with (project / "shotlist.csv").open("a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    for action in ["scan", "validate"]:
        subprocess.run([*cli, action, args.id], check=True)
    print("镜头表已生成。核对后按 README 操作，当前没有批准记录。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"演示停止 · {exc}")
