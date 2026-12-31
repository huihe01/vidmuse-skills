#!/usr/bin/env python3
"""将当前对话模型校对的逐段文本应用到 VidMuse 原始结果，保留时间轴。"""

import argparse
import io
import json
from pathlib import Path
import re
import sys
import zipfile


def revise(name, data, pairs):
    if not isinstance(pairs, list):
        raise ValueError(f"{name} 需要逐段的原文与校对文本")
    index = 0

    def checked(original):
        nonlocal index
        index += 1
        if index > len(pairs):
            raise ValueError(f"{name} 缺少第 {index} 段")
        pair = pairs[index - 1]
        if not isinstance(pair, list) or len(pair) != 2 or pair[0] != original:
            raise ValueError(f"{name} 第 {index} 段原文不匹配")
        text = pair[1]
        if not isinstance(text, str) or not text.strip() or any(c in text for c in "\r\n\t\0"):
            raise ValueError(f"{name} 第 {index} 段为空或含控制符")
        return text

    fmt = Path(name).suffix.lower()
    if fmt == ".json":
        doc = json.loads(data)
        segments = doc["segments"]
        if not segments and doc["text"].strip():
            raise ValueError(f"{name} 有正文但没有分段")
        for segment in segments:
            segment["text"] = checked(segment["text"])
        if segments:
            # 保留原文中相邻分段之间的空格，避免英文词粘连。
            cursor = 0
            pieces = []
            for original, corrected in pairs:
                start = doc["text"].find(original, cursor)
                if start < 0 or doc["text"][cursor:start].strip():
                    raise ValueError(f"{name} 全文与分段不一致")
                pieces.extend([doc["text"][cursor:start], corrected])
                cursor = start + len(original)
            if doc["text"][cursor:].strip():
                raise ValueError(f"{name} 存在未覆盖的正文")
            doc["text"] = "".join(pieces).strip()
        if any("words" in s for s in segments):
            doc["words_source"] = "original_asr"
        output = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    else:
        lines = data.decode("utf-8").split("\n")
        if fmt == ".txt":
            for i, line in enumerate(lines):
                if line:
                    lines[i] = checked(line)
        elif fmt == ".tsv" and lines[0] == "start\tend\ttext":
            for i, line in enumerate(lines[1:], 1):
                if line:
                    start, end, text = line.split("\t", 2)
                    lines[i] = f"{start}\t{end}\t{checked(text)}"
        elif fmt in (".srt", ".vtt"):
            for i, line in enumerate(lines):
                if re.fullmatch(r"\d+:\d\d:\d\d[,.]\d{3} --> \d+:\d\d:\d\d[,.]\d{3}", line):
                    text = checked(lines[i + 1])
                    if "-->" in text:
                        raise ValueError("字幕正文不能包含时间轴箭头")
                    lines[i + 1] = text
        else:
            raise ValueError(f"不支持的结果格式 {name}")
        output = "\n".join(lines)
    if index != len(pairs):
        raise ValueError(f"{name} 校对段数与原文不符")
    return output.encode()


def apply(source, edits):
    if not isinstance(edits, dict):
        raise ValueError("校对文件须为按文件名组织的 JSON 对象")
    if source.suffix == ".zip":
        buf = io.BytesIO()
        with zipfile.ZipFile(source) as archive, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
            names = archive.namelist()
            if not 1 <= len(names) <= 8 or len(names) != len(edits) or set(names) != set(edits):
                raise ValueError("校对文件与批量结果的文件名不一致")
            for i, name in enumerate(names, 1):
                if not re.fullmatch(rf"{i:03}\.(json|txt|srt|vtt|tsv)", name):
                    raise ValueError("仅支持 VidMuse 原始编号的批量结果")
                out.writestr(name, revise(name, archive.read(name), edits[name]))
        return buf.getvalue()
    if set(edits) != {source.name}:
        raise ValueError("校对文件名与原件不符")
    return revise(source.name, source.read_bytes(), edits[source.name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="原始单文件或批量 ZIP")
    parser.add_argument("edits", type=Path, help="逐段校对 JSON")
    args = parser.parse_args()
    result = apply(args.source, json.loads(args.edits.read_bytes()))
    target = args.source.with_suffix(".校对" + args.source.suffix)
    with target.open("xb") as file:
        file.write(result)
    print(target)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, TypeError, zipfile.BadZipFile) as exc:
        sys.exit(f"未完成校对，{exc}")
