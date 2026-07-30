# 🧠 Claude Memory Vault · Claude Code + Codex 持久记忆

> [English](README.md) ｜ 中文

每次会话结束后,后台用一个便宜的小模型(Haiku)把这次对话**提炼**并**分流归档**到一个结构化记忆库——
让你的 AI 助手不再"失忆":记得你的项目、你的决策、你的习惯。

> 零额外成本 · 用 Haiku · 后台非阻塞不打断你 · 一行命令关停

![架构图](assets/architecture.png)

<p align="center"><a href="assets/architecture.svg">查看可编辑 SVG 源图</a></p>

---

## 痛点

每开一个新的 Claude Code 对话,它就把之前聊的全忘了——项目背景、做过的决策、踩过的坑、你的工作习惯,
全部归零,每次都得重新交代一遍。

## 思路

Claude Code **本来就**把每次会话存成完整的 `jsonl` 转录。这是一条免费、完整的原料流。
我们不用额外采集,只需要**提炼**它:

1. **捕获** 是白嫖的——Claude Code 已经在写转录。
2. **SessionEnd 钩子** 触发一个便宜的无头模型(Haiku)来提炼这次会话。
3. **三个角色**(档案员 / 蒸馏师 / 观察员)把它变成结构化 JSON。
4. 结果**分流**进多维记忆库,极少数耐久事实被**提升**到常驻记忆(每次会话开场自动加载)。
5. 之后你用 `/recall` 技能随时**召回**,或直接靠常驻事实被记得。

---

## 五层架构

```
① 捕获   Claude Code 自动把每次会话写成 *.jsonl(消息/时间戳/工作目录/分支)
② 触发   settings.json 钩子 → distill.sh;MEMSYS_RUNNING 防递归;nohup 后台非阻塞
③ 提炼   distill.py 解析 jsonl → 去噪 → 投喂 Haiku
         档案员(做了什么) / 蒸馏师(可复用知识) / 观察员(习惯与耐久事实) → 结构化 JSON
         幂等:session_id + 指纹去重;异常全吞;退出码恒 0
④ 沉淀   ~/.claude/memory-vault/  →  日志 / 项目 / 知识 / 偏好 / 简历 / 周报 + 总索引
         极少数耐久事实 → 提升到常驻记忆(每次会话自动加载)
⑤ 召回   常驻通道:开场自动加载,无需调用  ｜  检索通道:/recall 先读索引再 grep
```

一句话:**会话 → 免费 jsonl → SessionEnd 钩子 → Haiku 三角色提炼 → 分流进六维 + 顶尖事实常驻 → 随时召回。**

---

## 快速开始

