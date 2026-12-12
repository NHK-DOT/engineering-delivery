# Engineering Delivery · 六阶段工程交付

`$engineering-delivery` 是一个 Codex Skill，适合把一句功能需求推进到上线前验证。它会先和你确认验收标准，再实现功能、组织两名子 Agent 交叉评审、实测性能，并在隔离环境里演练回滚。

最终你会拿到代码、测试和一份交付结论，能看出哪些要求已经验证、哪些问题还会阻止发布。**启动流程不会自动授权推送代码、部署或回滚生产环境。**

## 安装

以下命令适用于已安装 Codex、Git 和 Python 3 的 Linux 环境，使用 Bash 执行。随附脚本只依赖 Python 标准库，无需单独配置 MCP 服务。

```bash
SKILLS_DIR="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$SKILLS_DIR"
git clone https://github.com/NHK-DOT/engineering-delivery.git "$SKILLS_DIR/engineering-delivery"
```

在**要开发的项目目录**中打开新的 Codex 会话，输入 `$engineering-delivery`。如果没有看到「六阶段工程交付」，重启 Codex，并检查安装目录下是否直接包含 [SKILL.md](SKILL.md)。如果已经用 Git 安装过，直接按下方的[更新步骤](#更新与自检)操作。

## 第一次使用

把下面的内容发给 Codex。以 `$` 开头的第一行是 Skill 名称，和需求一起发到对话框里，别在终端执行。

```text
$engineering-delivery
给当前项目增加 CSV 批量导入客户的功能。每个文件最多 10 万行，
重复导入同一文件不能产生重复客户。先和我确认验收标准，
再按六个阶段完成实现、双 Agent 评审、测试和本地回滚演练。
只使用合成数据，不连接生产环境。
```

确认目标后，Codex 会针对还没定下来的行为提问。例如，“第 60 行格式错误时，整批拒绝还是保留其他合法行？”如果你选择整批拒绝，验收测试就要同时检查错误行号和数据库中新增的客户数是否为零。

**只想先把需求问清楚**时，可以限定本次范围。

```text
$engineering-delivery
这次只做前两个阶段。帮我梳理 CSV 导入的验收标准和异常场景，
每轮最多问两个问题。整理好场景表就停下，不修改项目代码。
```

## 六个阶段

| 阶段 | 做什么 | 如何核对结果 |
| --- | --- | --- |
| 1. 需求对齐 | 确认目标、范围和明确不做的事 | 每项验收条件都有编号和成功示例 |
| 2. 边界采访 | 逐轮确定极值、重复操作和失败后的行为 | 场景表写明输入、可见结果和数据状态 |
| 3. 安全性与实现 | 主 Agent 实现功能，两名只读子 Agent 独立判断并回应对方意见 | 评审记录列出分歧、证据、处置和待决风险 |
| 4. 性能与资源 | 在相同负载下比较基线、候选版本和优化实验 | 核对输出、耗时、CPU 时间和峰值内存 |
| 5. 维护性与测试 | 检查接口、注释和自动化测试 | 验收编号对应到具体断言，列出失败或跳过项 |
| 6. 监控与回滚 | 验证观测信号，在隔离副本恢复稳定版本 | 交付监控入口、触发条件、恢复步骤和复验结果 |

双 Agent 评审需要当前环境支持并允许委派。若只能由主 Agent 从两个角度自查，交付记录会明确标注。你要求独立评审时，需要补齐评审或由你接受替代方案才能通过。内置资源测量脚本仅支持 Linux。

## 中断后继续

暂停时请 Codex 给出本次任务的 `stages.jsonl` 绝对路径。项目没有指定记录目录时，默认保存在 `${XDG_STATE_HOME:-$HOME/.local/state}/engineering-delivery/` 下，每次任务单独建目录。

回到同一项目，在新会话中把下面的路径替换为上次交接的实际路径。

```text
$engineering-delivery
继续 CSV 导入任务，阶段记录在 /实际路径/stages.jsonl。
先核对仓库、分支和当前改动，再从上次未完成的阶段继续。
```

如果需求有变，直接说明新的决定。比如把“整批拒绝”改为“保留合法行”，Codex 会重开受影响的阶段，保留旧记录并重新检查后续结论。

## 更新与自检

通过 Git 安装后，在终端运行以下命令可更新 Skill 并执行随附的回归测试。测试会使用临时目录和临时 Git 仓库。

```bash
SKILL_DIR="${CODEX_HOME:-$HOME/.codex}/skills/engineering-delivery"
git -C "$SKILL_DIR" pull --ff-only
python3 -B -m unittest discover -s "$SKILL_DIR/tests" -v
```

测试通过时，末尾会显示 `OK`。具体工作方式见[采访与交叉评审](references/review.md)和[阶段记录、资源实测与回滚演练](references/operations.md)。
