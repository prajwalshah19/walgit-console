WITH filtered AS (
    SELECT repo_id, slug, user_id, name, email, role, label, source
    FROM effective_access
    WHERE org_id = %(org)s
      AND (%(owner)s OR user_id = %(uid)s)
      AND (%(repo)s::integer IS NULL OR repo_id = %(repo)s)
      AND (%(member)s::integer IS NULL OR user_id = %(member)s)
      AND (%(role)s::text IS NULL OR role = %(role)s)
)
SELECT count(DISTINCT user_id) AS people,
       count(DISTINCT repo_id) AS repositories,
       count(*) AS permissions,
       coalesce(jsonb_agg(to_jsonb(filtered) ORDER BY slug,name,user_id), '[]') AS rows
FROM filtered;
