# 智信号 · 安卓手机 PWA 股票买卖监控 + 免费云端推送

## 5 分钟上线步骤

1. **创建免费 GitHub 仓库**：新建一个公开或私有仓库，将本压缩包内所有文件（含 `.github` 文件夹）上传到仓库根目录。
2. **开启手机 PWA 网页访问（GitHub Pages）**：
   - 进入仓库 `Settings → Pages`，Source 选择 `Deploy from a branch`，Branch 选择 `main` / `/ (root)`，保存。
   - 等待 1 分钟生成网址后，用安卓手机 Chrome 打开该网址，点右上角 `⋮ → 添加到主屏幕 → 安装`，桌面就会出现独立 App 图标。
3. **开启免费云端定时推送（GitHub Actions）**：
   - 进入仓库 `Settings → Secrets and variables → Actions → New repository secret`，任选一种渠道配置：
     - 微信推送（PushPlus）：新增 `PUSHPLUS_TOKEN`
     - 飞书机器人：新增 `FEISHU_WEBHOOK`
     - 钉钉机器人：新增 `DINGTALK_WEBHOOK`
     - Telegram：新增 `TELEGRAM_BOT_TOKEN` 和 `TELEGRAM_CHAT_ID`
   - 进入仓库 `Actions` 标签页，手动点击一次 `Run workflow` 即可立即抓取最新行情并测试推送。
4. **修改自选股与目标价**：
   - 直接在手机 PWA 的「规则与自选」页面调好参数后点击「导出配置」，复制替换仓库中的 `config/watchlist.json` 即可。
