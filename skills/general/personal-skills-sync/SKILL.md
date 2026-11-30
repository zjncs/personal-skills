---
name: personal-skills-sync
description: 创建或修改用户自有的 Codex skill 后，将本次完成的技能同步到 zjncs/personal-skills。也用于用户点名补同步某个自有技能。Use after authoring or updating a personal Codex skill, or when asked to sync a specific skill to the hub.
---

# 同步个人技能

1. 收尾时确认本次创建或更新的技能目录。完成技能本身的验证。用户指定仅本地使用时跳过同步。
2. 这是公开 GitHub 仓库。检查本次技能目录中的交付文件，确认适合公开。若包含凭据、私人资料或项目专用保密内容，保留本地并说明原因。只处理当前任务交付的技能或用户点名的技能。
3. 用与本文件同目录的 `scripts/sync_skill.py` 预览。用户指定分类时传 `--category <分类>`，否则沿用仓库中该技能的分类，新技能默认使用 `general`。
4. 确认预览的文件范围后，以相同参数加 `--publish` 提交并推送。只有本次任务确实是在更新同一个已归档技能时才加 `--replace`。新建技能遇到同名冲突时保留两个版本并报告冲突。
5. 报告 GitHub 路径及结果。若同步失败，保留本地技能并说明失败原因。

```sh
python3 <本技能目录>/scripts/sync_skill.py <待同步技能目录> [--category <分类>]
python3 <本技能目录>/scripts/sync_skill.py <待同步技能目录> [--category <分类>] --publish
```
