-- ClaimPilot 双 schema：业务表归 Django，AI 表归 FastAPI，互不写对方的数据。
CREATE SCHEMA IF NOT EXISTS biz;
CREATE SCHEMA IF NOT EXISTS ai;

COMMENT ON SCHEMA biz IS '工作台业务表（Django 独占写）';
COMMENT ON SCHEMA ai  IS 'AI 服务表：trace 关联、评估集、检索日志（FastAPI 独占写）';
