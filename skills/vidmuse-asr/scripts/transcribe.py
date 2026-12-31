#!/usr/bin/env python3
"""通过 VidMuse STG 同步转写本地音视频，仅使用 Python 标准库。"""

import argparse
import http.client
import io
import json
import os
from pathlib import Path
import re
import secrets
import sys
import zipfile

sys.dont_write_bytecode = True
AUTH_DIR = Path(__file__).resolve().parents[2] / "vidmuse-auth" / "scripts"
if not (AUTH_DIR / "vidmuse_auth.py").is_file():
    sys.exit("请将 vidmuse-auth 和 vidmuse-asr 放在同一父目录下")
sys.path.insert(0, str(AUTH_DIR))
import vidmuse_auth as auth

TYPES = {
    "json": "application/json",
    "txt": "text/plain",
    "srt": "application/x-subrip",
    "vtt": "text/vtt",
    "tsv": "text/tab-separated-values",
}
ERRORS = {
    400: "请检查参数、语言代码和文件格式",
    401: "请使用 vidmuse-auth 重新登录 STG",
    403: "请检查租户和工作台权限",
    413: "上传过大，请拆分文件或批次",
    422: "无法解码、没有音轨或单文件超过 30 分钟",
    429: "服务繁忙，请稍后再试",
    502: "语音推理失败",
    503: "转写服务不可用",
    504: "处理超时或取消，请拆分文件或批次",
}


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("files", type=Path, nargs="+", help="1 至 8 个音视频文件")
    parser.add_argument("--language", default="auto", help="源语言，如 auto、zh、en")
    parser.add_argument("--task", choices=["transcribe", "translate"], default="transcribe",
                        help="保留原语言，或翻译成英语")
    parser.add_argument("--output_format", choices=TYPES, default="json")
    parser.add_argument("--word_timestamps", action="store_true", help="在 JSON 中包含词时间")
    parser.add_argument("--vad", action="store_true", help="启用人声检测")
    parser.add_argument("--initial_prompt", default="", help="术语提示，最多 1024 字节")
    parser.add_argument("--output_dir", type=Path, default=Path.cwd(), help="默认当前目录")
    parser.add_argument("--timeout", type=int, default=240, help="网络超时秒数，默认 240")
    args = parser.parse_args()
    if len(args.files) > 8:
        parser.error("单次最多 8 个文件")
    if args.word_timestamps and args.output_format != "json":
        parser.error("--word_timestamps 仅支持 JSON")
    if len(args.initial_prompt.encode()) > 1024:
        parser.error("术语提示超过 1024 字节")
    if not re.fullmatch("[a-z]{2,3}|auto", args.language):
        parser.error("请使用小写语言代码或 auto")
    if not 1 <= args.timeout <= 86400:
        parser.error("超时秒数范围为 1 到 86400")
    return args


def multipart(args, boundary):
    fields = dict(language=args.language, task=args.task, output_format=args.output_format,
                  vad=str(args.vad).lower(), word_timestamps=str(args.word_timestamps).lower())
    if args.initial_prompt:
        fields["initial_prompt"] = args.initial_prompt
    prefix = f'--{boundary}\r\nContent-Disposition: form-data; name='
    parts = [f'{prefix}"{key}"\r\n\r\n{value}\r\n'.encode() for key, value in fields.items()]
    total = 0
    for i, path in enumerate(args.files, 1):
        if not path.is_file():
            raise ValueError(f"找不到普通文件 {path}")
        size = path.stat().st_size
        if not size:
            raise ValueError(f"空文件 {path}")
        total += size
        # 服务按内容解码，无需把本地文件名发送给服务器。
        header = f'{prefix}"file"; filename="media-{i}"\r\nContent-Type: application/octet-stream\r\n\r\n'
        parts.extend([header.encode(), (path, size), b"\r\n"])
    parts.append(f'--{boundary}--\r\n'.encode())
    length = total + sum(len(p) for p in parts if isinstance(p, bytes))
    if length > 210 * 1024**2:
        raise ValueError("请求超过 210 MiB，请拆分批次")
    return length, parts


def chunks(parts):
    for part in parts:
        if isinstance(part, bytes):
            yield part
            continue
        path, remaining = part
        with path.open("rb") as source:
            while remaining:
                block = source.read(min(remaining, 1024**2))
                if not block:
                    raise ValueError("上传时文件长度发生变化")
                remaining -= len(block)
                yield block


def transcribe(args):
    boundary = secrets.token_hex(24)
    length, parts = multipart(args, boundary)
    token = auth.access_token(active=True)
    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "multipart/form-data; boundary=" + boundary,
        "Content-Length": str(length),
    }
    conn = http.client.HTTPSConnection(auth.HOST, auth.PORT, timeout=args.timeout)
    try:
        conn.request("POST", "/api/v1/asr/transcriptions", body=chunks(parts), headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            reason = ERRORS.get(response.status, "请检查服务地址和接口状态")
            raise ValueError(f"HTTP {response.status}，{reason}")
        expected = TYPES[args.output_format] if len(args.files) == 1 else "application/zip"
        mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        if mime != expected:
            raise ValueError("响应格式不符，请检查服务地址")
        data = response.read()
    finally:
        conn.close()
    if len(args.files) > 1:
        names = [f"{i:03}.{args.output_format}" for i in range(1, len(args.files) + 1)]
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.namelist() != names or archive.testzip() is not None:
                raise ValueError("批量结果不完整")
    elif args.output_format == "json":
        result = json.loads(data)
        if not isinstance(result, dict) or not isinstance(result.get("segments"), list):
            raise ValueError("未返回有效的转写分段")
    return data


def main():
    args = arguments()
    name = "transcriptions.zip"
    if len(args.files) == 1:
        name = args.files[0].stem + "." + args.output_format
    output = args.output_dir.expanduser().absolute() / name
    output.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(output):
        raise ValueError(f"目标已存在，请更换 --output_dir 或移走原文件。{output}")
    data = transcribe(args)
    with output.open("xb") as target:
        target.write(data)
    print(output)


if __name__ == "__main__":
    try:
        main()
    except TimeoutError:
        sys.exit("网络超时，服务端可能仍在处理，未自动重试。")
    except (http.client.HTTPException, ConnectionError):
        sys.exit("连接中断或响应不完整，未自动重试。")
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        sys.exit(f"转写失败，{exc}")
