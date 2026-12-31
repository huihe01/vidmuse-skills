# VidMuse Skills

让 AI Agent 使用 VidMuse 完成语音转写、配音和视频特效制作，也支持通过外部模型复刻商品空镜。当前版本使用 VidMuse STG 测试环境，登录需要 macOS。

| Skill | 用途 |
| --- | --- |
| [vidmuse-editor](skills/vidmuse-editor/SKILL.md) | 剪辑主入口，按需组合转写、剪切、配音、字幕和特效 |
| [vidmuse-auth](skills/vidmuse-auth/SKILL.md) | 登录、选择企业、切换账号和退出 |
| [vidmuse-asr](skills/vidmuse-asr/SKILL.md) | 转写音视频、校对文本、导出 SRT 或 VTT 字幕 |
| [vidmuse-generate-audio](skills/vidmuse-generate-audio/SKILL.md) | 生成单人或多人配音、调整语速和节奏 |
| [vidmuse-video-effects](skills/vidmuse-video-effects/SKILL.md) | 制作、预览和渲染 HTML 视频特效 |
| [vidmuse-broll-swap-product](skills/vidmuse-broll-swap-product/SKILL.md) | 根据参考视频和新品图逐镜复刻商品空镜 |

## 安装 VidMuse 剪辑套件

剪辑套件包含 `vidmuse-editor`、认证、转写、配音和视频特效。商品空镜复刻可独立使用。单独安装 `vidmuse-editor` 不会自动补齐其他技能。

### 方式一：交给 AI Agent 安装（推荐）

将下面这句话复制给支持 Agent Skills、能读网页和执行终端命令的 Agent。

```text
请按照 https://raw.githubusercontent.com/huihe01/vidmuse-skills/main/INSTALL.md 为当前 Agent 全局安装 VidMuse 剪辑套件，验证 5 个技能并告诉我如何开始使用。
```

如果 Agent 无法读取链接，可以把 [INSTALL.md](INSTALL.md) 的内容发给它。

### 方式二：在终端手动安装

先准备 Node.js、npx 和 Git。以下命令会跳过确认并全局安装，可能覆盖同名目录或链接。已有开发软链接时请使用方式三。

```sh
npx --yes skills add huihe01/vidmuse-skills --skill vidmuse-editor vidmuse-auth vidmuse-asr vidmuse-generate-audio vidmuse-video-effects -g -y
```

仅为 Codex 安装时在末尾追加 `-a codex`。已克隆仓库时也可以在仓库根目录运行 `./install-editor.sh -a codex`。验证和故障排查见 [安装指南](INSTALL.md)。

### 方式三：开发者软链接安装

在 macOS 或 Linux 上克隆仓库，进入仓库根目录。以下命令将仓库中所有技能（含商品空镜复刻）链接到用户目录，修改源码后无需重新复制。已有的同名目录或链接会跳过，请核对其来源。

```sh
mkdir -p "$HOME/.agents/skills"
for src in "$PWD"/skills/*; do
  [ -f "$src/SKILL.md" ] || continue
  dest="$HOME/.agents/skills/${src##*/}"
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    echo "已跳过 $dest"
    continue
  fi
  ln -s "$src" "$dest"
done
```

## 首次使用

重新打开 Agent 会话，试着说「使用 vidmuse-editor 介绍你的剪辑能力，暂时不要提交任务」。

在线功能需要 macOS、Python 3.9+ 和 STG 工作台权限。本地剪切、拼接与检查需要 FFmpeg 和 ffprobe。Agent 按安装指南操作时会检查登录。手动安装后首次执行在线任务时，缺少有效会话会自动打开 macOS 终端。请在终端输入邮箱、密码并选择企业，登录成功后原任务自动继续。使用 Codex 默认全局目录时也可以提前检查并登录。

```sh
python3 "$HOME/.agents/skills/vidmuse-auth/scripts/auth.py" ensure
```

登录后可以说「用 vidmuse-editor 把这段视频换成女声配音，加上同步的动态字幕」。

## 独立使用商品空镜复刻

商品空镜换品复刻使用独立的[模型配置](skills/vidmuse-broll-swap-product/references/视频模型配置.md)。在仓库根目录运行离线自测需要 Python 3.9+、FFmpeg 和 ffprobe，无需登录。

```sh
python3 -I skills/vidmuse-broll-swap-product/scripts/selftest.py
```

## 更新与维护

- 在仓库根目录运行 `git pull --ff-only` 更新已链接的 Skill。仓库新增 Skill 后，重新运行上面的链接命令。
- 每个 Skill 使用独立的 `skills/<name>/` 目录，入口为 `SKILL.md`。脚本、参考文档和内置素材分别放入 `scripts/`、`references/` 和 `assets/`。
- 本地生成文件请放在仓库根目录的 `outputs/` 下。请勿提交登录凭证或私人素材。
