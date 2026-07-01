# Future BI on Vercel

这是不用 Superset 的轻量请求书 BI 版本，适合部署到 Vercel。

## 架构

```text
Next.js on Vercel
  -> CSV 上传 API
  -> PostgreSQL
  -> 页面内选择维度/指标/图表
```

数据库建议使用 Neon、Supabase、Vercel Marketplace 里的 Postgres，或公司已有 PostgreSQL。

## 本地启动

```bash
cd vercel-bi
cp .env.example .env.local
npm install
npm run init-db
npm run dev
```

打开：

```text
http://127.0.0.1:3000
```

## Vercel 部署

1. 在 Vercel 创建项目，Root Directory 选择 `vercel-bi`
2. 添加环境变量 `DATABASE_URL`
3. 部署前先在本地或数据库控制台执行 `db/schema.sql`
4. 部署后打开站点上传 CSV

## 已支持

- 日文请求书 CSV 上传
- `utf-8`、`shift_jis` 等编码识别
- 原始 CSV 行保存到 `raw_data JSONB`
- 常用请求/支付/利润字段保存成 PostgreSQL 类型
- 选择维度、指标、聚合方式、Top N
- 生成柱状图和折线图

## 注意

Vercel Serverless 更适合小文件和低频上传。你现在数据流不大，所以这个版本合适；如果后面文件变大或并发变高，再把导入 API 拆到独立后端即可。
