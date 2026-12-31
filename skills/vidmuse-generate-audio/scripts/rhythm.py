"""Local short-video pacing. Source cues are speech locations, SRT cues are targets."""
from array import array
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from breath import ffmpeg

# 48 kHz, stereo, signed 16-bit PCM.
FRAME = 192


def clock(value):
    h, m, s, ms = map(int, re.split(r"[:,.]", value))
    if m >= 60 or s >= 60:
        raise ValueError("SRT 时间无效")
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def timeline(path):
    items = []
    stamp = r"(\d+:\d\d:\d\d[,.]\d{3})"
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        match = re.fullmatch(stamp + r"\s*-->\s*" + stamp, lines[1]) if len(lines) >= 3 else None
        if not match:
            raise ValueError("请提供带编号和台词的标准 SRT")
        a, b = map(clock, match.groups())
        if a >= b or (items and a < items[-1]["end_ms"]) or b > 3600000:
            raise ValueError("目标时间须递增、不重叠，且在一小时内")
        items.append(dict(start_ms=a, end_ms=b, text="".join(lines[2:])))
    return items


def key(text):
    return re.sub(r"[\s，。！？、；,!?;：:]", "", text)


def boundaries(raw, source, targets, fixed):
    # Anchor the script to source captions. Within a merged caption, use the
    # text ratio only to locate a search region; cut in a low-energy gap.
    marks = {}
    pos = 0
    spans = []
    for i, cue in enumerate(source):
        a, b = cue["start_ms"], cue["end_ms"]
        size = len(key(cue["text"]))
        if not size or not 0 <= a < b <= len(raw)//FRAME + 50 or (i and a < source[i-1]["end_ms"]):
            raise ValueError("请检查源字幕时间轴")
        if i:
            marks[pos] = (source[i-1]["end_ms"] + a)//2
        spans.append((pos, pos+size, a, b))
        pos += size
    if "".join(key(c["text"]) for c in source) != "".join(key(c["text"]) for c in targets):
        raise ValueError("目标与源字幕台词不一致，请核对后本地重试")
    cuts = [0]
    pos = 0
    duration = len(raw)//FRAME
    for i, cue in enumerate(targets[:-1], 1):
        pos += len(key(cue["text"]))
        if i in fixed:
            cut = fixed[i]
        else:
            center = marks.get(pos)
            if center is None:
                lo, hi, a, b = next(v for v in spans if v[0] < pos < v[1])
                center = round(a + (b-a)*(pos-lo)/(hi-lo))
            radius = 130 if pos in marks else 550
            options = []
            for t in range(max(cuts[-1]+100, center-radius), min(duration-100, center+radius), 5):
                samples = array("h", raw[(t-20)*FRAME:(t+20)*FRAME])
                energy = sum(x*x for x in samples[::12])/320
                if energy < 110000:
                    options.append((energy + (t-center)**2/4, t))
            if not options and pos not in marks:
                raise ValueError(f"第 {i} 句后无可靠停顿，回听后用 --cut {i}=源毫秒 指定")
            cut = min(options)[1] if options else center
        if not cuts[-1] < cut < duration:
            raise ValueError(f"第 {i} 句切点无效")
        cuts.append(cut)
    return cuts + [duration]


