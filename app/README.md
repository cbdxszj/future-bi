# 请求书数据分析平台

这是一个本地可运行的原型平台，用于上传每月请求书 CSV、导入 SQLite 数据库，并按选择的维度和指标生成图表。

## 启动

```bash
cd /Users/jianzhang/Documents/Codex/2026-07-01/zhe
PYTHONPYCACHEPREFIX=/Users/jianzhang/Documents/Codex/2026-07-01/zhe/work/pycache python3 app/server.py
```

打开：

```text
http://127.0.0.1:8765
```

## 功能

- 上传 CSV 并入库到 `app/invoice_analytics.db`
- 自动识别 `UTF-8`、`CP932`、`Shift-JIS` 等常见编码
- 自动识别可计算的数字字段
- 选择维度、指标、聚合方式和 Top N
- 生成柱状图、折线图、饼图
- 下载图表 PNG
- 查看导入数据的前 20 行明细

## 已验证样例

文件 `請求情報_20260630090504.csv` 已成功识别为 `cp932` 编码并导入 3 行数据。测试分析：

- 维度：`契約先名`
- 指标：`請求対象金額`
- 聚合：`sum`

返回结果包含 `A株式会社`、`B株式会社`、`C株式会社` 三个分组。
