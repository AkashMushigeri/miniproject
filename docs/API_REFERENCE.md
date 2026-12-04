# ConfiRoute REST API Reference

Interactive Swagger documentation is automatically served by FastAPI at `http://localhost:8000/docs`.

## 1. Role-Based Access Matrix

| Endpoint | Public | USER | REVIEWER | ADMIN | Notes |
| --- | :---: | :---: | :---: | :---: | --- |
| `POST /api/auth/register` | Yes | - | - | - | Always creates `USER` role |
| `POST /api/auth/login` | Yes | Yes | Yes | Yes | Issues JWT access token |
| `POST /api/auth/logout` | - | Yes | Yes | Yes | Revokes JWT server-side |
| `GET /api/auth/me` | - | Yes | Yes | Yes | Returns current user profile |
| `POST /api/ask` | - | Yes | Yes | Yes | Runs ML inference & routing |
| `GET /api/cases` | - | Own only | All | All | Cross-user isolation enforced |
| `GET /api/cases/{id}` | - | Own only | Any | Any | Returns `403` for other users' cases |
| `GET /api/history` | - | Own only | Own only | Own only | Personal query history |
| `GET /api/review/queue` | - | `403` | Yes | Yes | Escalated & high-risk cases |
| `POST /api/review/{id}` | - | `403` | Yes | Yes | Approve, edit (note req.), reject (note req.) |
| `POST /api/compare` | - | Yes | Yes | Yes | Hides unsafe baseline drafts for `USER` |
| `GET /api/dashboard/summary` | - | Personal | Global | Global | Live SQLite statistics |
| `GET /api/dashboard/analytics` | - | Personal | Global | Global | Bins, subjects, trend, decisions |
| `GET /api/dashboard/export` | - | Own CSV | Global CSV | Global CSV | Formula-injection sanitized |
| `GET /api/model/info` | - | Yes | Yes | Yes | Artifact metadata & dataset stats |
| `GET /api/model/metrics` | - | Yes | Yes | Yes | Held-out evaluation results |
| `GET /api/settings` | - | Yes | Yes | Yes | Active thresholds & alert limits |
| `PATCH /api/settings` | - | `403` | `403` | Yes | Updates routing thresholds |
| `GET /api/admin/users` | - | `403` | `403` | Yes | Lists registered accounts |
| `PATCH /api/admin/users/{id}/role` | - | `403` | `403` | Yes | Assigns `USER`/`REVIEWER`/`ADMIN` |
| `GET /api/health` | Yes | Yes | Yes | Yes | Liveness probe |
| `GET /api/ready` | Yes | Yes | Yes | Yes | DB + ML artifact readiness (`503` if missing) |
