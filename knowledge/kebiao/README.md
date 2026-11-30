# 小学语文课标与教材知识库（1–6 年级）

**教什么、怎么教、怎么评，一条条对准原文。**

本目录为**知行课伴**小学语文备课与教学改进智能体的 RAG 知识库数据子集，参考并提取自开源项目 [`NBrangerF/kebiao`（kebiao 课标）](https://github.com/NBrangerF/kebiao)，**仅收录统编版小学一至六年级语文共 12 册教材的结构化数据**（含完整目录、内容节点、教材原话页码证据、课标要点对应及同步资源索引）。

---

## 数据概览

- **覆盖范围**：小学 1–6 年级语文（上、下册），共 **12 册**（全部为当前版本已核实）
- **结构统计**：共 **96 个单元**、**734 个课目**、**119 条已发布课标对应关系**
- **数据格式**：UTF-8 编码 JSON，存放于 `textbooks/` 目录，总索引位于 `index.json`

### 已收录册别清单

| 年级与册别 | 教材 ID | 版本状态 | 单元数 | 课目数 | 已发布课标对应 | 文件路径 |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 语文1年级上册 | `ed_6f5882dc3ce287c83613` | 当前版本已核实 | 9 | 58 | 1 | `textbooks/ed_6f5882dc3ce287c83613.json` |
| 语文1年级下册 | `ed_0a6e1c6b5a1b0a6964d7` | 当前版本已核实 | 8 | 50 | 8 | `textbooks/ed_0a6e1c6b5a1b0a6964d7.json` |
| 语文2年级上册 | `ed_b6fd1fcab83cfe42492b` | 当前版本已核实 | 8 | 51 | 8 | `textbooks/ed_b6fd1fcab83cfe42492b.json` |
| 语文2年级下册 | `ed_4a114a6b7c341f1d8ddf` | 当前版本已核实 | 8 | 54 | 7 | `textbooks/ed_4a114a6b7c341f1d8ddf.json` |
| 语文3年级上册 | `ed_d2ad540d24538183615d` | 当前版本已核实 | 8 | 62 | 9 | `textbooks/ed_d2ad540d24538183615d.json` |
| 语文3年级下册 | `ed_fd12a07ca60f79e50bb8` | 当前版本已核实 | 8 | 64 | 15 | `textbooks/ed_fd12a07ca60f79e50bb8.json` |
| 语文4年级上册 | `ed_61e94d087b64c600ad3f` | 当前版本已核实 | 8 | 68 | 12 | `textbooks/ed_61e94d087b64c600ad3f.json` |
| 语文4年级下册 | `ed_f224aa5dcbf9093eee05` | 当前版本已核实 | 8 | 71 | 10 | `textbooks/ed_f224aa5dcbf9093eee05.json` |
| 语文5年级上册 | `ed_9d4028e2ab482520d0aa` | 当前版本已核实 | 8 | 63 | 18 | `textbooks/ed_9d4028e2ab482520d0aa.json` |
| 语文5年级下册 | `ed_6c94586d24eda166162b` | 当前版本已核实 | 8 | 66 | 10 | `textbooks/ed_6c94586d24eda166162b.json` |
| 语文6年级上册 | `ed_a0ba1d8afed523f42f3f` | 当前版本已核实 | 8 | 65 | 13 | `textbooks/ed_a0ba1d8afed523f42f3f.json` |
| 语文6年级下册 | `ed_65220055b0e922eb6a1e` | 当前版本已核实 | 7 | 62 | 8 | `textbooks/ed_65220055b0e922eb6a1e.json` |

---

## 目录与字段说明

```text
knowledge/kebiao/
├── index.json                       # 12 册小学语文教材汇总索引
├── textbooks/
│   ├── ed_6f5882dc3ce287c83613.json # 语文1年级上册
│   ├── ...
│   └── ed_65220055b0e922eb6a1e.json # 语文6年级下册
└── README.md
```

每册 JSON 核心字段（适合直接解析并构建 RAG 检索分块）：
- `toc` / `content_nodes`：完整单元与课目层级结构及页码范围。
- `evidence_spans`：从教材中摘录的原话与页码出处，确保教学依据可追溯。
- `alignments` / `standard_scopes`：逐课与《义务教育语文课程标准》要点的对应关系。
- `related_resources`：关联的国家中小学智慧教育平台同步课等官方教学资源。

---

## 原文与整理分开原则

延续 `kebiao` 与本项目的核心设计原则：
1. **原文可追溯**：课标要点与教材摘录均保留出处与页码，避免无依据生成。
2. **整理标明是整理**：教材与课标的对应关系属于整理与推断层，使用前须由教师核对。
3. **教师保留最终判断**：本知识库仅作为“知行课伴”备课与教学改进的检索依据，最终教学方案须经教师审核后方可用于课堂。

---

## 数据来源与许可协议

- **上游项目**：[NBrangerF/kebiao](https://github.com/NBrangerF/kebiao)（姊妹教材 PDF 仓库：[NBrangerF/China-Textbook-New](https://github.com/NBrangerF/China-Textbook-New)）
- **许可协议**：遵循上游项目 **CC BY-NC 4.0** 协议（署名-非商业性使用），**严禁用于任何商业用途**；教材原文及课程标准版权归属原作者、人民教育出版社及教育部等相关机构。
