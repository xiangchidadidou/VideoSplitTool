import argparse
import glob
import math
import os
import subprocess
import sys

import tkinter as tk
from tkinter import filedialog, messagebox


DEFAULT_FFMPEG_BIN_DIR = r"E:\env\ffmpeg\bin"


def resolve_ffmpeg_paths(ffmpeg_dir: str | None = None) -> tuple[str, str]:
    bin_dir = ffmpeg_dir or DEFAULT_FFMPEG_BIN_DIR
    ffprobe_candidate = os.path.join(bin_dir, "ffprobe.exe")
    ffmpeg_candidate = os.path.join(bin_dir, "ffmpeg.exe")
    ffprobe_cmd = ffprobe_candidate if os.path.isfile(ffprobe_candidate) else "ffprobe"
    ffmpeg_cmd = ffmpeg_candidate if os.path.isfile(ffmpeg_candidate) else "ffmpeg"
    return ffprobe_cmd, ffmpeg_cmd


def get_video_duration(input_path: str, ffmpeg_dir: str | None = None) -> float:
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"输入文件不存在: {input_path}")
    ffprobe_cmd, _ = resolve_ffmpeg_paths(ffmpeg_dir)
    try:
        result = subprocess.check_output(
            [
                ffprobe_cmd,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                input_path,
            ],
            stderr=subprocess.STDOUT,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未找到 ffprobe，请先安装 ffmpeg 并配置到 PATH") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"获取视频时长失败: {exc.output.decode(errors='ignore')}") from exc
    value = result.decode().strip()
    return float(value)


def split_video(input_path: str, segment_length: int = 15, min_total_length: int = 30, output_dir: str | None = None, ffmpeg_dir: str | None = None) -> tuple[int, float]:
    duration = get_video_duration(input_path, ffmpeg_dir=ffmpeg_dir)
    if duration <= min_total_length:
        return 0, duration

    if output_dir is None:
        output_dir = os.getcwd()
    os.makedirs(output_dir, exist_ok=True)

    base_name = os.path.splitext(os.path.basename(input_path))[0]
    pattern = os.path.join(output_dir, f"{base_name}_%d.mp4")

    before_files = set(glob.glob(os.path.join(output_dir, f"{base_name}_*.mp4")))

    _, ffmpeg_cmd = resolve_ffmpeg_paths(ffmpeg_dir)

    try:
        subprocess.run(
            [
                ffmpeg_cmd,
                "-y",
                "-i",
                input_path,
                "-c",
                "copy",
                "-map",
                "0",
                "-f",
                "segment",
                "-segment_time",
                str(segment_length),
                "-reset_timestamps",
                "1",
                "-segment_start_number",
                "1",
                pattern,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未找到 ffmpeg，请先安装 ffmpeg 并配置到 PATH") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("ffmpeg 执行失败") from exc

    after_files = set(glob.glob(os.path.join(output_dir, f"{base_name}_*.mp4")))
    created = len(after_files - before_files)
    return created, duration


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="输入视频文件路径")
    parser.add_argument(
        "-o",
        "--output-dir",
        default=None,
        help="输出目录，默认为当前运行目录",
    )
    parser.add_argument(
        "--segment-length",
        type=int,
        default=15,
        help="分段长度（秒），默认 15",
    )
    parser.add_argument(
        "--min-total-length",
        type=int,
        default=30,
        help="触发切割的最小总时长（秒），默认 30",
    )
    parser.add_argument(
        "--ffmpeg-dir",
        default=None,
        help="ffmpeg 可执行文件所在的 bin 目录",
    )
    return parser.parse_args()


def launch_gui() -> None:
    root = tk.Tk()
    root.title("视频分割工具")
    root.geometry("480x180")

    selected_path = tk.StringVar()
    status_text = tk.StringVar(value="请选择视频文件")
    segment_text = tk.StringVar(value="15")
    ffmpeg_dir_text = tk.StringVar(value="")

    def choose_file() -> None:
        path = filedialog.askopenfilename(
            filetypes=[
                ("视频文件", "*.mp4;*.mov;*.mkv;*.avi"),
                ("所有文件", "*.*"),
            ]
        )
        if path:
            selected_path.set(path)
            status_text.set("已选择文件")

    def run_split() -> None:
        path = selected_path.get()
        if not path:
            messagebox.showwarning("提示", "请先选择视频文件")
            return
        raw_segment = segment_text.get().strip()
        if not raw_segment.isdecimal():
            messagebox.showwarning("提示", "分段秒数必须为正整数")
            return
        segment_value = int(raw_segment)
        if segment_value <= 0:
            messagebox.showwarning("提示", "分段秒数必须大于 0")
            return
        ffmpeg_dir_raw = ffmpeg_dir_text.get().strip()
        ffmpeg_dir = ffmpeg_dir_raw or None
        if ffmpeg_dir is not None and not os.path.isdir(ffmpeg_dir):
            messagebox.showwarning("提示", "ffmpeg 路径无效，请填写包含 ffmpeg.exe 的目录")
            return
        try:
            status_text.set("正在切割...")
            root.update_idletasks()
            segments, duration = split_video(path, segment_length=segment_value, ffmpeg_dir=ffmpeg_dir)
            if duration <= 30:
                status_text.set("视频时长小于等于 30 秒，无需切割")
                messagebox.showinfo("完成", "视频时长小于等于 30 秒，无需切割")
            elif segments > 0:
                status_text.set(f"完成，生成 {segments} 段视频")
                messagebox.showinfo("完成", f"已生成 {segments} 段视频\n输出目录: {os.getcwd()}")
            else:
                status_text.set("未生成任何分段")
        except Exception as exc:
            status_text.set("发生错误")
            messagebox.showerror("错误", str(exc))

    frame = tk.Frame(root, padx=10, pady=10)
    frame.pack(fill="both", expand=True)

    entry = tk.Entry(frame, textvariable=selected_path, width=50)
    entry.grid(row=0, column=1, padx=(0, 5), pady=(0, 10), sticky="we")

    path_label = tk.Label(frame, text="视频路径：")
    path_label.grid(row=0, column=0, pady=(0, 10), sticky="e")

    choose_button = tk.Button(frame, text="浏览", command=choose_file)
    choose_button.grid(row=0, column=2, pady=(0, 10))

    segment_label = tk.Label(frame, text="分段秒数：")
    segment_label.grid(row=1, column=0, pady=(0, 10), sticky="e")

    segment_entry = tk.Entry(frame, textvariable=segment_text, width=10)
    segment_entry.grid(row=1, column=1, padx=(0, 5), pady=(0, 10), sticky="w")

    ffmpeg_label = tk.Label(frame, text="ffmpeg 路径：")
    ffmpeg_label.grid(row=2, column=0, pady=(0, 10), sticky="e")

    ffmpeg_entry = tk.Entry(frame, textvariable=ffmpeg_dir_text, width=50)
    ffmpeg_entry.grid(row=2, column=1, padx=(0, 5), pady=(0, 10), sticky="we", columnspan=2)

    start_button = tk.Button(frame, text="开始切割", command=run_split)
    start_button.grid(row=3, column=0, columnspan=3)

    status_label = tk.Label(frame, textvariable=status_text, anchor="w")
    status_label.grid(row=4, column=0, columnspan=3, pady=(10, 0), sticky="we")

    frame.columnconfigure(1, weight=1)

    root.mainloop()


def main() -> None:
    if len(sys.argv) == 1:
        launch_gui()
        return
    args = parse_args()
    if args.segment_length <= 0:
        print("分段长度必须为正整数")
        sys.exit(1)
    if args.ffmpeg_dir is not None and not os.path.isdir(args.ffmpeg_dir):
        print("ffmpeg 路径无效，请填写包含 ffmpeg.exe 的目录")
        sys.exit(1)
    segments, duration = split_video(
        input_path=args.input,
        segment_length=args.segment_length,
        min_total_length=args.min_total_length,
        output_dir=args.output_dir,
        ffmpeg_dir=args.ffmpeg_dir,
    )
    if duration <= args.min_total_length:
        print("视频时长小于等于阈值，不做切割")
    else:
        print(f"完成，生成 {segments} 段视频，时长约 {duration:.2f} 秒")


if __name__ == "__main__":
    main()
