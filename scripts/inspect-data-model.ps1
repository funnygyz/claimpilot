# 打印数据基座的真实结构，用于核对 / 刷新 docs/data-model/*.md
# 用法：
#   .\inspect-data-model.ps1              # 全部
#   .\inspect-data-model.ps1 -Only pg     # 只导 PostgreSQL（pg|milvus|neo4j|redis）
param(
    [ValidateSet('all', 'pg', 'milvus', 'neo4j', 'redis')]
    [string]$Only = 'all'
)
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'

$scriptDir = Split-Path -Parent $PSCommandPath
$repo = $scriptDir
for ($i = 0; $i -lt 8; $i++) {
    if (Test-Path (Join-Path $repo 'infra\docker-compose.yml')) { break }
    $parent = Split-Path -Parent $repo
    if (-not $parent) { break }
    $repo = $parent
}

$pgConn = @('exec', '-e', 'PGPASSWORD=claimpilot', 'cp-postgres', 'psql', '-U', 'claimpilot', '-d', 'claimpilot')

function Section($title) {
    Write-Output ''
    Write-Output ('## ' + $title)
    Write-Output ''
}

# ---------------------------------------------------------------- PostgreSQL
if ($Only -in 'all', 'pg') {
    Section 'PostgreSQL · schema 与表数量'
    & docker @pgConn -c "select table_schema, count(1) as tables from information_schema.tables where table_schema in ('biz','ai') group by 1 order by 1"

    Section 'PostgreSQL · 业务表字段'
    & docker @pgConn -c "select table_name, ordinal_position as pos, column_name, data_type, is_nullable, coalesce(column_default,'-') as def from information_schema.columns where table_schema='biz' and table_name like 'biz\_%' order by table_name, ordinal_position"

    Section 'PostgreSQL · 索引'
    & docker @pgConn -c "select tablename, indexname, indexdef from pg_indexes where schemaname='biz' and tablename like 'biz\_%' order by 1,2"

    Section 'PostgreSQL · 约束'
    & docker @pgConn -c "select conrelid::regclass as tbl, conname, contype, pg_get_constraintdef(oid) as def from pg_constraint where connamespace='biz'::regnamespace and conrelid in (select oid from pg_class where relnamespace='biz'::regnamespace and relname like 'biz\_%') order by 1,2"

    Section 'PostgreSQL · 行数'
    & docker @pgConn -c "select 'biz_ticket' as tbl, count(1) as rows from biz.biz_ticket union all select 'biz_timeline_event', count(1) from biz.biz_timeline_event union all select 'biz_verdict', count(1) from biz.biz_verdict union all select 'biz_rule', count(1) from biz.biz_rule union all select 'biz_review_task', count(1) from biz.biz_review_task"

    Section 'PostgreSQL · 迁移记录'
    & docker @pgConn -c "select app, count(1) as n from biz.django_migrations group by 1 order by 1"
}

# ---------------------------------------------------------------- Milvus
if ($Only -in 'all', 'milvus') {
    Section 'Milvus · 集合'
    try {
        $list = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:19530/v2/vectordb/collections/list' `
            -ContentType 'application/json' -Body '{}' -TimeoutSec 10
        if ($list.data.Count -eq 0) { Write-Output '（无集合）' }
        else {
            $list.data | ForEach-Object { Write-Output ('- ' + $_) }
            foreach ($c in $list.data) {
                Section ('Milvus · 集合结构：' + $c)
                $body = @{ collectionName = $c } | ConvertTo-Json -Compress
                Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:19530/v2/vectordb/collections/describe' `
                    -ContentType 'application/json' -Body $body -TimeoutSec 10 | ConvertTo-Json -Depth 8
            }
        }
    } catch { Write-Output ('Milvus 不可达：' + $_.Exception.Message) }
}

# ---------------------------------------------------------------- Neo4j
if ($Only -in 'all', 'neo4j') {
    Section 'Neo4j · 标签 / 关系类型 / 节点数'
    $q = 'CALL db.labels() YIELD label RETURN collect(label) AS labels'
    & docker exec cp-neo4j cypher-shell -u neo4j -p claimpilot $q 2>&1 | Select-Object -Last 4
    & docker exec cp-neo4j cypher-shell -u neo4j -p claimpilot 'MATCH (n) RETURN count(n) AS nodes' 2>&1 | Select-Object -Last 4

    Section 'Neo4j · 约束'
    & docker exec cp-neo4j cypher-shell -u neo4j -p claimpilot 'SHOW CONSTRAINTS' 2>&1 | Select-Object -First 20

    Section 'Neo4j · 索引'
    & docker exec cp-neo4j cypher-shell -u neo4j -p claimpilot 'SHOW INDEXES' 2>&1 | Select-Object -First 20
}

# ---------------------------------------------------------------- Redis
if ($Only -in 'all', 'redis') {
    Section 'Redis · 概况'
    & docker exec cp-redis redis-cli -a claimpilot dbsize 2>$null
    Write-Output 'key 前缀（最多 20 个）：'
    & docker exec cp-redis redis-cli -a claimpilot --scan --pattern 'cp:*' 2>$null | Select-Object -First 20
    Write-Output 'maxmemory / policy：'
    & docker exec cp-redis redis-cli -a claimpilot config get maxmemory 2>$null
    & docker exec cp-redis redis-cli -a claimpilot config get maxmemory-policy 2>$null
}

Write-Output ''
Write-Output '完成。与 docs/data-model/*.md 不一致时，以本输出为准，先修库/迁移再修文档。'
