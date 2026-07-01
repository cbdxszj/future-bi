# 请求书 BI 平台（Superset 底座）

这个目录是基于 Apache Superset 的请求书数据分析平台骨架。

## 架构

```text
请求书 CSV
  -> importer 上传/解析/清洗
  -> PostgreSQL invoice schema
  -> Apache Superset 数据集、图表、Dashboard
```

## 服务

- Superset: http://127.0.0.1:8088
- CSV 导入服务: http://127.0.0.1:8090
- PostgreSQL: 127.0.0.1:5432

默认 Superset 登录：

- 用户名：`admin`
- 密码：`admin`

## 启动

```bash
cd /Users/jianzhang/Documents/Codex/2026-07-01/zhe/superset-platform
docker compose up --build
```

第一次启动后，在 Superset 里添加数据库连接：

```text
postgresql+psycopg2://invoice_bi:invoice_bi_password@postgres:5432/invoice_bi
```

然后把这些对象添加为 Dataset：

- `invoice.v_invoice_detail`
- `invoice.v_invoice_monthly_summary`

## 推荐 Dashboard

- 月度请求金额趋势：`invoice_month` x `billing_total_amount`
- 客户别请求金额：`billing_company` x `billing_total_amount`
- 契约先别利润：`contract_company` x `profit`
- 支付先成本排行：`vendor_company` x `vendor_total_amount`
- 案件别明细：`project_name`、`worker_or_item`、请求金额、支付金额、利润

## 当前字段策略

平台保存两类数据：

- `raw_data`: 原始 CSV 行，JSONB 保存全部字段
- 常用分析列：把请求金额、支付金额、客户、案件、日期、利润等字段提取为 PostgreSQL 类型

这样每月 CSV 字段有小变化时，原始数据不会丢；常用 Dashboard 也能直接跑。

## 后续定制 Superset

建议按这个顺序做：

1. 先让 PostgreSQL 数据集和 Dashboard 跑通
2. 固化请求书业务指标和默认 Dashboard
3. 定制 Superset logo、菜单、语言、权限
4. 需要时再开发 Superset 插件或嵌入式页面
