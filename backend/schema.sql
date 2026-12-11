CREATE TABLE organizations (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);
CREATE TABLE users (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text UNIQUE NOT NULL,
    name text NOT NULL,
    password_hash text
);
CREATE TABLE sessions (
    digest text PRIMARY KEY,
    user_id integer NOT NULL REFERENCES users,
    expires_at timestamptz NOT NULL
);
CREATE TABLE memberships (
    org_id integer REFERENCES organizations,
    user_id integer REFERENCES users,
    owner boolean NOT NULL DEFAULT false,
    PRIMARY KEY (org_id,user_id)
);
CREATE TABLE repositories (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id integer NOT NULL REFERENCES organizations,
    slug text NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9_-]{0,62}$'),
    description text NOT NULL DEFAULT '',
    internal boolean NOT NULL DEFAULT false,
    storage_key uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    version integer NOT NULL DEFAULT 1,
    UNIQUE (org_id,slug), UNIQUE (org_id,id)
);
CREATE TABLE roles (
    code text PRIMARY KEY,
    rank integer NOT NULL UNIQUE,
    label text NOT NULL
);
CREATE TABLE grants (
    org_id integer NOT NULL,
    repo_id integer NOT NULL,
    user_id integer NOT NULL,
    role text NOT NULL REFERENCES roles(code),
    version integer NOT NULL DEFAULT 1,
    PRIMARY KEY (repo_id,user_id),
    FOREIGN KEY (org_id,repo_id) REFERENCES repositories(org_id,id) ON DELETE CASCADE,
    FOREIGN KEY (org_id,user_id) REFERENCES memberships(org_id,user_id) ON DELETE CASCADE
);
CREATE TABLE audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    org_id integer NOT NULL REFERENCES organizations,
    actor integer NOT NULL REFERENCES users,
    action text NOT NULL,
    target text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT now()
);
-- Prefer the highest role. Break ties in favor of an inherited permission
-- so the report shows when revoking a direct grant would leave access intact.
CREATE VIEW effective_access AS
SELECT DISTINCT ON (r.id,m.user_id)
    r.org_id, r.id AS repo_id, r.slug, m.user_id, u.name, u.email,
    role.code AS role, role.label, policy.source
FROM repositories r
JOIN memberships m ON m.org_id=r.org_id
JOIN users u ON u.id=m.user_id
LEFT JOIN grants g ON (g.repo_id,g.user_id)=(r.id,m.user_id)
CROSS JOIN LATERAL (VALUES
    (CASE WHEN m.owner THEN 'admin' END, 'Organization owner', 1),
    (CASE WHEN r.internal THEN 'reader' END, 'Internal repository', 2),
    (g.role, 'Direct grant', 3)
) AS policy(code,source,priority)
JOIN roles role ON role.code=policy.code
ORDER BY r.id,m.user_id,role.rank DESC,policy.priority;
