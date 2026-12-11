# Walgit Stage 3 voiceover

Chapter times match the final narrated cut. The original voiceover was recorded in eight separate files.

## 01 · 0:00–0:30 · OCI deployment

This is Walgit, a repository access console. The OCI metadata identifies the prajnode VM in the Chicago region. Docker Compose shows Walgit and PostgreSQL healthy on that machine. Caddy routes the public Walgit hostname to FastAPI. The homepage and API health endpoint both return HTTP 200 over public HTTPS. The health endpoint runs a database query, which verifies that FastAPI can reach PostgreSQL.

## 02 · 0:30–1:02 · Before and after

**Cue · zero report.** I’m filtering to wal-engine and Morgan Lee. The repository is private, and Morgan starts with no effective permission. The repository and member choices come from PostgreSQL.

**Cue · grant form, then Writer report.** I choose Writer and save. The same filter now shows one person, one repository, and one permission. The report identifies the direct grant as the source. It also understands inherited roles, so this table shows effective access.

## 03 · 1:02–1:40 · SQL injection protection

**Cue · report SQL.** The query uses named placeholders for its filter values. FastAPI parses the numeric IDs, then Psycopg sends the values in a separate mapping. The application checks organization membership and limits rows to what the caller may see.

**Cue · grant insert.** The INSERT uses positional placeholders. The query text is fixed, and the role and IDs go into a separate tuple. A user value cannot become part of the SQL command. Input validation and foreign keys provide separate type and relationship checks.

## 04 · 1:40–2:33 · Workload indexes

**Cue · organization picker.** The picker finds memberships by the signed-in user ID. The primary key starts with organization ID, so the additional index leads with user ID. PostgreSQL shows a bitmap index scan for that lookup.

**Cue · Direct grants.** The Direct grants screen finds grants within an organization. The index starts with organization ID and then user ID, which also supports the member-restricted query shown here. The grants primary key supports point lookups and the access view’s grant join. These plans illustrate eligible paths by discouraging sequential scans for this session. On a tiny demo dataset the normal planner may choose a sequential scan.

## 05 · 2:33–3:04 · Constraint indexes

The email unique index supports sign-in, and the digest primary key supports session lookup. The membership primary key supports the organization-and-user permission check. The repository organization-and-slug key enforces unique names within an organization and can support the ordered picker. Some indexes, including the composite repository key used by the grant foreign key, primarily enforce constraints.

## 06 · 3:04–3:46 · Transactions and isolation

**Cue · update and audit code.** The request opens one connection, checks permission, updates the grant, then records the audit event on that same connection. The context commits on success and rolls back if an exception escapes. The change and audit event commit together.

**Cue · isolation and committed audit.** The app explicitly chooses Read Committed. Each statement sees committed data as of the start of that statement. The report gets its rows and totals in one statement, so both reflect the same snapshot. The database output shows the audit rows from this walkthrough.

## 07 · 3:46–4:19 · Concurrent edit

**Cue · Reader edit, then conflict.** I open the same grant in two tabs. The first changes Writer to Reader. The second still holds the earlier version and tries to save Admin. The update checks the saved version and increments it. When the old version no longer matches, the API returns HTTP 409 and inserts no audit event.

**Cue · Reader report, then zero.** The report confirms Reader survived. I revoke the temporary grant and the filtered report returns to zero.

## 08 · 4:19–5:06 · AI Usage

I developed the idea, design and presentation format. ChatGPT and Codex assisted with implementation, demo preparation, testing, seeding demo data and deployment. Agent-run checks exercised the PostgreSQL workflow and the stale-edit conflict.

**Cue · personal verification.** I signed into the hosted app, changed a grant, and used a PostgreSQL viewer to inspect the affected rows. I also tested concurrent edits in two tabs and checked the result in the database. I reviewed the SQL queries for injection protection.

## References

- [Psycopg parameter binding](https://www.psycopg.org/psycopg3/docs/basic/params.html)
- [PostgreSQL 17 transaction isolation](https://www.postgresql.org/docs/17/transaction-iso.html)
