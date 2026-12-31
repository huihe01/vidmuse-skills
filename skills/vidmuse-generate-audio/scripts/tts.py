#!/usr/bin/env python3
"""VidMuse STG 独立口播合成。"""

import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import urlsplit
import uuid

sys.dont_write_bytecode = True
AUTH = Path(__file__).resolve().parents[2] / "vidmuse-auth" / "scripts"
VOICES = Path(__file__).resolve().parents[1] / "assets" / "voices"
HOST = "vidmuse-api-stg.huiheoa.com"
PORT = 9100
ERRORS = {
    400: "请检查文案、音色及合成参数",
    401: "请使用 vidmuse-auth 重新登录 STG",
    403: "请检查当前企业的工作台权限",
    404: "接口未部署或任务不可见，请核对账号和企业",
    409: "请求编号对应的输入不同，请核对原始参数",
    429: "服务繁忙",
    502: "上游服务或参考音频下载异常",
    503: "服务或 seed-audio-1.5 不可用",
}


def api(token, path, payload=None, key=None, multipart=None):
    headers = {"Authorization": "Bearer " + token}
    body = None
    expected = 200
    if multipart:
        body, boundary = multipart
        expected = 201
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    elif payload is not None:
        expected = 202
        headers["Content-Type"] = "application/json"
        headers["Idempotency-Key"] = key
        body = json.dumps(payload, ensure_ascii=False).encode()
    conn = http.client.HTTPSConnection(HOST, PORT, timeout=60)
    try:
        conn.request("POST" if body else "GET", "/api/v1/" + path, body, headers)
        response = conn.getresponse()
        if response.status != expected:
            reason = ERRORS.get(response.status, "请求失败，请检查 STG 服务")
            raise ValueError(f"HTTP {response.status}，{reason}")
        result = json.loads(response.read())
        if not isinstance(result, dict):
            raise ValueError("接口返回格式异常")
        return result
    finally:
        conn.close()


def save(path, data):
    # 在同目录完成写入后才发布，避免覆盖已有录音。
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        os.link(tmp.name, path)
    print(path, flush=True)


def download(link, path):
    # 签名链接自带下载授权，绝不转发 VidMuse 凭证或跟随重定向。
    url = urlsplit(link)
    if url.scheme != "https" or not url.hostname or url.username is not None:
        raise ValueError("音频链接无效")
    conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=90)
    try:
        conn.request("GET", url.path + ("?" + url.query if url.query else ""))
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"音频下载失败，HTTP {response.status}")
        data = response.read()
        if not (data.startswith(b"ID3") or
                (len(data) > 2 and data[0] == 255 and data[1] & 224 == 224)):
            raise ValueError("下载内容不是可识别的 MP3")
        save(path, data)
    except (OSError, http.client.HTTPException, UnicodeError) as exc:
        raise ValueError("下载或保存失败，请核对输出路径并通过原任务取回") from exc
    finally:
        conn.close()


def catalog():
    files = {}
    for path in sorted(VOICES.iterdir()):
        if path.suffix not in (".wav", ".mp3") or not path.is_file() or path.is_symlink():
            continue
        if path.stem in files:
            raise ValueError(f"内置音色重名：{path.stem}")
        files[path.stem] = path
    return files


def profiles(files):
    records = json.loads((VOICES.parent / "voices.json").read_text(encoding="utf-8"))
    by_name = {record["name"]: record for record in records}
    if (len(by_name) != len(records) or by_name.keys() != files.keys()
            or any(by_name[name]["file"] != path.name for name, path in files.items())):
        raise ValueError("内置样本与音色档案不一致，请核对 assets/voices.json")
    aliases = {}
    for name, record in by_name.items():
        names = record.get("aliases", [])
        if not isinstance(names, list):
            raise ValueError(f"音色别名应为列表：{name}")
        for alias in names:
            if not isinstance(alias, str) or not alias.strip() or alias in files or alias in aliases:
                raise ValueError(f"音色别名无效或重复：{alias}")
            aliases[alias] = name
    return by_name, aliases


def select(name):
    files = catalog()
    _, aliases = profiles(files)
    path = files.get(aliases.get(name, name))
    if not path:
        raise ValueError("未找到内置音色，请用 voices --details 查看名称和别名")
    return path


def upload(token, sample):
    boundary = uuid.uuid4().hex
    mime = "audio/wav" if sample.suffix == ".wav" else "audio/mpeg"
    data = sample.read_bytes()
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="voice{sample.suffix}"\r\nContent-Type: {mime}\r\n\r\n')
    body = head.encode() + data + f"\r\n--{boundary}--\r\n".encode()
    result = api(token, "video-generation/uploads", multipart=(body, boundary))
    url = urlsplit(result["url"])
    if (result["kind"] != "audio" or result["bytes"] != len(data)
            or url.scheme != "https" or not url.hostname or url.port not in (None, 443)
            or url.username is not None or url.fragment):
        raise ValueError("参考音频上传结果不符合 TTS 要求，未提交合成")
    return {"reference_audio_url": result["url"]}


