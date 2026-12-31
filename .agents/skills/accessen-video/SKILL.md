---
name: accessen-video
description: 本地视频制作和审核。用于获准原片的审片、选段、镜头表、字幕、样片、初剪、隐私复核及交付。
---

按仓库根目录的 AGENTS.md 和 README.md 执行。先定位项目编号，确认任务停在哪一阶段。缺少画面依据时标明待核验。

1. 实拍读 workflows/live-action.md。批量审片、人工选段、字幕对齐读 workflows/local-video.md。先给出带时间码的镜头表，列出缺镜和不可用素材。
2. 动效或概念分别读 workflows/motion.md 和 workflows/concept.md。标明示意范围，单独确认资源与服务。
3. 用 scripts/studio.py 维护阶段，按真实确认记录批准。只在用户允许时调用其他角色，保证单一写入者。
4. 需要模糊、文字样式、配乐或便携版时读 workflows/finishing.md。保留母版和已确认文案，说明哪些需要另行授权或人工复核。
5. 回报文件位置、版本、检测证据、待确认事项和未覆盖范围。只在获准时外发。
