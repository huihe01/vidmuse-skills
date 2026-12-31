# VidMuse 服务调用

脚本路径见 SKILL.md。以下示例假设已设置 FX，P 是项目 ID，T 是任务 ID。每次执行都显式指定项目，避免串用其他项目。

## 连接

- 固定访问 `https://vidmuse-api-stg.huiheoa.com:9100/api/v1/effects/`。移除旧版 VIDMUSE_EFFECTS_URL 和 VIDMUSE_EFFECTS_TOKEN 配置后使用。禁止将共享凭证转发到其他地址。
- 主动提交使用同级 vidmuse-auth 续期。查询和下载不延长空闲时间，同一命令内复用访问令牌。禁止定时保活、记录令牌或在命令行传递凭据。
- 业务接口返回 401 时运行同级认证技能的 `python3 scripts/auth.py ensure` 核对会话，403 核对企业和工作台权限。health 返回 404 时先检查网关路由，503 请稍后查询。勿自动重发写请求或回退到本地 CLI。

## 查询和编辑

```bash
python3 "$FX" projects
python3 "$FX" info "$P"
python3 "$FX" catalog "zoom" --type block
python3 "$FX" catalog --tag caption-style
python3 "$FX" detail aurora
python3 "$FX" install "$P" aurora
python3 "$FX" get "$P" compositions/aurora.html work/aurora.html
python3 "$FX" put "$P" work/aurora.html compositions/aurora.html
```

查找不命中时换用更短的英文词或标签。项目写入会覆盖同名服务端文件，先读取现有版本。下载默认保护已有本地文件。明确要替换时用 `--force`。路径限 index.html、TEMPLATE.md 和 assets/、compositions/、lib/、models/ 下的相对路径。单文件上限 64 MiB。不要上传隐藏文件、配置凭据或整个仓库。

## 审查、预览和导出

```bash
python3 "$FX" lint "$P"
python3 "$FX" check "$P"
python3 "$FX" snapshot "$P" --review --out review/full
python3 "$FX" snapshot "$P" --at 0,0.25,0.5,0.75 --out review/motion
python3 "$FX" render "$P" --composition compositions/aurora.html --fps 24 --quality draft --out exports/aurora
python3 "$FX" render "$P" --format webm --variables vars.json --quality high --out exports/overlay
```

STG 使用截图预览，不开放 Studio。截图最多 32 个时间点，review 和 at 互斥。vars.json 仅填写模板已声明的变量，例 `{"headline":"新品发布"}`。模板未声明变量时省略该参数。

格式为 mp4、webm、mov、gif。质量为 draft、standard、high。帧率为 1 到 60 的整数。分辨率和时长由 HTML 声明。任务入队时会固定可见文件副本，服务端隐藏编辑记录不一定随副本传递。把最终修改写入可见源码并检查。

## 长任务

```bash
python3 "$FX" render "$P" --format mp4 --fps 30 --async
python3 "$FX" status "$T"
python3 "$FX" wait "$T" --timeout 960 --out exports/final
python3 "$FX" cancel "$T"
```

默认轮询至完成，进度写入标准错误，结果是标准输出 JSON。只有指定 --out 才下载。--async 先返回任务 ID，之后用 wait 下载。status 只查询一次。异步检查也要核对 result.ok。只有用户明确要中止或确有必要时才取消任务，之后确认 cancelled。

HTTP 409 表示已有会话或组件冲突，先查询项目。429 表示队列或预览已满，稍后再试。超时不会自动取消服务端任务。失败时用任务 ID 查询错误，避免重复创建或重复提交。下载目录不要复用，除非确定要覆盖。

## 临时项目清理

STG 项目在容器重建时丢失，闲置一小时后自动清理。保留本地源文件，项目丢失时重新创建并上传。排队、执行和下载期间不清理。

一次性任务在最后一次 render、snapshot 或 wait 时使用 `--out 目录 --cleanup`。全部文件下载成功后会删除该项目及全部任务，后续不能再凭 ID 取回。多版本导出只在最后一次添加该选项。也可在确认所有文件已保存后执行 `python3 "$FX" cleanup "$P"`。
