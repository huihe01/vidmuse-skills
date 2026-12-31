#!/bin/zsh
cd -- "${0:A:h}" || exit 1
/usr/bin/python3 -I -B -c 'import sys, runpy; sys.path.insert(0, "scripts"); runpy.run_path("scripts/auth.py", run_name="__main__")' login
result=$?
if (( result != 0 )); then
    if [[ -t 0 ]]; then
        read -r "?按回车键退出…"
    fi
    exit "$result"
fi

# Finder 启动的终端会在脚本返回后退出 shell。只关闭这个已结束的会话。
if [[ "$TERM_PROGRAM" == Apple_Terminal && -t 0 ]]; then
    /usr/bin/python3 -I -B - <<'PY'
import subprocess
import uuid

marker = "VidMuse STG " + uuid.uuid4().hex[:12]
print(f"\033]0;{marker}\007", end="", flush=True)

script = """
on run argv
    set marker to item 1 of argv
    tell application "Terminal"
        repeat 20 times
            delay 0.25
            repeat with win in windows
                repeat with sessionTab in tabs of win
                    if custom title of sessionTab is marker and (count of processes of sessionTab) is 0 then
                        if (count of tabs of win) is 1 then
                            close win
                        else
                            close sessionTab
                        end if
                        return
                    end if
                end repeat
            end repeat
        end repeat
    end tell
end run
"""
subprocess.Popen(
    ["/usr/bin/osascript", "-e", script, marker],
    start_new_session=True,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
PY
fi
