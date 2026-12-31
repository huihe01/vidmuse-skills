# VidMuse Skills

让 AI Agent 使用 VidMuse 完成语音转写、配音和视频特效制作，也支持通过外部模型复刻商品空镜。当前版本使用 VidMuse STG 测试环境，登录需要 macOS。

| Skill | 用途 |
| --- | --- |
| [vidmuse-auth](skills/vidmuse-auth/SKILL.md) | 登录、选择企业、切换账号和退出 |
| [vidmuse-asr](skills/vidmuse-asr/SKILL.md) | 转写音视频、校对文本、导出 SRT 或 VTT 字幕 |
| [vidmuse-generate-audio](skills/vidmuse-generate-audio/SKILL.md) | 生成单人或多人配音、调整语速和节奏 |
| [vidmuse-video-effects](skills/vidmuse-video-effects/SKILL.md) | 制作、预览和渲染 HTML 视频特效 |
| [vidmuse-broll-swap-product](skills/vidmuse-broll-swap-product/SKILL.md) | 根据参考视频和新品图逐镜复刻商品空镜 |

## 使用方式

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