def submit(token, args):
    samples = [select(name) for name in args.voice]
    body = payload(args, samples)
    key = args.request_id or uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", key):
        raise ValueError("请求编号格式无效")
    user = api(token, "auth/me")["user"]
    identity = [user["tenant"]["id"], user["user_id"]]
    # 旧回执以“憨熊”计算摘要，改名后仍使用同一标识恢复任务。
    receipt_names = ["憨熊" if p.stem == "熊二" else p.stem for p in samples]
    inputs = [identity, body, receipt_names,
              [hashlib.sha256(p.read_bytes()).hexdigest() for p in samples]]
    digest = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    folder = Path.home() / "Library/Caches/com.huihe.vidmuse.tts.stg"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt = folder / (key + ".json")
    print("request_id=" + key, file=sys.stderr, flush=True)
    # 同一请求必须复用首次上传返回的签名地址，不能重新签名。
    if receipt.exists():
        cached = json.loads(receipt.read_bytes())
        if cached["digest"] != digest:
            # 旧版省略 --speed 时序列化为整数 1，更早的回执还没有录音约束。
            # 只有完整摘要一致才恢复，不能覆盖用户显式指定的倍速。
            candidates = [body]
            if args.speed is None:
                candidates.append(dict(body, speed=1))
            candidates += [dict(item, prompt=args.text.strip()) for item in candidates]
            for candidate in candidates:
                inputs[1] = candidate
                digest = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
                if cached["digest"] == digest:
                    body = candidate
                    break
            else:
                raise ValueError("账号、企业或输入已变化，停止恢复")
        if cached.get("task_id"):
            return cached["task_id"]
        body["voices"] = cached["voices"]
    else:
        body["voices"] = [upload(token, sample) for sample in samples]
        with receipt.open("x") as f:
            os.fchmod(f.fileno(), 0o600)
            json.dump({"digest": digest, "voices": body["voices"]}, f)
    task = api(token, "tts/generate", body, key)["task_id"]
    print("已受理 task_id=" + task, file=sys.stderr, flush=True)
    with tempfile.NamedTemporaryFile(dir=folder, mode="w", delete=False) as f:
        json.dump({"digest": digest, "task_id": task}, f)
    os.replace(f.name, receipt)
    return task


def payload(args, refs):
    prompt = args.text.strip()
    if not 1 <= len(refs) <= 6:
        raise ValueError("请指定 1 至 6 个内置音色")
    speed = args.speed
    if speed is None:
        by_name, _ = profiles(catalog())
        speed = by_name[refs[0].stem]["recommended_speed"]
    if not prompt or not 0.5 <= speed <= 2:
        raise ValueError("文案不能为空，语速须在 0.5 到 2 之间")
    markers = {int(n) for n in re.findall(r"@音频(\d+)", prompt)}
    if (len(refs) > 1 or markers) and markers != set(range(1, len(refs) + 1)):
        raise ValueError("文案中的 @音频1、@音频2 等编号须与所选音色逐一对应")
    if not markers:
        prompt = "使用 @音频1 的音色朗读以下正文。\n正文：\n" + prompt
    prompt = (
        "【录音约束】全程只输出指定说话人的近讲纯人声干声。"
        "不要背景音乐、音效、环境声、混响或其他人声。停顿和换人时保持静音。"
        "只朗读台词，不读指令、角色标记和音频编号。\n"
    ) + prompt
    if len(prompt) > 10000:
        raise ValueError("1.5 最终提示超过 10000 字符")
    return dict(model="seed-audio-1.5", prompt=prompt, speed=speed,
                enable_subtitle=args.subtitle)


