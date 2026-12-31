---
name: vidmuse-auth
description: 在 macOS 上登录 VidMuse STG、选择企业、核对当前账号和登录状态、切换账号或退出本机会话。供 vidmuse-asr 等同目录技能共享登录。仅用于 STG。
---

# VidMuse STG 登录

需要 macOS 和 Python 3.9 或更高版本，无需第三方包。固定访问 `https://vidmuse-api-stg.huiheoa.com:9100`。以下命令从本技能目录运行，其他目录请使用绝对路径。

## 自动登录与继续任务

用户要求登录或 Agent 安装套件后，在本技能目录执行以下命令，给命令预留至少 360 秒。已登录时直接返回账号和企业。只想查看状态时改用 `status`，不会弹窗。

```sh
python3 scripts/auth.py ensure
```

转写、配音和特效的在线请求已内置相同的登录流程，可直接运行。缺少会话或刷新返回 401 时，脚本打开 macOS 终端，等待最多 5 分钟。提醒用户在弹出的终端输入邮箱、隐藏密码并选择企业。保持原命令运行，验证成功后自动继续，不另起相同任务。取消、失败或超时后停止，不循环弹窗。网络、钥匙串错误和 403 按实际原因处理。

终端无法打开时，提示用户双击 [登录.command](登录.command) 或在自己的终端执行 `python3 scripts/auth.py login`。切换账号或企业时也用此手动方式。不要在对话、文件、命令行参数或环境变量中收集密码和令牌。

密码隐藏输入，只用于登录和选择企业，不保存。成功后替换当前 macOS 用户下各 VidMuse CLI 技能共用的一份 STG 会话。登录失败保留原会话。若系统提示钥匙串访问，请核对调用程序与服务名 `com.huihe.vidmuse.cli.stg`。

## 核对与退出

```sh
python3 scripts/auth.py status
python3 scripts/auth.py logout
```

- `status` 在线校验账号和企业，不延长空闲期限。登录过期时重新登录，网络异常时保留凭证。只在用户要退出时运行 `logout`。
- `logout` 清除本机共享会话，不影响浏览器登录，也不会撤销正在执行的请求。
- 钥匙串保存会话 ID 和刷新凭证。业务访问令牌只在请求进程中使用，不打印或写入文件。锁文件不含凭证。
- 用户主动发起转写时续期，连续 7 天未主动使用需要重新登录。不要用定时任务维持登录。企业或账号发生变化时先核对身份，再提交文件。

## 其他技能接入

在同一 Python 进程中导入 [vidmuse_auth.py](scripts/vidmuse_auth.py)。用户主动执行的业务请求调用 `access_token(active=True)`，状态查询调用 `access_token()`。凭证只用于模块内 HOST 和 PORT 指定的 HTTPS 服务，不跟随重定向，不通过命令行或标准输出传递。
