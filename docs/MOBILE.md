# 移动端适配说明

- 断点：手机 &lt;640px、平板 sm/md、桌面 `md:` 及以上（Tailwind 默认）。
- 手机：顶栏 + 汉堡抽屉（Sheet）+ 底部 5 项导航；桌面保留左侧边栏。
- 表格在手机端改为卡片列表（主播页等）。
- 可点击区域 `min-h-11`（44px）；输入框 `font-size: 16px`；`viewport-fit=cover` + `safe-area-inset`。
- 验证：使用 **Vitest + jsdom** 在 375×812、768×1024、1440×900 下做溢出冒烟（`npm test`），**未运行 Playwright/真实浏览器**。
