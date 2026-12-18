#!/usr/bin/env bash
# Creates the Neo4j user of the MCP server (#12), or sets its password if it exists.
# Safe to run on every start.
#
# Neo4j Community Edition has no roles: every user may write. Read-only access is
# enforced by the MCP server, which only runs read transactions (execute_read with
# READ_ACCESS); Neo4j rejects writes in them with Neo.ClientError.Statement.AccessMode.
# The own user keeps the admin password out of the MCP server.
set -euo pipefail

MCP_USER="${MCP_NEO4J_USER:-mcp}"
MCP_PASSWORD="${MCP_NEO4J_PASSWORD-mcp-password}"
CS=(cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "${NEO4J_USER:-neo4j}" -p "${NEO4J_PASSWORD:-password}" -d system)

fail() {
  echo "FEHLER: $*" >&2
  exit 1
}

# Both values go into Cypher; user management commands take no parameters for the name.
[[ $MCP_USER =~ ^[A-Za-z][A-Za-z0-9_]*$ ]] || fail "Ungültiger MCP_NEO4J_USER '$MCP_USER'."
[ -n "$MCP_PASSWORD" ] || fail "MCP_NEO4J_PASSWORD ist leer."
[[ $MCP_PASSWORD != *"'"* && $MCP_PASSWORD != *\\* ]] || fail "MCP_NEO4J_PASSWORD darf kein ' und kein \\ enthalten."

# The password is set only if it changed: ALTER USER rejects an unchanged password.
can_login() {
  cypher-shell -a "${NEO4J_URI:-neo4j://neo4j:7687}" -u "$MCP_USER" -p "$MCP_PASSWORD" "RETURN 1" >/dev/null 2>&1
}

"${CS[@]}" "CREATE USER $MCP_USER IF NOT EXISTS SET PLAINTEXT PASSWORD '$MCP_PASSWORD' CHANGE NOT REQUIRED" \
  || fail "Benutzer $MCP_USER konnte nicht angelegt werden."
if ! can_login; then
  "${CS[@]}" "ALTER USER $MCP_USER SET PLAINTEXT PASSWORD '$MCP_PASSWORD' CHANGE NOT REQUIRED" \
    || fail "Passwort von $MCP_USER konnte nicht gesetzt werden."
  can_login || fail "Anmeldung als $MCP_USER schlägt fehl."
fi
echo "Benutzer $MCP_USER für den MCP-Server ist eingerichtet."
