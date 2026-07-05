# A股高壁垒科技赛道每日选股

每天北京时间 **08:30**（UTC 00:30）由 GitHub Actions 自动执行，扫描持仓、获取最新股价、生成选股报告、邮件发送。

## 首次使用配置

### 1. 在 GitHub 仓库设置 Secrets（Settings → Secrets and variables → Actions）

点击 "New repository secret"，添加以下 3 个 Secret：

| Secret 名称 | 值 |
|---|---|
| QQ_EMAIL | 1786158223@qq.com |
| QQ_AUTH_CODE | pjvusifpblidbiff |

> ⚠️ 以上为真实凭证，请勿泄露。如需更换，在 GitHub 上修改即可，不会历史记录中暴露。

### 2. 修改持仓配置

编辑 `stock_scanner.py` 文件中的 `HOLDINGS` 和 `WATCHLIST` 列表，更新你的持仓和关注标的。

### 3. 手动触发测试

在 GitHub 仓库页面：Actions → "Daily Stock Report" → "Run workflow" → 手动触发一次测试。

## 文件说明

- `.github/workflows/daily-stock-report.yml` — GitHub Actions 工作流配置
- `stock_scanner.py` — 核心扫描脚本
- `reports/` — 生成的每日报告存档
- `history.md` — 推荐历史

## 运行时间

周一至周五 UTC 00:30（北京时间 08:30），A股开盘前 1 小时自动执行。

如果因为仓库排入队列延迟，实际运行时间可能在 08:30-09:00 之间。周末自动跳过。

## 工作原理

1. 脚本启动，判断当日是否为交易日
2. 通过东方财富 API 获取所有持仓 + 关注标的最新股价
3. 获取沪深300、上证指数
4. 对比现价 vs 止损/止盈，生成持仓预警
5. 按模板生成完整报告，输出纯文字
6. 通过 QQ 邮箱 SMTP 发送邮件
7. 报告存档到 `reports/` 目录

## 成本

GitHub Actions 对公开仓库免费，每月 2000 分钟（本任务每月约用 90 分钟），完全够用。
