# Workplace Hub · v1.1.0

这是一个 Windows 本地工作台，适合把分散的工控项目、设备手册、图纸和待归档资料集中管理。可以独立使用，也可以把 [workplace-hub](workplace-hub/SKILL.md) 安装成 Codex Skill，配合 AI 盘点指定文件夹、挑选资料并整理到收件箱。

**第一次使用**，先[创建空白工作区](#install)，再[用一份资料走完归档](#first)。已有工作区的用户请看[配合 AI 整理本机资料](#organize)。维护框架请看[如何同步到 GitHub](#release)。

<a id="install"></a>
## 1. 安装和启动

### 准备环境

- Windows 10 或 11，Python 3.13 及以上，含 Tk、SQLite 和 `pythonw.exe`。用 `python --version` 检查版本。基础功能使用标准库。
- 在 GitHub 仓库首页选择 **Code → Download ZIP**，解压到单独的源码目录。也可以克隆仓库。私有仓库需要有读取权限。
- 打开同时包含 `README.md`、`workplace-hub`、`tools` 和 `tests` 的目录，在此处打开 PowerShell。下文的命令默认从这个目录运行。

先运行检查，再创建工作区。示例中的 `$HOME\WorkHub` 代表当前用户主目录下的新文件夹。父目录需要已存在。请选择本机磁盘上、源码目录以外的位置。

```powershell
python -c "import tkinter, sqlite3"
python -I -B -X utf8 .\workplace-hub\scripts\initialize.py --check
python -I -B -X utf8 .\workplace-hub\scripts\initialize.py --target "$HOME\WorkHub"
```

初始化会核对模板 SHA-256，生成空目录、操作入口和空白文档，建立设备索引、博图清单、统一索引，最后运行巡检。目标已存在则停止。**已有资料的目录请保留原位**，先在旁边建一个空工作区，再分批导入。

打开新的 `WorkHub` 文件夹，双击 **workplaceHub.cmd**，保持启动窗口运行。浏览器会打开一个仅供本机使用的临时地址。下次仍从启动文件进入。首次启动时项目数和设备资料数为零，搜索能找到随附的使用说明。

| 位置 | 用途 | 更新时怎么处理 |
| --- | --- | --- |
| 解压或克隆的源码目录 | 存放通用 Skill、模板、测试和发布检查工具 | 仅这里的已审核文件可用于发布 |
| 项目下的 `.agents/skills/workplace-hub/` | 可选，供 Codex 调用 | 只更新这份 Skill，保留其他项目的技能 |
| 新创建的 `WorkHub` | 存放工作台、实际资料和本地记录 | 单独备份，保持在 GitHub 仓库外 |

### 配合 Codex 使用

把本仓库中完整的 `workplace-hub` 子目录复制到需要此技能的本地项目下，确保可见 `.agents/skills/workplace-hub/SKILL.md`。保留同级的 `agents`、`assets` 和 `scripts`。不要把安装后的整个工作区放入技能目录。打开该项目的新聊天，明确工作路径和允许的操作。

> $workplace-hub 检查我指定的工作区是否已初始化。已有工作区只读查看入口和巡检结果，缺少资料的地方列出来，先不移动任何文件。

工作台可离线运行。AI 对话使用所选客户端及模型，给 AI 的文件名、路径、正文或命令输出可能发送给模型服务。涉及保密资料时，先在本机终端操作，仅将脱敏后的统计结果交给 AI。AI 对话和 GitHub 发布分别控制。

<a id="first"></a>
## 2. 用一份资料走完归档

1. 打开 **项目仪表盘 → 新建与归档**，也可双击 `projectManager.cmd`。新建项目，代号填 `demoCell`，显示名填「示例单元」。代号以小写字母开头，使用英文字母和数字，最多 56 个字符。管理器创建 28 个标准目录和项目 README。
2. 回到工作台点 **刷新**。在项目仪表盘点项目名查看目录，点铅笔登记进度、工作版本和待办。
3. 用一份无敏感内容的练习文件，例如 `demoCell_BOM.txt`，写入「采购清单」。把它的副本放到运行目录的 `projects/intake` 第一层。
4. 打开 **资料收件箱 → 重新识别**。点文件名查看推荐依据，点 **审核**，核对项目为「示例单元」、类别为「采购清单」。若建议不准确，手动选择。
5. 点 **核对移动路径**。预期目录为 `projects/industrial-automation/demoCell/electrical/bom/procurement/`。练习时可取消「记住本次分类」。确认后，工作台将收件箱中的副本移入目标目录，保留文件名。
6. 等待索引更新后刷新，按 **Ctrl+K** 搜索文件名。需要撤回时，在 **归档历史** 选择对应记录，预览路径并确认撤销。文件回到收件箱，原始来源目录不受影响。

<a id="organize"></a>
## 3. 配合 AI 整理本机资料

工作台不会监视下载目录，也不会自行遍历整台电脑。先指定一个待整理文件夹和一个已初始化的工作区。建议先处理少量独立手册、表格或图纸，再扩大范围。

### 直接发给 AI 的三段话

**第一步，只盘点。**

> $workplace-hub 请只统计我指定的“待整理”目录第一层，输出各类型数量和跳过项数。先不读取正文，不展示文件名，不复制、不移动、不删除，不发布到 GitHub。

**第二步，生成建议。** 在可以向所用模型展示文件名时再继续。

> 允许查看这一层的候选文件名和大小。请按编号、文件名、资料类型、可能归属、建议位置、需确认事项列成表。项目不确定就留空，同一客户的不同项目分开。只给建议，等待我选编号。

**第三步，按编号复制。**

> 仅把我选定的编号复制到指定工作区的收件箱，保留来源文件和文件名，遇到同名或文件变化就停止。汇报已复制和未完成的编号。最终归档由我在工作台确认。

### 也可以自己在 PowerShell 操作

以下示例假定已在主目录下准备好独立的「待整理」文件夹。把变量改成自己的路径，先运行前两条命令查看结果。

```powershell
$source = "$HOME\待整理"
$workspace = "$HOME\WorkHub"
$helper = ".\workplace-hub\scripts\organize.py"
python -I -B -X utf8 $helper --source $source
python -I -B -X utf8 $helper --source $source --list
```

第一条 Python 命令只显示各扩展名数量及跳过数量。第二条增加文件名、字节数和 16 位编号。核对后，把下面的占位文字换成实际编号。选多个时用空格分开。

```powershell
python -I -B -X utf8 $helper --source $source --workspace $workspace --copy 编号一 编号二
```

- 助手仅处理单层目录，不递归。支持 PDF、Office 文档、TXT、CSV、常见图片、DWG、DXF、EDZ 和部分通信文件。跳过子目录、空文件、隐藏项、链接、硬链接及不支持的格式。需要整理子目录时，单独指定它。
- 遇到常见博图、EPLAN 等工程入口时停止。不要选正在使用的工程或配套子目录。完整工程应按原工程软件的归档流程处理。助手无法识别所有厂商工程。
- 盘点阶段只查文件属性。复制阶段会读取所选文件并核对 SHA-256，保留来源。来源目录与工作区不能互相包含。单次最多 50 项。编号失效请重新列出。同名项不会覆盖。中途失败先核对已经输出的编号及收件箱。
- 复制后打开工作台 **资料收件箱 → 重新识别**。工作台会在本机采样部分正文、识别品牌和型号、比对索引和重复情况。编号只用于选择复制对象，最终位置以审核页为准。

## 4. 资料放在哪里

| 内容 | 运行目录下的位置 |
| --- | --- |
| 项目 | `projects/industrial-automation/项目代号/` |
| 采购与估价 | 项目下的 `electrical/bom/procurement/` 和 `electrical/bom/estimation/` |
| 电气设计 | 项目下的 `electrical/eplan/` 和 `electrical/drawings/` |
| PLC、HMI、机器人、I/O | 项目下的 `automation/plc/`、`automation/hmi/`、`automation/robot/`、`automation/ioAndNetwork/` |
| 调试、交付、历史 | 项目下的 `commissioning/`、`deliverables/`、`archive/` |
| 通用手册 | `shared/devices/设备类别/品牌/系列/manuals/` |
| 通信设备说明 | `shared/devices/deviceDescriptions/品牌/协议或系列/fieldbus/`，可供不同控制平台共用 |
| EPLAN 部件 | `shared/electrical-design/eplan/parts/品牌/` |
| 经验、纠错、可复用模块 | `knowledgeBase/`、`knowledgeBase/lessonsLearned/`、`shared/programLibrary/` |

项目目录用英文小驼峰，显示名可以用中文。文件名与原生工程的配套结构保持不变。知识库、程序库和技能登记表提供空白入口。登记经验时写明来源、适用版本、验证范围和未决项。

## 5. 日常使用

| 任务 | 操作与注意事项 |
| --- | --- |
| 搜索与收藏 | Ctrl+K 输入型号、订货号或项目名，叠加项目、格式、协议筛选。点星标收藏，在「收藏与最近」管理访问记录 |
| 批量审核 | 勾选最多 50 项，点「批量审核」，逐行核对来源与目标。预览 5 分钟内有效。部分成功后发生错误，先查归档历史 |
| 规则管理 | 成功归档时勾选「记住本次分类」可积累建议。自定义规则优先，可预览、停用或忘记。推荐不会自行移动文件 |
| 撤销 | 从归档历史预览并确认。目标文件已变化、原位置被占用或存在工程引用时需人工核实 |
| 查重 | 选择范围后运行「重复检测」，对照内容和不同用途。工具只出报告，不会自动删除 |
| 版本 | 用项目管理器预检、创建快照、比较和校验。快照放在 `system/projectVersions/`，恢复副本放在 `system/projectRecovery/`。另做独立备份 |
| 博图对照 | 在虚拟机的共享工作区根目录运行 `.\scanVm.cmd "待盘点目录"`。需要 .NET Framework 4.8 和共享目录写权限。本机双击 `tiaManager.cmd` 更新对照。清单含机器名和路径。文件匹配不能证明 PLC 现场版本 |
| 巡检 | 双击 `workplaceCare.cmd`，查看目录、链接、索引和归档问题。定时检查需要保持检查窗口打开。先看报告再决定是否维护 |

**搜索结果没更新时**，手工改过设备资料或 EDZ，先运行 `shared/refreshDeviceIndex.cmd`。再打开 `workplaceSearch.cmd` 按 F5 更新统一索引，最后回到工作台点「刷新」。工作台刷新只重读已有索引。PDF 正文采样可选用 PyMuPDF，缺少它时部分识别依赖文件名。扫描件可能没有可提取文字。

**已有工作区升级时**，先备份资料和本地记录，用新版在独立新目录试装。更新 Skill 只改变以后可用的工具和模板，已有工作区不会自动升级。核对变更和兼容性后再迁移代码。不要把新模板整体覆盖到运行目录。

<a id="release"></a>
## 6. 如何把改进同步到 GitHub

**只发布通用代码和空白模板。** 日常资料整理与 GitHub 发布是两个独立操作。工作台和发布检查脚本都不会自动推送。私有仓库也应按相同标准审核。

### 可以直接交给 AI 的维护指令

> 将本次工作台的通用改进整理为下一版 Skill。只对比我指定的程序文件与干净模板，在独立源码目录移植必要的代码差异，项目特例留在本机。先列出变更文件、清单差异、隐私检查、测试结果和候选包摘要，先不上传。发现新增文件、客户信息、个人路径或扫描异常就停止并说明。

核对后可发送：

> 按我刚确认的候选包和摘要更新指定的 GitHub 私有仓库。只提交已审查的版本差异，保留原有历史。如果分支或包内容变化，暂停并重新核对。完成后回读提交和文件清单。

### 本机维护步骤

1. 以 GitHub 上已核对的版本为基线，使用独立的源码副本。**不要在资料库根目录运行 Git 初始化、全量暂存、递归同步或整目录压缩。** 不要把运行目录设为自动推送源。
2. 对照下表，只移植通用改动。界面文案、搜索示例、注释、报错、测试数据也要检查。使用合成样例替换真实客户、设备清单、路径和项目版本。需要新文件时，先审核它的用途，再单独审查 [发布路径清单](tools/release-files.txt) 的修改。不要从现有目录自动生成清单。
3. 在源码目录之外准备一个 UTF-8 纯文本文件，每行写一个本机需要排除的关键词，例如客户别名、项目代号、用户名和设备编号。不要把凭据写进该文件。下面用 `$HOME\hubPrivateTerms.txt` 表示它。
4. 运行检查和临时安装测试。若仅修改说明、Skill 指令或辅助脚本，无需重算模板摘要。只有审核过模板差异后，才使用下方的更新清单命令。

| 改进部位 | 仓库中对应位置 |
| --- | --- |
| 工作台前后端 | `workplace-hub/assets/workspace/system/workplaceHub/` |
| 搜索、项目、巡检、博图工具 | 同一模板下的 `system/indexes/`、`system/projectManager/`、`system/maintenance/workspaceCare/`、`system/tiaManager/` |
| AI 使用规则和辅助脚本 | `workplace-hub/SKILL.md` 和 `workplace-hub/scripts/` |
| 使用说明、合成测试和发布检查 | `README.md`、`tests/`、`tools/` |

仅当已审核的模板文件发生变化时运行：

```powershell
python -I -B -X utf8 .\tools\prepare_release.py --private-terms "$HOME\hubPrivateTerms.txt" --refresh-manifest
```

每次发布前逐条执行。任一步失败就停止，处理后重新检查。最后一条命令的输出路径必须是尚不存在的 ZIP 文件。

```powershell
python -I -B -X utf8 .\tools\prepare_release.py --private-terms "$HOME\hubPrivateTerms.txt"
python -I -B -X utf8 .\workplace-hub\scripts\initialize.py --check
python -I -B -X utf8 .\tests\smoke.py
python -I -B -X utf8 .\tools\prepare_release.py --private-terms "$HOME\hubPrivateTerms.txt" --zip "$HOME\workplace-hub-candidate.zip"
```

5. [发布检查脚本](tools/prepare_release.py) 按精确路径核对，拒绝缺失项、额外文件、链接和异常文件类型，检查常见敏感格式、本机关键词以及模板摘要。它只生成本地候选包和 SHA-256。省略 `--private-terms` 时仅执行通用检查。**自动扫描无法识别所有业务机密，必须逐项核对实际差异。**
6. 只从审核过的包提取变更，核对目标账号、仓库、可见性和分支。使用 Git 客户端时，只暂存明确的文件路径，检查 `git diff --cached --name-status` 和 `git diff --cached`。确认后提交并正常推送，避免强制覆盖远端。若曾误暂存私有文件，先停止并检查暂存区与待推送的所有提交。不要依赖后续删除来清理已提交的历史。
7. 发布后回读远端提交，核对路径和内容摘要。需要回退时使用已验证版本，在新目录测试，保留运行资料和原有项目。

**始终留在本机的内容**包括实际项目、知识条目、手册原件、工程快照、索引和正文、虚拟机清单、巡检报告、个人收藏、归档历史、规则数据库、私有关键词表、凭据及其他 Skill。个人记录和索引可能含敏感资料，请限制运行目录的访问权限。仓库内同名的知识库和项目说明仅为空白模板。

## 7. 常见问题

- **目标已存在**。先查看该目录有没有 `workplaceHub.cmd`。已有工作区可直接打开，试装请另选新目录。
- **模板校验失败**。重新取得完整源码，保留 [换行设置](.gitattributes)。使用者不要通过重算摘要绕过校验。
- **列出的文件比原文件夹少**。查看 `skipped`，可能是子目录、未支持的扩展名、空文件或链接。请保留成套工程。
- **归档后搜索不到**。先查归档历史和实际目标位置，确认移动结果后再刷新索引，避免重复导入。
- **发布检查报告额外文件**。先核对该文件是否为运行数据、缓存或编辑器配置。优先换用干净的源码副本，避免为了通过检查扩大清单。