def retrieve(token, task, output, wait):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", task):
        raise ValueError("任务编号无效")
    print("task_id=" + task, file=sys.stderr, flush=True)
    deadline = time.monotonic() + wait
    while True:
        record = api(token, "tts/tasks/" + task)
        if record["task_id"] != task:
            raise ValueError("任务编号不匹配")
        status = record["status"]
        if status == "succeeded":
            break
        if status == "awaiting_confirmation":
            raise ValueError("任务待确认，可能已计费。仅查询原任务，不要重新提交")
        if status not in ("running", "queued", "canceling"):
            raise ValueError("任务失败、已取消或状态异常，请核对原任务")
        left = deadline - time.monotonic()
        if left <= 0:
            raise ValueError(f"任务仍为 {status}，稍后用 get 取回")
        time.sleep(min(3, left))
    result = record["result"]
    download(result["audio_url"], output)
    subtitle = result.get("subtitle_status", "missing")
    print(f"时长 {result.get('duration_ms')} ms，字幕 {subtitle}")
    if subtitle == "ready" and result.get("subtitle"):
        data = json.dumps(result["subtitle"], ensure_ascii=False, indent=2)
        save(output.with_suffix(".json"), data.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    voices = sub.add_parser("voices", help="列出可合成音色")
    voices.add_argument("--details", action="store_true", help="显示别名、剪辑场景、广告策略和语速建议")
    preview = sub.add_parser("preview", help="查看或复制本地样本")
    preview.add_argument("name", help="内置音色名或别名")
    preview.add_argument("-o", "--output", type=Path, help="可选，保留原始扩展名")
    speak = sub.add_parser("speak", help="提交一次合成并等待结果")
    source = speak.add_mutually_exclusive_group(required=True)
    source.add_argument("--text")
    source.add_argument("--file", type=Path, help="UTF-8 口播稿")
    speak.add_argument("--voice", action="append", required=True, help="内置音色名或别名，可重复")
    speak.add_argument("--speed", type=float, help="指定合成倍速，默认使用首个音色的推荐倍速")
    speak.add_argument("--subtitle", action="store_true")
    speak.add_argument("--request-id", help="同一次请求恢复时沿用原编号")
    edit = sub.add_parser("debreath", help="本地处理已有口播，不联网")
    edit.add_argument("audio", type=Path, help="原始 MP3 路径")
    get = sub.add_parser("get", help="只查询并下载已提交的任务")
    get.add_argument("task_id")
    pace = sub.add_parser("pace", help="本地调整已有 MP3 和同名字幕的短视频节奏")
    pace.add_argument("audio", type=Path)
    for cmd in (speak, get, pace):
        cmd.add_argument("--timeline", type=Path, help="脚本目标时间轴 SRT，台词须与音频一致")
        cmd.add_argument("--pace-output", type=Path, help="新的短视频 MP3 路径")
        cmd.add_argument("--rate", action="append", default=[], help="局部调整，例如 3=1.15")
        cmd.add_argument("--cut", action="append", default=[], help="指定第几句结束的源切点，例如 2=3600（毫秒）")
    for cmd in (speak, get):
        cmd.add_argument("--no-pace", action="store_true", help="跳过短视频节奏调整")
        cmd.add_argument("--no-debreath", action="store_true", help="仅保存未处理的原版")
        cmd.add_argument("--wait", type=int, default=300, help="等待秒数")
    for cmd in (speak, get):
        cmd.add_argument("-o", "--output", type=Path, required=True, help="新 MP3 文件路径")
    args = parser.parse_args()
    if args.command == "voices":
        files = catalog()
        items = [{"name": name, "file": path.name} for name, path in files.items()]
        if args.details:
            by_name, _ = profiles(files)
            items = [by_name[name] for name in files]
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return
    if args.command == "preview":
        sample = select(args.name)
        if not args.output:
            print(sample)
            return
        output = args.output.expanduser().absolute()
        if output.suffix.lower() != sample.suffix:
            raise ValueError("请使用样本原始扩展名 " + sample.suffix)
        output.parent.mkdir(parents=True, exist_ok=True)
        save(output, sample.read_bytes())
        return
    if args.command == "pace":
        import rhythm
        if not rhythm.process(args.audio.expanduser().absolute(), save, args):
            sys.exit(1)
        return
    if args.command == "debreath":
        from breath import postprocess
        source = args.audio.expanduser().absolute()
        if source.suffix.lower() != ".mp3" or not source.is_file():
            raise ValueError("请指定已有的 MP3 文件")
        if not postprocess(source, save):
            sys.exit(1)
        return
    if args.timeline:
        import rhythm
        if args.no_pace:
            parser.error("--timeline 不能与 --no-pace 同用")
        rhythm.timeline(args.timeline)
    if not (AUTH / "vidmuse_auth.py").is_file():
        sys.exit("请将 vidmuse-auth 与本技能放在同一父目录")
    sys.path.insert(0, str(AUTH))
    import vidmuse_auth as auth
    if (auth.HOST, auth.PORT) != (HOST, PORT):
        raise ValueError("需要 STG 版本的 vidmuse-auth")
    output = args.output.expanduser().absolute()
    if output.suffix.lower() != ".mp3" or os.path.lexists(output):
        raise ValueError("请指定尚不存在的 .mp3 输出文件")
    if os.path.lexists(output.with_suffix(".json")):
        raise ValueError("同名 JSON 已存在，请更换输出文件名")
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.command == "speak":
        if args.file:
            args.text = args.file.read_text(encoding="utf-8-sig")
        for name in args.voice:
            select(name)
        # Preserve the original subtitle flag for idempotent recovery.
        if not args.no_pace and not args.request_id:
            args.subtitle = True
        token = auth.access_token(active=True)
        task = submit(token, args)
    else:
        token = auth.access_token()
        task = args.task_id
    retrieve(token, task, output, args.wait)
    if not args.no_debreath:
        from breath import postprocess
        output = postprocess(output, save)
        if not output:
            return
    if not args.no_pace and (args.timeline or args.rate or args.cut or args.pace_output):
        import rhythm
        rhythm.process(output, save, args)


if __name__ == "__main__":
    try:
        main()
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        sys.exit("接口或输入格式异常，请检查原请求，不要重复合成")
    except ValueError as exc:
        sys.exit(str(exc))
    except (OSError, http.client.HTTPException):
        sys.exit("文件或网络异常，未自动重试。若已提交，请先核对原请求或任务编号")
