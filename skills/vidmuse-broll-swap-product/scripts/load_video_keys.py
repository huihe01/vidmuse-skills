"""Keep credentials outside the skill. Only the requested provider reaches the child."""
import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import warnings

SOURCES = {"ark": ("ark.json", "ARK_API_KEY"),
           "minimax": ("minimax.json", "MINIMAX_API_KEY")}

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("provider", choices=list(SOURCES))
    cli.add_argument("mode", choices=["setup","check","image","video"])
    args = cli.parse_args()
    filename, field = SOURCES[args.provider]
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
    dest = config/"vidmuse-broll-swap-product"/filename
    if args.mode == "setup":
        if dest.exists() or dest.is_symlink():
            sys.exit("已有配置，未覆盖。请先用 check 检查。")
        if not sys.stdin.isatty():
            sys.exit("请本人在本地交互终端运行 setup。不要将密钥发到聊天中。")
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            val = getpass.getpass("请输入本人 "+args.provider+" 密钥（输入隐藏） ").strip()
        except (getpass.GetPassWarning, EOFError):
            sys.exit("终端不支持隐藏输入，未写入。")
        if not val or any(c.isspace() for c in val):
            sys.exit("未填写有效值。")
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(dest, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
            json.dump({field:val},f)
        print("已保存到个人配置。未联网。")
        return
    try:
        val = os.environ.get(field) or json.loads(dest.read_text(encoding="utf-8-sig"))[field]
        if not isinstance(val,str) or not val.strip() or any(x in val for x in ("\0","\n","\r")):
            raise ValueError
    except (OSError,ValueError,KeyError,TypeError):
        sys.exit(args.provider+" 缺少有效配置。请本人运行 setup 或设置 "+field+" 环境变量。")
    if args.mode=="check":
        print(args.provider+" 本地配置可读。尚未验证权限和余额。")
        return
    if args.provider=="minimax" and args.mode=="image":
        sys.exit("生图使用 ark。")
    env=os.environ.copy()
    for _, key in SOURCES.values():
        env.pop(key,None)
    env[field]=val.strip()
    script=Path(__file__).resolve().parent/"generate.py"
    sys.exit(subprocess.call([sys.executable,"-I",str(script),args.mode,args.provider],env=env))

if __name__=="__main__":
    main()
