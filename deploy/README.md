# Deploy

## Local development

From the repository root:

```bash
./scripts/setup.sh   # creates .env once (generated secrets)
make up
make logs
make down
```

- **Web UI:** http://localhost:3000
- **API / OpenAPI:** http://localhost:8000/docs

`docker-compose.yml` at the repo root defines: **db** (Postgres 16 + pgvector), **migrate** (Alembic one-shot), **api**, **worker**, **mcp** (not published to the host), and **web**.

Database port binds to `127.0.0.1` only. MCP has no host port mapping.

Production/self-hosted notes will be added in a later milestone.