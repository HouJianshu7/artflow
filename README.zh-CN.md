# ArtFlow · 板绘创作事务助手

[English](README.md) · [完整演示视频](https://github.com/HouJianshu7/artflow/releases/tag/v0.1.0) · [架构说明](docs/ARCHITECTURE.md)

**记住创作思路，收集参考素材，确认交付再打包。**

[![实际应用操作预览](docs/media/workflow.gif)](https://github.com/HouJianshu7/artflow/releases/download/v0.1.0/ArtFlow_Demo.mp4)

这是围绕我个人板绘习惯开发的创作事务助手：画着画着容易忘记待办，参考图、版本文件与交付要求又散落在不同地方。ArtFlow 用持久备忘和对话连接这些事务，保留画师对创作内容的决定权，不分析、评价或修改画面。

## 四个独立组件

| 创作助手 | 备忘 | 版本 | 图片参考 |
|---|---|---|---|
| ![助手](docs/media/chat.png) | ![备忘](docs/media/notes.png) | ![版本](docs/media/versions.png) | ![参考](docs/media/references.png) |

Windows 伴随窗口支持独立拖动、缩放、置顶、收起和隐藏；共享项目、语言与后端，保存布局偏好。也可使用完整浏览器工作台。截图来自实际应用的离屏渲染和隔离测试数据，不能代替跨绘画软件的桌面交互验证。

## 主要功能

- **跨会话备忘：**自然语言一次保存多条想法或待办，重启后读取上下文，保留未完成事项。
- **创作事务计划：**模型生成可执行步骤，逐步运行、暂停与恢复，遇到人工事项等待画师处理。
- **主动找图：**按构图要素分别检索，优先 Pinterest、Pixiv，在应用内预览，自己选择收藏。Pixiv 先发现原作链接，再读取原站公开预览；不使用转载站的图片。
- **资料核验：**专用研究表单执行搜索、读取、调整查询，提供原文引用与来源链接。
- **聊天准备交付：**上传附件、提出版本与技术规格、确认设置、根据已有事实起草说明。
- **失败后修正：**导出检查失败时，仅在允许的候选中换选，不自动降低规格。
- **明确审批打包：**审阅固定方案后单独批准本地 ZIP，私人备忘不进入交付包。
- **中英文切换：**默认英文，支持中文界面与生成内容。

实际演示中，320×640 的首选文件未通过 640×640 规格，助手改选获准的同版本备用图，之后仍等待单独的打包批准。

## 安装与运行

需要 Python 3.10+、支持项目所用非交互参数的官方 Codex CLI，以及有对应模型使用权限的 ChatGPT 账号。账号限额和可用模型由服务提供方决定，项目本身不提供模型额度。

```powershell
git clone https://github.com/HouJianshu7/artflow.git
cd artflow
python -m pip install -r requirements.txt
codex login status
python app.py
```

浏览器访问 **http://127.0.0.1:8765**。需要登录时使用官方 `codex login`。应用使用已有 CLI 登录，不提取 OAuth 令牌，不要求另填 OpenAI API Key。

启动桌面组件：

```powershell
python -m pip install -r requirements-desktop.txt
python desktop.py
```

也可双击 `start-desktop.cmd`。更多配置见 [SETUP.md](docs/SETUP.md)。

## 当前边界

这是单用户本地应用，本地数据未加密，没有多用户认证或自动备份。Pinterest/Pixiv 结果和预览可用性受平台影响；看到图片不代表获得转载许可。引用匹配也不能替代语义核对。

录制中，聊天没有转交来源核验请求，使用专用研究入口完成；视频如实保留这一限制。原生桌面焦点、置顶与多屏体验仍需要单独手测。

已有166项Python回归测试通过，以及包含真实模型请求和提示注入的开发评估。17个工作流观察点相互关联，不等于17个独立基准任务。详见 [验证说明](docs/VERIFICATION.md)。

2026-12-01 的 Pixiv 实测中，雪景与围巾两组共找到 7 张原站预览，全部在应用中加载成功；已验证放大、手动收藏、本地缓存、去重与重启恢复。[专项测试记录](docs/PIXIV_VERIFICATION.md)。无需新增付费搜索服务或绑定银行卡；使用已有模型账号的可用额度。这是一次小样本实测，不代表所有关键词都能得到结果。

## 我的参与与 AI 辅助

我负责确认需求、检查架构、评估实用性、提出新的功能方向。Codex 生成了大部分代码、测试和文档，并执行已记录的自动化验证。演示视频通过自动化操作真实应用录制，明确说明使用电脑配音。
