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

需要 Node.js 和 npx。已克隆仓库时，在仓库根目录运行以下命令。仅为 Codex 安装时可追加 `-a codex`。

```sh
./install-editor.sh
```

无需克隆仓库，也可以直接从 GitHub 安装。

```sh
npx --yes skills add huihe01/vidmuse-skills --skill vidmuse-editor vidmuse-auth vidmuse-asr vidmuse-generate-audio vidmuse-video-effects -g -y
```

两种方式均全局安装主入口和四个配套技能，排除商品空镜复刻。单独指定 `--skill vidmuse-editor` 不会自动安装依赖。命令会跳过确认并可能覆盖同名安装，已有开发软链接时请沿用下方链接方式。

安装后可直接说「用 vidmuse-editor 把这段视频换成女声配音，加上同步的动态字幕」。在线功能需 macOS、Python 3.9+ 和 STG 工作台权限。本地剪切、拼接与检查需要 FFmpeg 和 ffprobe。使用 Codex 默认全局目录时，在本机终端登录。

```sh
python3 "$HOME/.agents/skills/vidmuse-auth/scripts/auth.py" login
```

## 开发与独立使用

支持 Agent Skills 的工具可按各自的安装方式加载 `skills/` 下的单个技能目录。商品空镜换品复刻也可在仓库根目录运行离线自测，需 Python 3.9+、FFmpeg 和 ffprobe。

```sh
python3 -I skills/vidmuse-broll-swap-product/scripts/selftest.py
```

### 链接到用户技能目录

在仓库根目录运行以下命令，将各个 Skill 链接到当前用户的技能目录。已有的同名目录或链接会跳过，请检查提示，避免继续使用旧副本。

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

商品空镜换品复刻使用独立的[模型配置](skills/vidmuse-broll-swap-product/references/视频模型配置.md)，离线自测无需登录。

转写、配音和视频特效从同级的 `vidmuse-auth` 读取登录状态。首次使用前，在本机终端登录。

```sh
python3 skills/vidmuse-auth/scripts/auth.py login
```

## 更新与维护

- 在仓库根目录运行 `git pull --ff-only` 更新已链接的 Skill。仓库新增 Skill 后，重新运行上面的链接命令。
- 每个 Skill 使用独立的 `skills/<name>/` 目录，入口为 `SKILL.md`。脚本、参考文档和内置素材分别放入 `scripts/`、`references/` 和 `assets/`。
- 本地生成文件请放在仓库根目录的 `outputs/` 下。请勿提交登录凭证或私人素材。
