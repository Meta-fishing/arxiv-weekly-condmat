# 📰 arXiv Weekly CondMat

> [!CAUTION]
> 若您所在法域对学术数据有审查要求，谨慎运行本代码；任何二次分发版本必须履行合规审查（包括但不限于原始论文合规性、AI合规性）义务，否则一切法律后果由下游自行承担。

> [!CAUTION]
> If your jurisdiction has censorship requirements for academic data, run this code with caution; any secondary distribution version must fulfill the content review obligations, otherwise all legal consequences will be borne by the downstream.

每周自动抓取 **cond-mat.str-el（强关联电子系统）** 与 **cond-mat.quant-gas（量子气体）** 两个方向的 arXiv 新论文（最近 5 个工作日），用 **DeepSeek** 生成中文 AI 摘要与方向周报，并通过 GitHub Pages 发布成免维护的论文追踪网站。

👉 **[立即访问](https://meta-fishing.github.io/arxiv-weekly-condmat/)** — 无需安装，打开即用。

## ✨ 现有功能

**📚 每周自动抓取**
- GitHub Actions 定时运行（每周五 17:30 UTC），抓取两个分类最近 5 个工作日的全部论文（含交叉分类，一次抓取约 200 篇）
- 批量 arXiv API 元数据查询（2~3 次调用替代逐篇 200+ 次请求），爬取阶段仅需几分钟
- 数据存于独立 `data` 分支，网站通过 jsDelivr CDN 读取，国内访问友好；推送后自动刷新 CDN 缓存

**🤖 AI 中文摘要（Smart AI Summarization）**
- 每篇论文由 DeepSeek 生成结构化中文解读：一句话总结（tldr）、研究动机、方法、结果、结论
- 成本低：每周约 200 篇，仅需几元人民币
- 可选访问密码保护（未设置时公开访问）

**📋 方向周报（Weekly Digest）**
- 每周为三个重点方向各生成一份中文周报：**铜氧化物超导**、**强关联数值计算**（DMRG / 张量网络 / QMC / 精确对角化 / DMFT 等）、**cavity-QED 与光-物质相互作用**
- 每份周报包含：本周概述（200–300 字）、2–5 篇重点论文及一句话点评（可点击跳转 arXiv）、趋势观察
- 某方向本周无论文时自动跳过

**🔍 智能阅读体验**
- 默认高亮三个重点方向的相关论文（关键词可在 Settings 中自定义）
- 关键词 / 作者 / 标题摘要全文搜索、分类筛选、单日期与日期范围切换
- 桌面端与移动端自适应，偏好设置保存在本地浏览器，不上传任何数据

**🛡️ 健壮性**
- 爬取结果为空（arXiv API 故障/限流）时显式失败并提示，不再静默跳过
- AI 增强或周报生成失败不影响论文数据发布

## 🚀 使用方法

直接阅读：打开 https://meta-fishing.github.io/arxiv-weekly-condmat/ ，右上角选择日期即可浏览各期论文与周报。

<details>
<summary>如果你想自己部署（修改分类 / 换模型 / 换语言），点这里</summary>

1. Fork 本仓库到自己的账号。
2. 进入 **Settings → Secrets and variables → Actions**。
3. 在 **Secrets** 中新建：
   - `OPENAI_API_KEY`：你的 API Key（如 DeepSeek Key）
   - `OPENAI_BASE_URL`：与 Key 对应的服务地址（如 `https://api.deepseek.com/v1`）
   - `ACCESS_PASSWORD`（可选）：设置后网站需要密码访问
4. 在 **Variables** 中新建：
   - `CATEGORIES`：抓取的 arXiv 分类，逗号分隔，如 `cond-mat.str-el,cond-mat.quant-gas`
   - `LANGUAGE`：输出语言，如 `Chinese`
   - `MODEL_NAME`：模型名，如 `deepseek-chat`
   - `EMAIL` / `NAME`：用于 workflow 提交代码的 git 身份
5. 进入 **Settings → Actions → General**，把最下方 **Workflow permissions** 设为 **Read and write permissions** 并保存（否则 workflow 无法推送数据）。
6. 进入 **Actions → arXiv-daily-ai-enhanced → Run workflow** 手动触发一次测试（全程约 15–40 分钟）。
7. 部署网站：**Settings → Pages**，`Source` 选 **Deploy from a branch**，分支选 `main` / `/(root)`，保存后等待几分钟，访问 `https://<你的用户名>.github.io/<仓库名>/`。

> 注意：`OPENAI_API_KEY` 与 `OPENAI_BASE_URL` 必须属于同一家服务商，且账户需要有余额，否则 AI 摘要步骤会失败。
</details>

## 🛠️ 维护日志

本项目基于 [dw-dengwei/daily-arXiv-ai-enhanced](https://github.com/dw-dengwei/daily-arXiv-ai-enhanced) 二次开发。

| 日期 | 改动 |
|---|---|
| 2026-11-30 | 项目初始化：分类改为 cond-mat.str-el / cond-mat.quant-gas；日报改为周报（cron：每周五 17:30 UTC）；部署到 GitHub Pages |
| 2026-12-01 | 修复 listing 解析：跳过 Replacement 子列表锚点、完整抓取交叉分类；改用 `/recent?show=2000` 一次拉全；数据经 jsDelivr CDN 分发并推送后自动刷新缓存；网站默认高亮铜氧化物超导 / 强关联数值计算 / cavity-QED 三方向论文 |
| 2026-12-01 | 修复 AI 增强步骤因缺失 `runtime.py` / `content_filter.py` 导致的 `ModuleNotFoundError`（同步上游最新 `enhance.py`） |
| 2026-12-01 | 新增**方向周报**功能：后端 `weekly_digest.py` 为三方向生成中文周报，workflow 自动执行，网站新增「本周方向周报」板块 |
| 2026-12-02 | 修复 arXiv API 返回 403/429 时空爬取被误判为"无新内容"而静默跳过：元数据查询改为批量（2~3 次 API 调用替代逐篇 200+ 次）；爬取结果为空时 workflow 显式失败 |

## Star History

[![Stargazers over time](https://starchart.cc/Meta-fishing/arxiv-weekly-condmat.svg?variant=adaptive)](https://starchart.cc/Meta-fishing/arxiv-weekly-condmat)
