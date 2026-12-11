-- The organization picker looks up memberships by user_id, the second
-- column of the membership primary key.
CREATE INDEX IF NOT EXISTS memberships_user_org_idx ON memberships (user_id, org_id);

-- The Direct grants tab lists grants within an organization. Put org_id
-- first so member-restricted requests can also use the second key.
CREATE INDEX IF NOT EXISTS grants_org_user_idx ON grants (org_id, user_id);
