---
name: vidmuse-auth
description: 在 macOS 上登录 VidMuse STG、选择企业、核对当前账号和登录状态、切换账号或退出本机会话。供 vidmuse-asr 等同目录技能共享登录。仅用于 STG。
---

# VidMuse STG 登录

需要 macOS 和 Python 3.9 或更高版本，无需第三方包。固定访问 `https://vidmuse-api-stg.huiheoa.com:9100`。以下命令从本技能目录运行，其他目录请使用绝对路径。

## 首次登录或切换企业

请用户在自己的终端运行以下命令，输入邮箱和密码，多企业账号按编号选择。也可双击 [登录.command](登录.command)。不要在对话、文件、命令行参数或环境变量中收集密码和令牌。

```sh
python3 scripts/auth.py login
```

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
