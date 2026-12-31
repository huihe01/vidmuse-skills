---
name: vidmuse-video-effects
description: 使用 VidMuse 特效服务制作、修改、预览和渲染可编辑的 HTML 视频。适用于 VidMuse 视频特效、文字动效、花字字幕、转场、贴纸、透明叠加层、动态图表、产品演示，以及通过 vidmuse-effects-service 搜索组件、检查项目、截图、取回成片或取消任务。由当前 AI 编写 HTML、CSS 和 JavaScript，调用 VidMuse HTTP API 执行。用户指定本地 HyperFrames CLI 或只咨询方案时不自动提交任务。
---

# VidMuse 视频特效

默认用中文沟通。你负责设计画面、写源码、看截图并修正。服务负责组件安装、检查、预览、逐帧渲染与编码。用户只问能力或方案时直接回答。制作时通过 [effects.py](scripts/effects.py) 调用 VidMuse，不运行本地 HyperFrames、插件启动器或第三方上报命令。

## 开始前

- 从当前技能目录定位脚本。下文 `$FX` 是脚本绝对路径，`$P` 是 API 返回的项目 ID。常用安装路径为 `FX="$HOME/.agents/skills/vidmuse-video-effects/scripts/effects.py"`。工作文件放在用户项目目录，保留可编辑源码。
- 需要 macOS、Python 3.9+ 和同级 [vidmuse-auth](../vidmuse-auth/SKILL.md)，与 ASR 和音频生成共用 STG 登录。先执行 `python3 "$FX" health`。登录失效时请用户在本机终端执行 `python3 "$HOME/.agents/skills/vidmuse-auth/scripts/auth.py" login`，选择有工作台权限的企业。不要索取密码或令牌。
- 服务固定访问 STG 的 `https://vidmuse-api-stg.huiheoa.com:9100/api/v1/effects/`，无需启动本地服务。上传前确认用户授权将本次源码和素材发送至 STG。项目按企业和用户隔离。认证失败时停止，勿自动切换到本地或其他服务。详见 [调用说明](references/api.md)。
- 以用户指定的画幅、时长和节奏为准。已有素材优先沿用其参数。新建横屏默认 1920×1080、30 fps，竖屏默认 1080×1920。不要擅自添加配音、音乐或字幕。需要转写或口播时可按需配合同级 vidmuse-asr、vidmuse-generate-audio。
- 短特效直接制作。叙事长片先把镜头、文案、时长、素材和动效落点写入 SPEC.md。方向不明确时提供有实质差异的简短方案。用户已定方案或要求直接交付时继续执行。

## 从想法到成片

1. **选择起点。** 已有项目先执行 `info "$P"`，再用 `get` 拉取将要修改的文件，保留用户在 Studio 的改动。新做指定风格时，先用英文关键词查 `catalog` 和 `detail`。找到合适组件后按需修改。没有匹配项时自行实现。
2. **写可编辑源码。** 阅读 [动画与素材规范](references/authoring.md)。可从 [最小示例](assets/index.html) 起步，按需求改写内容、构图和节奏。新项目用 `create index.html` 获取 ID。对已有项目用 `put` 逐个同步变更，不重复创建。先传依赖，最后传首页。脚本不会自动上传整个目录。
3. **安装和挂载。** `install` 只把文件写入服务端。用 `info` 确认路径，再用 `get` 阅读组件代码。独立场景挂到首页，片段融入目标场景。单独渲染独立 HTML 时可用 `--composition`。检查和截图默认针对首页，确保审查对象和交付对象一致。
4. **检查并修正。** 首轮编写和结构调整后执行 `lint`。最后一次修改后执行 `check`。阅读具体文件、时间点、元素和修复提示。检查失败先修正并重新上传；跳过浏览器或没有有效样本时不能宣称已验证画面。
5. **看图。** 小修改截取前、中、后几个时刻。完整作品执行 `snapshot --review`，用图像工具打开本地图片，按 [审查清单](references/review.md) 修正。STG 不支持本机 Studio，交互编辑请提供源码。用户只要预览时在这里停下。
6. **渲染交付。** 用户要求成片、批准预览或要求直接完成时执行 `render`。读取返回的尺寸、帧数、时长和音轨，确认文件已下载。最后一次导出确认源码、素材和其他所需结果都已保存在本地后，使用 `--out 目录 --cleanup`，下载成功后删除整个远端项目。提供本地成片、可编辑源码和实际检查结果。遇到超时用已有 ID 继续查询，避免重复提交。

## 常用命令

下列每行按需单独执行。项目 ID 由创建请求返回，不要把示例占位符原样提交。

```bash
python3 "$FX" catalog "aurora"
python3 "$FX" create index.html
P="替换为返回的项目ID"
python3 "$FX" put "$P" logo.png assets/logo.png
python3 "$FX" put "$P" index.html index.html
python3 "$FX" check "$P"
python3 "$FX" snapshot "$P" --at 0.1,0.5,0.9 --out review/v1
python3 "$FX" render "$P" --format mp4 --quality high --fps 30 --out exports/v1 --cleanup
```

每次修改选用新的结果目录。不要把 API 提交成功、渲染完成和视觉验收混为一谈。
