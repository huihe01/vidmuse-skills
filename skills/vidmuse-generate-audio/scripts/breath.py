"""Conservative pause editing for isolated VidMuse speech."""
from array import array
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Decode to stereo 48 kHz. Each millisecond has 96 interleaved samples.
SAMPLES = 96


def ffmpeg(*args, data=None):
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", *args],
        input=data, stdout=subprocess.PIPE, check=True, timeout=180,
    ).stdout


def pauses(pcm):
    # Measure energy every 10 ms, sampling both channels at 8 kHz.
    levels = []
    for i in range(0, len(pcm), 10 * SAMPLES):
        frame = pcm[i:i + 10 * SAMPLES]
        levels.append(sum(x*x for ch in (0, 1) for x in frame[ch::12]) / 160)
    if not levels:
        return []
    loud = sorted(levels)[int(len(levels) * 0.9)]
    # Only consider sustained dips 17 dB below speech, capped at -32 dBFS.
    threshold = min(loud * 0.02, 32768**2 * 10**(-3.2))
    gaps = []
    start = 0
    for i, level in enumerate(levels):
        if level < threshold:
            continue
        if i - start >= 25:
            # Keep consonants and word tails. Fade into a brief quiet pause.
            gaps.append(((start * 10 + 80) if start else 0, i * 10 - 80))
        start = i + 1
    if start and len(levels) - start >= 25:
        gaps.append((start * 10 + 100, len(pcm) // SAMPLES))
    return gaps


def fade(pcm, edge, direction):
    for ms in range(50):
        offset = (edge + ms if direction == 1 else edge - ms - 1) * SAMPLES
        gain = max(0, (ms - 15) / 35)
        for j in range(offset, offset + SAMPLES):
            pcm[j] = int(pcm[j] * gain)


def retime(subtitle, gaps):
    def shift(t):
        return t - sum(max(0, min(t, b) - a) for a, b in gaps)

    for group in ("sentences", "words"):
        for item in subtitle.get(group) or []:
            for key in ("start_ms", "end_ms"):
                item[key] = shift(item[key])
            if item["end_ms"] <= item["start_ms"]:
                raise ValueError("字幕在切点处重叠，请检查原始时间轴")
    return json.dumps(subtitle, ensure_ascii=False, indent=2).encode()


def process(source, save):
    target = source.with_name(source.stem + "-去气口.mp3")
    if any(os.path.lexists(p) for p in (target, target.with_suffix(".json"))):
        raise ValueError("去气口输出已存在，未覆盖")
    pcm = array("h", ffmpeg("-i", str(source), "-ac", "2", "-ar", "48000",
                            "-f", "s16le", "-"))
    gaps = pauses(pcm)
    if not gaps:
        print("未检测到可安全收短的气口，沿用原版")
        return source
    result = bytearray()
    last = 0
    for a, b in gaps:
        if a:
            fade(pcm, a, -1)
        if b < len(pcm) // SAMPLES:
            fade(pcm, b, 1)
        result.extend(pcm[last*SAMPLES:a*SAMPLES].tobytes())
        last = b
    result.extend(pcm[last*SAMPLES:].tobytes())
    # Use a seekable output so the MP3 encoder records delay and padding.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "edited.mp3"
        ffmpeg("-f", "s16le", "-ar", "48000", "-ac", "2", "-i", "-",
               "-b:a", "192k", str(path), data=result)
        save(target, path.read_bytes())
    print(f"处理 {len(gaps)} 处，时长 {len(result)/192000:.3f} 秒")
    meta = source.with_suffix(".json")
    if meta.is_file():
        subtitle = json.loads(meta.read_text(encoding="utf-8"))
        save(target.with_suffix(".json"), retime(subtitle, gaps))
    return target


def postprocess(source, save):
    try:
        return process(source, save)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"去气口或字幕处理未完成，原版已保留，无需重新合成：{exc}", file=sys.stderr)
        return False