**前置**:[Claude Code](https://claude.com/claude-code)、Python 3、可用的 `claude` 命令行。

```bash
git clone https://github.com/Mindse-Tt/claude-memory-vault.git
cd claude-memory-vault
bash install.sh
```

### Codex 安装

Codex 适配器不是把 Claude 钩子原样复制过去。它会读取 Codex 自己的
`~/.codex/sessions/**/*.jsonl`，通过临时的 `codex exec --ephemeral`
进行提炼，再写入独立的 `~/.codex/memory-vault`。适配器会：

- 开启 Codex 原生 Memories，用于自动跨对话提取和注入记忆；
- 安装 `memory-vault-recall` skill；
- 让 Codex 按需检索 Codex Vault、Claude Memory Vault、旧中文记忆库；
- 修改前备份 `~/.codex/config.toml`，不覆盖无关配置。
- 每天 02:10 定量整理最多 8 个已闲置 60 分钟的会话；
- 在 Codex `SessionStart` 时补扫最多 2 个漏掉的会话；
- 禁用提炼子进程的 hooks 且不保存提炼会话，避免递归污染。

```bash
git clone https://github.com/Mindse-Tt/claude-memory-vault.git
cd claude-memory-vault
bash install-codex.sh
```

安装后重启 Codex。之后可以直接问：

```text
你还记得我的小红书项目吗？
继续我们上次讨论的设计规范。
我之前对文案语气提过什么要求？
```

Codex 原生 Memories 负责自动召回；Markdown Vault 负责可读、可搜索和跨工具迁移。
当前明确指令永远高于历史记忆。不同 Codex 版本可能仍将 Memories 标为实验功能，
因此 Markdown Vault 会继续作为稳定的可检查后备通道。

![Codex 每日定量记忆提炼流程](assets/codex-daily-pipeline.png)

<p align="center"><a href="assets/codex-daily-pipeline.svg">查看可编辑 SVG 源图</a></p>

Codex 安装脚本会:
- 在 `~/.codex/memory-vault/` 建好记忆库
- 安装 `memory-vault-recall` 技能
- 把引擎安装到 `~/.codex/memory-system/`
- 写入 `~/.codex/hooks.json` 的 `SessionStart` 补扫钩子
- 安装 `~/Library/LaunchAgents/com.mindset.codex-memory-vault.plist`
- 修改前备份 Codex 配置、钩子、指令和定时任务

不用等会话结束,立刻试:

```bash
MEMSYS_PROVIDER=codex CODEX_MEMSYS_VAULT="$HOME/.codex/memory-vault" \
  python3 distill.py --sweep --limit 8 --since-days 30 --min-idle-minutes 60
```

---

## 为什么是两条召回通道

| 通道 | 在哪 | 何时触发 | 成本 |
|---|---|---|---|
| **常驻** | 项目记忆 `auto-*.md` | 每次会话开场加载 | 免费(已在上下文) |
| **检索** | `/recall` 扫记忆库 | 你问的时候 | 几次 grep |

常驻通道只放**极少数**耐久事实(提升刻意吝啬——宁缺勿滥)。其余全量归档、可检索。
于是你既得到"Claude 天然记得重要的事",又得到"什么都不会丢"。

---

## 关键设计保障

| 保障 | 怎么实现 |
|---|---|
| 不打断你 | 后台 `nohup`,异常全吞,退出码恒 0 |
| 不递归爆炸 | `MEMSYS_RUNNING` 守卫——提炼用的无头会话不会再触发钩子 |
| 不重复写 | `session_id` + 内容指纹幂等去重 |
| 省钱 | 用 Haiku,单次提炼成本极低 |
| SessionEnd 不可靠也稳 | `SessionStart --sweep` 补扫漏掉的会话(幂等不会重复) |
| 可逆 | 从 `settings.json` 删掉两个钩子即可(安装时已备份) |

---

## 配置(全部可选,环境变量)

| 变量 | 默认 | 含义 |
|---|---|---|
| `MEMSYS_VAULT` | `~/.claude/memory-vault` | 记忆库位置 |
| `MEMSYS_AUTOMEM` | 自动探测 | 常驻项目记忆目录 |
| `MEMSYS_PROJECTS` | `~/.claude/projects` | Claude Code 转录存放处 |
| `MEMSYS_MODEL` | `haiku` | 提炼用的模型 |
| `MEMSYS_PROVIDER` | `auto` | 使用 `claude` 或 `codex` 适配器 |
| `CODEX_MEMSYS_VAULT` | `~/.codex/memory-vault` | Codex 记忆库 |
| `CODEX_MEMSYS_SESSIONS` | `~/.codex/sessions` | Codex 会话目录 |
| `MEMSYS_DAILY_LIMIT` | `8` | 每次定时任务最多处理的会话数 |
| `MEMSYS_SINCE_DAYS` | `30` | 默认回看天数 |
| `MEMSYS_MIN_IDLE_MINUTES` | `60` | 跳过仍在活跃的会话 |

---

## 维护

```bash
python3 distill.py /path/to/transcript.jsonl   # 手动提炼某次会话
tail -f ~/.claude/memory-vault/.state/distill.log   # 看运行日志
# 关停:从 ~/.claude/settings.json 删掉两个 distill.sh 钩子
```

Codex:

```bash
launchctl print "gui/$(id -u)/com.mindset.codex-memory-vault"
tail -f ~/.codex/memory-vault/.state/distill.log
```

## License

MIT © 2026. Built with Claude Code.

如果它帮你省下了第 100 次重新交代项目背景的功夫,给个 ⭐ 呗。
