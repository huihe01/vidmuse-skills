# 为当前 Agent 安装 VidMuse 剪辑套件

本指南供收到安装请求的 Agent 使用。默认全局安装剪辑师、认证、转写、配音和视频特效。保留其他技能，不安装商品空镜复刻。仅在用户要求安装时执行，验证过程不上传素材、不发起生成任务。

## 1. 检查环境和已有安装

运行 `node --version`、`npx --version` 和 `git --version`。缺少工具时说明缺项和适合当前系统的安装方式。检查 `python3 --version`、`ffmpeg -version`、`ffprobe -version`，缺少运行依赖仍可安装技能，交付时说明影响。

确认当前 Agent 的 Skills CLI 标识和安装目录。Codex 全局目录通常是 `~/.agents/skills`。检查下方五个同名路径，包括失效的软链接。若已完整安装，直接验证。已有开发链接或来源不明的副本时，保留原文件，只安装缺失项。不要直接覆盖、删除或重建用户的链接。

## 2. 安装

以下命令适用于首次为 Codex 安装。其他 Agent 将 `codex` 替换为对应标识。标识不明确时，去掉 `-a codex` 和末尾的 `-y`，在交互界面选择目标 Agent。补装时将 `--skill` 后的列表缩减为缺失项。

```sh
npx --yes skills add huihe01/vidmuse-skills --skill vidmuse-editor vidmuse-auth vidmuse-asr vidmuse-generate-audio vidmuse-video-effects -a codex -g -y
```

如果用户只想在当前项目测试，进入目标项目，去掉 `-g`，检查项目内的技能目录。不要更改全局安装。

## 3. 验证安装

先运行 `npx --yes skills list -g -a codex`，按实际情况替换 Agent 标识和安装范围。再核对文件。下面以 Codex 全局安装和 POSIX shell 为例，其他环境按实际路径做等效检查。

```sh
(
  root="$HOME/.agents/skills"
  for skill in vidmuse-editor vidmuse-auth vidmuse-asr vidmuse-generate-audio vidmuse-video-effects; do
    file="$root/$skill/SKILL.md"
    grep -Fxq "name: $skill" "$file" || { echo "请检查 $file"; exit 1; }
  done
  for path in vidmuse-auth/scripts/auth.py vidmuse-asr/scripts/transcribe.py vidmuse-generate-audio/scripts/tts.py vidmuse-video-effects/scripts/effects.py; do
    test -r "$root/$path" || { echo "缺少 $path"; exit 1; }
  done
  echo "5 个技能入口和配套脚本检查通过"
)
```

若混用了软链接和复制安装，检查转写、配音、特效脚本解析软链接后的技能父目录下是否也有 `vidmuse-auth/scripts/vidmuse_auth.py`。找不到时告知用户路径冲突，建议按 README 统一使用开发软链接。

## 4. 告知结果和首次使用方式

报告安装范围、实际路径、已验证的技能和缺失依赖。提示用户新建会话，发送「使用 vidmuse-editor 介绍你的剪辑能力，暂时不要提交任务」。区分文件验证和在线服务验证。

在线功能需要 macOS、Python 3.9+ 和 VidMuse STG 工作台权限。需要登录时，让用户在自己的终端运行以下命令并选择企业，按实际安装位置调整路径。不要向用户索取密码或令牌。本地剪切、拼接与检查需 FFmpeg 和 ffprobe。

```sh
python3 "$HOME/.agents/skills/vidmuse-auth/scripts/auth.py" login
```

## 常见问题

- GitHub 下载失败时，检查网络和仓库访问。已有可信的仓库副本时，可在仓库根目录将安装命令中的 `huihe01/vidmuse-skills` 换成 `.`，保留目标 Agent 和技能选择。
- 找不到技能时，运行 `npx --yes skills add huihe01/vidmuse-skills --list` 核对远端列表，再检查安装范围和当前会话是否已刷新。
- 登录失败时，检查 macOS 环境和企业工作台权限。安装完成不代表已登录。
