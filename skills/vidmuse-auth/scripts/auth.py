#!/usr/bin/env python3
"""管理 macOS 钥匙串中的 VidMuse STG 会话。"""

import argparse
import getpass
import signal
import sys
import warnings

sys.dont_write_bytecode = True
import vidmuse_auth as auth


def choose(tenants):
    for number, tenant in enumerate(tenants, 1):
        print(f"{number}. {tenant['name']!r}")
    number = input("请选择企业编号：").strip()
    if not number.isdecimal():
        raise ValueError("请输入列表中的编号")
    return int(number) - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["login", "ensure", "status", "logout"])
    args = parser.parse_args()
    if args.command == "logout":
        auth.logout()
        print("已清除本机 VidMuse STG 会话")
        return
    if args.command == "login":
        if not sys.stdin.isatty():
            raise ValueError("请在自己的交互式终端登录，不接受管道输入")
        # Closing Terminal should unwind login_attempt just like Ctrl-C.
        signal.signal(signal.SIGHUP, signal.default_int_handler)
        with auth.login_attempt() as attempt:
            print("登录 VidMuse STG，成功后将替换本机各 Skill 共用的 STG 会话。")
            username = input("邮箱：").strip()
            warnings.simplefilter("error", getpass.GetPassWarning)
            user = auth.login(username, getpass.getpass("密码（隐藏输入）："), choose, attempt=attempt)
    else:
        user = auth.status(interactive=args.command == "ensure")
    print(f"STG 已登录  {user['username']!r}  企业 {user['tenant']['name']!r}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("登录已中止")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
