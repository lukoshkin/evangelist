## Ad hoc service inspection: curl + tokens, not MCP

For one-off, read-only exploration of a service that has an MCP server
option which is unmaintained, restricted by policy, or simply not worth
standing up for a quick check — use the service's own REST API directly via
curl with a personal token/key, instead of reaching for an MCP server. This
generalizes across whichever of my repos need it (e.g. agent, analytics,
and orchestrator repos) rather than being duplicated per-repo.

**Snowflake** — checking table structure, grants, and aggregate statistics
(row-level data only with explicit permission — see the access policy below):

```bash
curl -X POST "https://$SNOWFLAKE_ACCOUNT.snowflakecomputing.com/api/v2/statements" \
  -H "Authorization: Bearer $SNOWFLAKE_PAT" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "X-Snowflake-Authorization-Token-Type: PROGRAMMATIC_ACCESS_TOKEN" \
  -d @- <<EOF
{
  "statement": "SELECT ...",
  "warehouse": "$SNOWFLAKE_WAREHOUSE",
  "role": "$SNOWFLAKE_ROLE",
  "database": "$SNOWFLAKE_DATABASE",
  "schema": "$SNOWFLAKE_SCHEMA"
}
EOF
```

- PAT lives in the `SNOWFLAKE_PAT` env var (set after a session reload, never
  committed). The `X-Snowflake-Authorization-Token-Type:
  PROGRAMMATIC_ACCESS_TOKEN` header is required alongside the bearer token or
  Snowflake may reject/misread the token type.
- Account, warehouse, role, database, and schema come from the
  `SNOWFLAKE_ACCOUNT` / `_WAREHOUSE` / `_ROLE` / `_DATABASE` / `_SCHEMA` env
  vars (kept out of this repo). The heredoc expands them, so escape any `$`
  in the statement itself.
- `$SNOWFLAKE_ROLE` is a confirmed **read-only** role (`SELECT` only) — fine
  for exploration, not for DDL.
- Use the warehouse that is kept started; other warehouses may be suspended.
- Deliberately **not** using a Snowflake MCP server: the community
  (`Snowflake-Labs/mcp`) project is deprecated/unmaintained, and the official
  replacement is a *Snowflake-managed* MCP server requiring `CREATE MCP
  SERVER` DDL (a privilege this role doesn't have) plus OAuth client-side.
  Not worth standing up for ad hoc exploration — curl+PAT covers it.

**Snowflake data-access policy — no exceptions.** The read-only role is a
technical limit, not a permission. **Never look at row-level data without
explicit permission from the human operator.** Without permission, only
metadata and anonymous aggregate statistics are allowed.

Allowed **without** permission:

- Metadata: `SHOW ...`, `DESCRIBE ...` (tables, views, semantic views,
  agents), `GET_DDL(...)`, `INFORMATION_SCHEMA` (column names, types,
  row counts, bytes), grants, `EXPLAIN`.
- Anonymous aggregates that return no individual values: `COUNT(*)`,
  `COUNT(DISTINCT ...)`, `COUNT_IF(...)`, null/empty rates, duplicate-key
  counts, join fan-out (`MAX` of rows per key), orphan counts, and
  `AVG`/`SUM`/`MEDIAN`/`STDDEV`/`MIN`/`MAX` over **numeric or date** columns.
- Checking that a statement compiles or how many rows it would return by
  wrapping it: `SELECT COUNT(*) FROM (<statement>)`.
- Filtering an aggregate by an identifier the operator already supplied
  (e.g. a test persona's `EMPLOYEE_ID` from an eval dataset), as long as
  the output stays an aggregate.

Requires **explicit permission** first:

- Any statement that returns individual rows or column values:
  `SELECT *`, `SELECT <col>`, `LIMIT n` samples, `SEMANTIC_VIEW(...)` row
  output, running verified queries / agent-generated SQL unwrapped,
  `GET`/`LIST` on stages.
- `MIN`/`MAX`/`LISTAGG`/`ARRAY_AGG`/`ANY_VALUE`/`MODE` over text, identifier,
  or name columns — these leak individual values.
- `GROUP BY` that exposes values, except low-cardinality enumeration codes
  that are not about a person (status, type, channel, brand, country) and
  only with counts. Never group by, or return, identifiers, names, emails,
  addresses, phone numbers, free text, or content bodies.
- Looking up a person or account by name (`WHERE name ILIKE ...`) when the
  result reveals anything beyond a count.
- Calling Cortex Agent / Cortex Analyst endpoints in a way that returns data.

How to ask: use `ask_user` (or plain text if unavailable) **before**
running the query. State the exact statement, which columns it returns,
why aggregates are not enough, and the row limit. Permission covers only
that request (or the scope the operator explicitly names) — it does not
carry over to other tables, later tasks, or other sessions. If unsure
whether a query is aggregate-only, treat it as row-level and ask.

With permission: select only the columns needed, use the smallest `LIMIT`
that answers the question, prefer IDs/hashes over names and contact
details, and never write the rows into repo files, commits, PRs, or issues.

**Langfuse** — inspecting traces/observations directly (e.g. verifying
tracing/routing behavior end-to-end) when the Langfuse MCP server is not
permitted by policy:

```bash
# Credentials + CA bundle already live as env vars inside the relevant
# service's running container — read them from there, don't hardcode:
docker exec <container> env | grep -i langfuse
# LANGFUSE_HOST=https://...
# LANGFUSE_PUBLIC_KEY=pk-lf-...
# LANGFUSE_SECRET_KEY=sk-lf-...
# LANGFUSE_CA_BUNDLE=<path inside the container>

# The custom CA bundle only exists inside the image — copy it out once:
docker cp <container>:<LANGFUSE_CA_BUNDLE path> /tmp/langfuse_ca.pem

# Fetch a single trace by id (e.g. from a Langfuse UI screenshot/URL):
curl -s -u "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" \
  --cacert /tmp/langfuse_ca.pem \
  "$LANGFUSE_HOST/api/public/traces/<trace_id>"

# List recent traces:
curl -s -u "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" \
  --cacert /tmp/langfuse_ca.pem \
  "$LANGFUSE_HOST/api/public/traces?limit=5"
```

- Auth is HTTP Basic: public key as username, secret key as password.
- This queries whatever environment the container's `LANGFUSE_HOST` points
  to (e.g. dev) — double-check the host before assuming a trace id applies
  to a specific environment.

**Shared rule for both, no exceptions: never inspect secrets.** Reference
credentials only via env var expansion (`$SNOWFLAKE_PAT`,
`$LANGFUSE_PUBLIC_KEY`, `$LANGFUSE_SECRET_KEY`, ...) inside the command
string itself — never print, echo, `cat`, log, or inline the literal token/key
value in any tool output, terminal transcript, or file. Query results may
also contain business or PII data (rows, traces, user queries, names) — do
not persist saved exports beyond the immediate task; clean up any `/tmp`
copies (response JSON, CA bundles) when done.
