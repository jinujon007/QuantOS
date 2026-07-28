# AlgoTrader dev environment

## Prerequisites
- Docker Desktop
- Node 18+ (web dev server runs on the host)

## Backend (API + worker + Postgres)

```
cp algotrader/infra/.env.example algotrader/infra/.env   # edit password
docker compose -f algotrader/infra/docker-compose.yml --env-file algotrader/infra/.env up --build
```

- API: http://127.0.0.1:8000/api/health
- Postgres: 127.0.0.1:5432 (db/user `algotrader`)
- Worker: idles until the AT-003 job loop lands (see `algotrader/backend/workers/__main__.py`)

## Web

```
cd algotrader/web
npm install
npm run dev
```

## Environment variables

| Var | Default | Meaning |
|-----|---------|---------|
| `POSTGRES_PASSWORD` | (required) | local Postgres password |
| `ALGOTRADER_ENV` | `dev` | `dev` or `demo`; anything else refuses to boot (fail-closed) |