def stretch(data, ms):
    # Correct small atempo timing deviations without trimming a word ending.
    speed = len(data)/(FRAME*ms)
    if speed < 0.5:
        # Do not stretch a short utterance unnaturally across a long shot.
        return data.ljust(ms*FRAME, b"\0")
    if speed > 4:
        raise ValueError("需要超过四倍速，请先核对时间轴")
    best = None
    for _ in range(4):
        rate = max(0.5, min(2, math.sqrt(speed)))
        part = ffmpeg("-f","s16le","-ar","48000","-ac","2","-i","-",
                      "-af",f"atempo={rate},atempo={rate}","-f","s16le","-",data=data)
        if not part:
            raise ValueError("片段太短，无法变速")
        delta = len(part) - ms*FRAME
        if best is None or abs(delta) < abs(best[0]):
            best = delta, part
        if abs(delta) <= 3*FRAME:
            break
        speed *= len(part)/(ms*FRAME)
    delta, part = best
    if abs(delta) > 15*FRAME:
        raise ValueError("变速误差过大，请检查切点")
    result = array("h", part[:ms*FRAME])
    for i in range(min(384, len(result)//2)):
        gain = (i//2)/192
        result[i] = int(result[i]*gain)
        result[-1-i] = int(result[-1-i]*gain)
    return result.tobytes().ljust(ms*FRAME, b"\0")


def settings(values, count, kind):
    result = {}
    for value in values:
        number, sep, amount = value.partition("=")
        index = int(number)
        rate = int(amount) if kind == "cut" else float(amount)
        if not sep or not 1 <= index <= count or (kind == "rate" and not 0.7 <= rate <= 2):
            raise ValueError("检查句号、切点或倍速范围")
        result[index] = rate
    return result


def render(audio, save, args):
    meta = audio.with_suffix(".json")
    if not meta.exists():
        raise ValueError("缺少同名源字幕 JSON，请先标注实际语音时间")
    source = json.loads(meta.read_text(encoding="utf-8"))["sentences"]
    timed = args.timeline is not None
    cues = timeline(args.timeline) if timed else source
    if not cues or any(not key(c["text"]) for c in cues):
        raise ValueError("需要含台词的有效字幕")
    fixed = settings(args.cut, len(cues)-1, "cut")
    rates = settings(args.rate, len(cues), "rate")
    target = args.pace_output or audio.with_name(audio.stem + "-短视频.mp3")
    if target.suffix.lower() != ".mp3" or any(os.path.lexists(p) for p in (target, target.with_suffix(".json"))):
        raise ValueError("请用 --pace-output 指定未占用的 MP3 路径")
    raw = ffmpeg("-i", str(audio), "-ar","48000","-ac","2","-f","s16le","-")
    cuts = boundaries(raw, source, cues, fixed)
    out = bytearray()
    actual = []
    for i, cue in enumerate(cues, 1):
        left, right = cuts[i-1:i+1]
        size = right-left
        text = cue["text"]
        numbers = bool(re.search(r"[0-9A-Za-z]", text))
        start = len(out)//FRAME
        if timed:
            a, b = cue["start_ms"], cue["end_ms"]
            start = max(start, a)
            # Absorb overruns in existing gaps, never accelerate the next line to compensate.
            ms = b-a
            if i in rates:
                ms = round(size/rates[i])
            elif size/ms > 4:
                ms = round(size / (1.25 if numbers else 1.4))
                print(f"第 {i} 句超过四倍速，已自动放慢，请复听")
            elif size/ms > (1.35 if numbers else 1.55):
                print(f"第 {i} 句需 {size/ms:.2f} 倍，请回听并按需用 --rate 放慢")
        else:
            speed = 1.09
            if i in (1, len(cues)):
                speed = 1.13
            if numbers:
                speed = 1.04
            ms = round(size/rates.get(i, speed))
        if size < 100 or ms < 50:
            raise ValueError(f"第 {i} 句过短，请检查切点")
        out.extend(bytes(start*FRAME-len(out)))
        out.extend(stretch(raw[left*FRAME:right*FRAME], ms))
        actual.append(dict(text=text, start_ms=start, end_ms=start+ms))
        requested = f"目标 {a}–{b} " if timed else ""
        rate = "原速补静音" if size/ms < 0.5 else f"{size/ms:.2f}x"
        print(f"{i} 源 {left}–{right} {requested}成品 {start}–{start+ms} ms {rate}")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"pace.mp3"
        ffmpeg("-f","s16le","-ar","48000","-ac","2","-i","-","-b:a","192k",str(path),data=out)
        save(target, path.read_bytes())
    data = dict(text="".join(c["text"] for c in cues), sentences=actual, words=[])
    save(target.with_suffix(".json"), json.dumps(data, ensure_ascii=False, indent=2).encode())


def process(audio, save, args):
    try:
        render(audio, save, args)
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"短视频处理未完成，可用 pace 本地重试，无需重新合成：{exc}", file=sys.stderr)
        return False
