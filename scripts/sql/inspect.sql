-- 数据基座自检：schema、表、行数
\dn
\dt biz.*

SELECT table_schema, count(1) AS tables
FROM information_schema.tables
WHERE table_schema IN ('biz', 'ai')
GROUP BY table_schema
ORDER BY table_schema;
