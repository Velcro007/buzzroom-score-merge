# Score Merge · 多人评分合并

把多份评审表按编号合并，核算每一项的得分，保留评语来源，标出漏评和冲突。适用于课程作业、项目答辩和比赛评审。

这个仓库提供两种用法。Codex 技能负责读表、核算、整理反馈和按要求写回。独立 Python 脚本提供离线核算，使用标准库即可运行。

## 试跑匿名样例

```sh
git clone https://github.com/Velcro007/buzzroom-score-merge.git
cd buzzroom-score-merge
python3 scripts/merge.py < examples/reviews.json
```

两张表的列名和人员顺序都不同。报告占 70 分，答辩占 30 分，附加题最多加 5 分。

| 编号 | 报告贡献 | 答辩贡献 | 加分 | 总分 |
| --- | ---: | ---: | ---: | ---: |
| 001 | 59.5 | 27 | 3.5 | **90** |
| 002 | 59.5 | 21 | 未交 | **80.5** |

002 的答辩只有一份有效评分。将 [样例](examples/reviews.json) 顶层的 `min_reviews` 设为 2 后，这一项会出现在 `pending` 中，总分暂时留空。更多设置见 [评分项、权重与缺评规则](references/rubric.md)。

## 在 Codex 里用

把仓库目录放到个人技能目录 `~/.agents/skills/buzzroom-score-merge`，或在该位置创建指向本地仓库的符号链接。已有同名技能时请先核对安装位置。打开新会话，附上有权访问的评分表和汇总表，再给出任务。

> 用 $buzzroom-score-merge 合并三位评委的表。方案占 60 分，展示占 40 分，每项至少收到两份评分。先列出总分和待核对名单。

> 评委补了几条意见。按编号更新受影响的行，用“我们”的口吻给每组写三点反馈，保留原评语。

项目名沿用了最初的 Buzzroom 模板。通用模式支持自定义评委人数、表头、评分项目、满分、评委权重、选做加分与择优计分。原有用户仍可使用 [Buzzroom 预设](references/buzzroom.md) 和 [原二维数组格式](references/sheets.md)。

## 验证

```sh
python3 -B -m unittest discover -s tests
```

脚本从标准输入接收 JSON，将结果输出到标准输出。真实名单、评语和成绩请在仓库外处理。
