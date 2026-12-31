# Accessen Video Studio

一套以镜头表为核心的本地视频制作工作流。用 Python 和 FFmpeg 从实拍素材制作样片、初剪、独立字幕、封面和交接包。每次渲染保留版本，方案、样片、定稿三次确认贯穿流程。

**素材审片 → 选段与镜头表 → 方案确认 → 6 秒内样片 → 样片确认 → 初剪 → 质检与人审 → 定稿确认 → 本地打包**

| 想做什么 | 从这里开始 |
| --- | --- |
| 不用真实素材先跑一遍 | [10 秒合成演示](#快速体验) |
| 剪一条 90 秒工程宣传片 | [16 镜参考结构](workflows/live-action.md) |
| 本地看缩略图、分镜、选段和校订对白 | [审片与转写](workflows/local-video.md) · [Mac 图文操作页](workflows/本地视频工作流.html) |
| 处理标识、文字、音乐授权和 720p 预览 | [精修与交付](workflows/finishing.md) |
| 准备图形或概念片 | [10 秒动效模板](workflows/motion.md) · [概念片策划](workflows/concept.md) |

核心命令无需 API Key 和额外的 Python 包。项目默认写入 `projects/<编号>/`，也可用环境变量 `STUDIO_PROJECTS` 指定本机独立项目根目录。原片保留在原位置。脚本不自动上传或发布。

## 快速体验

准备 Python 3.9+、带有 libx264 和 AAC 编码器的 FFmpeg 及 ffprobe，确保能在终端使用。推荐 macOS 与 Python 3.12。下载 ZIP 后解压并进入仓库目录，或使用 Git 获取。

```sh
git clone https://github.com/jin03133/accessen-video-studio.git
cd accessen-video-studio
```

```sh
python3 scripts/local_video.py doctor
python3 scripts/demo.py
```

演示在 `projects/DEMO-001/` 本地生成三段测试画面、素材索引和一张 10 秒横屏镜头表。默认静音，停在方案确认前。重复体验可用 `python3 scripts/demo.py DEMO-002`。已有编号不会被覆盖。

### 第一次确认 · 镜头表

查看项目内的 `brief.md` 与 `shotlist.csv`。确认内容后，在同一终端中将批准人变量填为实际确认人。真实项目必须逐次获得当前版本批准，命令只记录批准人和版本指纹，无法验证身份。

```sh
REVIEWER="实际确认人"
python3 scripts/studio.py approve DEMO-001 plan --confirmed-by "$REVIEWER"
python3 scripts/studio.py render DEMO-001 preview
```

打开命令返回的 `02_分镜与样片/preview_v01.mp4`。样片取镜头表前三行，每行最多两秒。

### 第二次确认 · 样片

看片确认后执行。完成后查看 `03_初剪/` 下的 MP4 与同名 SRT。字幕独立保存，母版不烧字。

```sh
python3 scripts/studio.py approve DEMO-001 preview --confirmed-by "$REVIEWER"
python3 scripts/studio.py render DEMO-001 cut
python3 scripts/studio.py qc DEMO-001
python3 scripts/mobile_preview.py projects/DEMO-001/03_初剪/cut_v01.mp4 projects/DEMO-001/phone_v01.mp4
```

技术质检检查画幅、时长、帧率、编码、音轨和视频解码。对照 [人工审片表](templates/review.md) 实看成片，检查声音、文字和授权。将实际审核结果写入 `projects/DEMO-001/审核记录.md`。精修衍生文件的复核与交付方式见 [精修指南](workflows/finishing.md)。

### 第三次确认 · 定稿

仅在确认当前初剪可交接后执行。封面截取时间以秒为单位。

```sh
python3 scripts/studio.py approve DEMO-001 final --confirmed-by "$REVIEWER"
python3 scripts/studio.py package DEMO-001 --cover-second 1
```

在 `04_发布版/release_v01/` 查看清洁母版、SRT、横竖封面、简报、镜头表、平台文案草稿、质检及审核记录。**这是内部交接包，可能包含敏感画面和内部记录。** 人工模糊、调色、加字、混音后的文件独立管理，不会自动放入此包。

## 使用自己的原片

只指定已获准的项目子目录。以下示例为 90 秒横屏，替换路径和项目编号后使用。

```sh
python3 scripts/studio.py init FILM-001 --title "现场记录" --seconds 90 --profile landscape --source-dir "/path/to/approved-footage"
python3 scripts/studio.py scan FILM-001
python3 scripts/studio.py status FILM-001
```

- 画幅支持 `landscape`、`portrait`、`square`。时长 1–600 秒，恒定 30 fps。缩放到目标画幅并补边。需要保留现场声时，初始化加 `--audio source`，每个选用片段都要有音轨。
- 省略 `--source-dir` 时使用项目内的 `01_原片/`。仅授权个别文件时不要整目录 scan，改用审片扩展的 `prepare --source`。
- 编辑项目简报和镜头表。每行依次为素材相对路径、入点秒、出点秒、字幕、镜头说明。示例如下，两行只示范格式，正式表需凑足目标时长。

```csv
source,start_s,end_s,caption,description
wide.mp4,2,8,现场记录,全景交代主体
detail.mov,1.5,5.5,,细节动作
```

执行 `python3 scripts/studio.py validate FILM-001`。通过后沿用上述三次确认流程，替换项目编号。简报、镜头表、原片或渲染参数变化时重新确认方案。中途恢复用 `status`，保留 `state.json` 的原始记录。

## 可选审片扩展

以下命令在项目内新建虚拟环境并安装分镜依赖。推荐 Python 3.12。macOS 双击 `启动视频工作流.command` 也可使用已配置的 `.venv`。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-review.txt
python scripts/local_video.py doctor
python scripts/video_menu.py
```

菜单支持按批次生成本地 HTML 审片页、导入选段 JSON 或 LosslessCut 秒制 CSV、生成字幕和镜头表草稿。菜单 7 仅在确认后填入初始空白表。审片和草稿不会代为批准。也可在不安装扩展的情况下手填镜头表。

本地语音转写另需自备 whisper.cpp 的 `whisper-cli` 和多语言 `ggml-small.bin`。放到仓库内的 `.studio-tools/` 或将 `STUDIO_TOOLS` 指向两者的目录。模型 SHA-256 应为 `1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b`。不需要转写时省略 `--transcribe`。脚本不会自动下载模型。

## 可选 Codex 协作

仓库提供 [项目规则](AGENTS.md)、[工作流技能](.agents/skills/accessen-video/SKILL.md) 和 [四个角色](.codex/agents/)。编导、素材管理员、剪辑师与独立审片人可分工，也可由一个人按顺序执行。确认环境支持相应配置后，可从下面的请求开始。

> 使用 $accessen-video 处理我指定的项目目录。目标是 90 秒横屏实拍片，受众为客户与合作伙伴。先核实素材范围，整理画面证据和镜头表，列出需要确认的内容。停在方案审核阶段。

## 验证

核心测试在临时目录生成合成素材，覆盖审批失效、路径及时间越界、样片、初剪、字幕、质检、交付、移动模糊和手机预览。

```sh
python3 -B -m unittest discover -s tests -v
```

完整审片集成测试另需 macOS 的 `say` 和 Tingting 语音、审片依赖、本地转写工具与模型。运行 `python -B tests/run_review.py` 验证中文转写、审片页生成、菜单和字幕对齐。

## 公开包范围

仓库仅包含通用代码、说明、空白表格和本地合成演示脚本。实际客户工程、素材、成片、品牌资料、字体、音乐、凭证、第三方程序和模型均不随包提供。各项目请单独核对 [权利记录](templates/rights.csv)。此仓库暂未指定代码许可证。
