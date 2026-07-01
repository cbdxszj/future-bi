# 二次开发路线

## 第一阶段：内部可用

- 使用 importer 上传 CSV
- 写入 PostgreSQL
- Superset 手动连接数据库
- 创建基础 Dataset 和 Dashboard

## 第二阶段：业务固化

- 增加导入校验：重复批次、缺失金额、日期异常、利润率异常
- 增加字段映射配置文件
- 增加导入批次回滚
- 增加月度结账状态

## 第三阶段：Superset 定制

- 替换品牌和默认语言
- 预置数据库连接、Dataset、Dashboard
- 限制普通用户菜单
- 增加从 Superset 进入上传服务的导航入口

## 第四阶段：生产化

- 使用公司 SSO
- HTTPS 和反向代理
- 自动备份 PostgreSQL
- 审计日志
- 权限按部门拆分
