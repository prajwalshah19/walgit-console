\pset pager off
SELECT version() AS postgres_version;
SHOW transaction_isolation;

SELECT tablename, indexname, indexdef
FROM pg_indexes WHERE schemaname = 'public' ORDER BY tablename, indexname;

-- Demonstrate eligible index paths. The demo seed is small enough that the
-- default planner may prefer a sequential scan. This setting is session local.
BEGIN;
SET LOCAL enable_seqscan = off;
EXPLAIN (COSTS OFF)
SELECT o.id, o.name, m.owner FROM organizations o JOIN memberships m ON o.id = m.org_id
WHERE m.user_id = 1 ORDER BY o.id;
EXPLAIN (COSTS OFF)
SELECT g.*, r.slug, u.name FROM grants g JOIN repositories r ON r.id = g.repo_id
JOIN users u ON u.id = g.user_id WHERE g.org_id = 1 AND g.user_id = 2
ORDER BY r.slug, u.name;
EXPLAIN (COSTS OFF)
SELECT id, slug, description, internal, version FROM repositories WHERE org_id = 1 ORDER BY slug;
ROLLBACK;
