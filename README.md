# Workplace Hub · 基础版 v1.0.0

面向工控项目的 Windows 本地工作台和 Codex Skill。用一个空白目录开始，管理项目、设备资料、版本和待归档文件。工作台通过本机回环地址打开，无需配置数据库服务。

## 快速开始

使用 Windows 10/11 和带 Tk、SQLite 的 Python 3.13+，确保终端可以运行 `python`。在仓库根目录打开 PowerShell，执行以下命令。示例在用户主目录下建立新的 WorkHub 文件夹。

```powershell
python -I -B -X utf8 .\workplace-hub\scripts\initialize.py --check
python -I -B -X utf8 .\workplace-hub\scripts\initialize.py --target "$HOME\WorkHub"
```

目标必须尚未创建。双击新目录中的 `workplaceHub.cmd`，使用时保持启动窗口打开。首页按 Ctrl+K 搜索。运行时不需 GitHub 账号或网络连接。

若使用 Codex，将完整的 [workplace-hub](workplace-hub/SKILL.md) 子目录复制到目标项目的 `.agents/skills/` 下。在该项目新会话中可输入「$workplace-hub 请核验模板，在我指定的新目录创建空白工作台」。Skill 与运行目录分开放置。

## 首次使用

| 任务 | 入口与效果 |
| --- | --- |
| 新建项目 | `projectManager.cmd` 创建 28 个标准目录，支持项目快照、比较、校验和独立恢复 |
| 跟踪进度 | 项目仪表盘记录工作版本、状态和待办，支持收藏、最近访问 |
| 导入资料 | 将独立文件放到 `projects/intake`，从收件箱查看分类、型号、项目和重复提示。逐项或批量确认，支持归档历史与撤销 |
| 管理规则 | 从确认过的分类中提取建议，也可手动维护规则。移动前再次核对路径 |
| 查设备 | 按品牌、系列、用途、协议和语言筛选。通信设备说明文件独立分类。设备资料变动后运行 `shared/refreshDeviceIndex.cmd`，再在 `workplaceSearch.cmd` 按 F5 |
| 巡检 | `workplaceCare.cmd` 检查目录、文档链接、快照和索引。重复检测仅列出候选 |
| 离线博图对照 | 使用 `tiaManager.cmd` 查看本机工程与虚拟机盘点结果。可在 Windows 虚拟机共享目录运行 `scanVm.cmd "要盘点的目录"`，需要 .NET Framework 4.8 和共享目录写权限 |
| 复用经验 | 知识库、程序库和技能登记表提供空白结构，可自行填写来源及验证范围 |

## 数据边界

- 发布包仅提供源码和空白模板。安装时检查模板的 SHA-256，再在本机生成数据库和报告。Git 检出时请保留仓库规定的换行格式。
- 工作区会保存索引、部分文档正文、文件路径、归档历史和个人设置。虚拟机盘点包含机器名、路径及校验值。请将生成目录保存在受信任的位置，与公开仓库分开，另行备份。
- 手册正文采样可选用 PyMuPDF，缺少时部分 PDF 识别能力受限。EDZ 和部分压缩包使用 Windows 自带的 tar。自动推荐依赖文件名、内容线索及本地规则，需人工核对。
- 未包含工程软件、MCP 服务、第三方 Skill 或预编译扫描器。虚拟机扫描器由本地 C# 编译器按需编译。盘点只读指定目录中的文件，不连接 PLC。

开发者可在 Windows 仓库根目录运行 `python -I -B -X utf8 tests/smoke.py`，使用临时目录和合成资料检查部署及关键操作。
