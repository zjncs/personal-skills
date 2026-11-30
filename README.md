# Personal Skills Hub

用于集中管理自己编写的 Codex skills。

```text
skills/
└── general/
    └── personal-skills-sync/
        ├── SKILL.md
        └── scripts/
            └── sync_skill.py
```

每个技能的完整目录放在 `skills/<分类>/<技能名>/`。新技能默认归到 `general`，首次同步时可指定其他分类。同名技能沿用已归档的分类。

## 在 Codex 中启用

1. 安装 Python 3、Git 和 GitHub CLI。用 `gh auth login` 登录有仓库写权限的账号。
2. 首次安装时，从本仓库根目录运行以下命令。若目标已存在，先比较版本和本地改动。

   ```sh
   codex_dir="${CODEX_HOME:-$HOME/.codex}"
   mkdir -p "$codex_dir/skills"
   cp -Rn skills/general/personal-skills-sync "$codex_dir/skills/"
   ```
3. 将下面这段加入 `${CODEX_HOME:-$HOME/.codex}/AGENTS.md`，然后开启新的 Codex 会话。

   > 创建或更新我的自有 Codex skill 时，在验证该技能后、交付前调用 `$personal-skills-sync`。若技能列表尚未显示它，从 `${CODEX_HOME:-$HOME/.codex}/skills/personal-skills-sync/SKILL.md` 读取流程并执行。只处理这次交付的自有技能。用户指定仅本地使用时跳过同步。

## 手动同步

```sh
python3 skills/general/personal-skills-sync/scripts/sync_skill.py /path/to/my-skill --category research
python3 skills/general/personal-skills-sync/scripts/sync_skill.py /path/to/my-skill --category research --publish
```

第一条预览 Git 变更，第二条向默认分支提交并推送。更新已归档的同名技能时可加 `--replace`。这是公开仓库，发布前请审阅技能及其附带文件。
