# 我的 Skill 仓库

这里存放我自己做的 AI Skill，一个 skill 一个文件夹。

## 目录

| Skill | 一句话说明 |
|---|---|
| [image-to-editable-ppt](image-to-editable-ppt/SKILL.md) | 把任意图片（PPT 截图、海报、信息图、屏幕照片）还原成一份尽量一模一样的可编辑 PPTX：文字是真文本框，色块/多边形是原生形状，只有照片和插画保留为图片 |

## 目录约定

每个 skill 一个文件夹：

```
<skill-name>/
  SKILL.md              # 触发条件 + 流程 + 硬规矩（frontmatter: name / description）
  references/           # 格式说明等参考资料（可选）
  scripts/              # 可直接运行的 Python 脚本（可选）
```

## 运行环境

- Python 3.10+
- `pillow`、`python-pptx`、`lxml`
- 渲染比对：有 LibreOffice 用 LibreOffice；Windows 没装 LibreOffice 时自动用本机 PowerPoint 导出

## 新增一个 skill

1. 新建 `<skill-name>/SKILL.md`，frontmatter 写 `name` 和 `description`（description 写清“什么时候该用”）。
2. 需要脚本就放 `scripts/`，参考资料放 `references/`。
3. 在本文件的目录表里加一行。
