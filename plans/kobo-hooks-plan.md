# KoboHooks — Build Plan

## Overview

KoboHooks is a webhook proxy service that extends KoboToolbox's native REST service
(submission-only) by polling the Kobo project audit log and fanning out events to
registered webhook URLs. It supports multiple Kobo connections per user, per-project
monitoring, and per-event-type webhook service registration with a delivery log and
dashboard for situational awareness during deployments.

---

## Repository Structure

```
kobo-hooks/
├── backend/
│   ├── config/
│   │   ├── settings/
│   │   │   ├── base.py
│   │   │   ├── development.py
│   │   │   └── production.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   ├── accounts/             # KoboConnection model + CRUD
│   ├── projects/             # MonitoredProject model + CRUD
│   ├── services/             # WebhookService + DeliveryLog models
│   ├── poller/               # APScheduler polling engine
│   ├── manage.py
│   ├── requirements.txt
    ├── Dockerfile
    └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/              # Axios client + typed React Query hooks
│   │   ├── components/       # Shared UI components
│   │   ├── pages/            # Route-level page components
│   │   ├── router/           # React Router config + AuthGuard
│   │   ├── store/            # Zustand auth store
│   │   ├── types/            # Shared TypeScript interfaces
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── nginx.conf
│   └── Dockerfile
├── Caddyfile
├── docker-compose.yml
├── docker-compose.dev.yml
└── plans/
    └── kobo-hooks-plan.md
```

---

## Technology Decisions

| Concern            | Choice                          | Rationale                              |
|--------------------|---------------------------------|----------------------------------------|
| Backend            | Django 5.x + DRF                | ORM, admin, auth, serializers          |
| Background jobs    | django-apscheduler              | Single process, no Redis dependency    |
| API auth           | djangorestframework-simplejwt   | SPA-friendly, stateless                |
| Encryption         | django-encrypted-model-fields   | API keys encrypted at rest             |
| Frontend           | React 18 + TypeScript           | Type safety, ecosystem                 |
| Build tool         | Vite                            | Fast dev server, simple config         |
| Package manager    | pnpm                            | Fast, strict, monorepo-friendly        |
| Component library  | Mantine v7                      | Data-heavy UI, good TypeScript support |
| Routing            | React Router v6                 | Nested routes, auth guard pattern      |
| HTTP client        | Axios + TanStack React Query    | Caching, loading states, mutations     |
| Global state       | Zustand                         | Lightweight auth token store           |
| Containers         | Docker + docker-compose         | Portable single-VPS deployment         |

---

## Kobo Audit Log API — Reference

### Endpoint

```
GET {base_url}/api/v2/assets/{asset_uid}/history/
```

### Pagination

Offset-based. Parameters: `limit` (page size), `offset` (integer).

```
https://kf.kobotoolbox.org/api/v2/assets/{uid}/history/?limit=100&offset=0
```

Response envelope:
```json
{
  "count": 54,
  "next": "...?limit=100&offset=100",
  "previous": null,
  "results": [ ... ]
}
```

Results are returned **newest-first**. The poller must collect all new pages before
processing, then process entries in **oldest-first order** to maintain correct event
sequencing.

### Filtering

The `q` parameter supports action filtering:
```
?q=NOT+action%3A%27add-submission%27
```

### Log Entry Shape

```json
{
  "user": "https://{server}/api/v2/users/{username}/",
  "user_uid": "uFshWE8NYNmztjAVoDkKWz",
  "username": "bob_kobo",
  "action": "redeploy",
  "metadata": { ... },
  "date_created": "2026-04-11T19:34:25Z"
}
```

`metadata` shape varies by action — pass through wholesale, do not flatten.

Notable metadata structures:
- `modify-submission` (content edit) — includes `submission.root_uuid`, `submission.submitted_by`
- `modify-submission` (validation status update) — includes `submission.root_uuid`, `submission.submitted_by`, and **`submission.status`** (e.g. `"Approved"`, `"Not Approved"`, `"On Hold"`). Presence of `submission.status` is the distinguishing signal used to derive the synthetic `modify-submission-validation` action (see Synthetic Actions below).
- `modify-user-permissions` — includes `permissions.added[]`, `permissions.removed[]`, `permissions.username`
- `register-service` / `delete-service` — includes `hook.uid`, `hook.endpoint`, `hook.active`
- All actions — includes `source`, `asset_uid`, `ip_address`, `log_subtype`, `project_owner`

### Available Actions

Native Kobo actions (returned directly in log entries):
```
add-submission
allow-anonymous-submissions
delete-service
deploy
modify-submission
modify-user-permissions
redeploy
register-service
update-content
```

### Synthetic Actions

KoboHooks derives additional action types by inspecting `metadata` on native events.
These are never returned by the Kobo API directly — they are produced by the poller.

| Synthetic action                  | Derived from        | Condition                                          |
|-----------------------------------|---------------------|----------------------------------------------------|
| `modify-submission-validation`    | `modify-submission` | `metadata.submission.status` is present and non-null |

When a `modify-submission` entry is encountered and the condition is met, the poller
matches webhook services registered for **both** `modify-submission` and
`modify-submission-validation`. Each match is delivered independently:
- A `modify-submission` service receives the event with `kobohooks_event: "modify-submission"`
- A `modify-submission-validation` service receives the same entry with `kobohooks_event: "modify-submission-validation"`

The `kobo_event_id` (idempotency hash) always uses the original `action` from the log
entry, regardless of which effective action triggered delivery.

### Volume Consideration

`add-submission` will be significantly higher volume than all other actions combined.
The poller filters it out at the API level by default using the `q` parameter unless
a `WebhookService` is explicitly registered for that action on the project.

---

## Backend

### 1. Django Project Setup

**Settings structure:** `base.py` / `development.py` / `production.py`, selected via
`DJANGO_SETTINGS_MODULE` env var.

**Key configuration:**
- CORS via `django-cors-headers`: allow `localhost:5173` in dev, production origin in prod
- `ENCRYPTION_KEY` env var for `django-encrypted-model-fields`
- JWT: access token 60 min, refresh token 7 days
- No user registration endpoint — accounts created via `createsuperuser` or Django admin only

**`requirements.txt`:**
```
django>=5.0
djangorestframework
djangorestframework-simplejwt
django-cors-headers
django-encrypted-model-fields
django-apscheduler
requests
python-dotenv
psycopg2-binary
dj-database-url
gunicorn
```

---

### 2. App: `accounts`

Manages Kobo server connections per Django user. One user may have multiple connections
across different servers or accounts.

**Model: `KoboConnection`**

```python
class KoboConnection(models.Model):
    SERVER_CHOICES = [
        ('global', 'Global (kf.kobotoolbox.org)'),
        ('eu', 'EU (eu.kobotoolbox.org)'),
        ('custom', 'Custom'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='kobo_connections'
    )
    label = models.CharField(max_length=100)
    server = models.CharField(max_length=10, choices=SERVER_CHOICES)
    custom_url = models.URLField(blank=True)
    api_key = EncryptedCharField(max_length=512)   # write-only, never returned in responses
    validated = models.BooleanField(default=False)
    validated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [['user', 'label']]

    @property
    def base_url(self):
        return {
            'global': 'https://kf.kobotoolbox.org',
            'eu': 'https://eu.kobotoolbox.org',
        }.get(self.server) or self.custom_url
```

**Endpoints:**

| Method | URL                                | Description                                      |
|--------|------------------------------------|--------------------------------------------------|
| GET    | `/api/connections/`                | List user's connections                          |
| POST   | `/api/connections/`                | Create connection                                |
| GET    | `/api/connections/:id/`            | Retrieve                                         |
| PATCH  | `/api/connections/:id/`            | Update label, server, api_key                    |
| DELETE | `/api/connections/:id/`            | Delete                                           |
| POST   | `/api/connections/:id/validate/`   | Test key against Kobo, update validated flag     |

`validate/` calls `{base_url}/api/v2/assets/?format=json&limit=1` with the stored key.
On success: `validated=True`, `validated_at=now()`. On failure: `validated=False`,
return error detail.

**Serializer rules:**
- `api_key` is write-only — excluded from all GET serializer output
- `base_url` is a read-only computed field
- Return `validated`, `validated_at`, `label`, `server`, `created_at`

---

### 3. App: `projects`

**Model: `MonitoredProject`**

```python
class MonitoredProject(models.Model):
    connection = models.ForeignKey(
        'accounts.KoboConnection',
        on_delete=models.CASCADE,
        related_name='monitored_projects'
    )
    kobo_uid = models.CharField(max_length=100)
    name = models.CharField(max_length=255)           # cached from Kobo at time of adding
    poll_interval_seconds = models.IntegerField(default=60)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_polled_at = models.DateTimeField(null=True, blank=True)
    # Timestamp of the most recently processed log entry.
    # NULL means first poll — fetch most recent page only and set cursor,
    # do not dispatch events (avoids replaying historical events on first run).
    last_cursor_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [['connection', 'kobo_uid']]
```

**Cursor strategy:** store `last_cursor_date` as the `date_created` of the most recently
processed log entry. On each poll, fetch entries where `date_created > last_cursor_date`.
Since offset pagination is time-ordered, walk pages until `date_created <= last_cursor_date`
or no `next` page. Advance cursor only after full batch is processed.

**First-run behaviour:** when `last_cursor_date` is NULL, fetch the first page, record
the most recent `date_created` as the cursor, and do not dispatch any events. This
prevents replaying the entire project history on first activation.

**Endpoints:**

| Method | URL                                           | Description                              |
|--------|-----------------------------------------------|------------------------------------------|
| GET    | `/api/connections/:id/available-projects/`    | Proxy live list from Kobo API            |
| GET    | `/api/connections/:id/projects/`              | List monitored projects                  |
| POST   | `/api/connections/:id/projects/`              | Add project to monitoring                |
| PATCH  | `/api/projects/:id/`                          | Update poll interval, active flag        |
| DELETE | `/api/projects/:id/`                          | Remove from monitoring                   |

`available-projects/` proxies to `{base_url}/api/v2/assets/?asset_type=survey&limit=200`,
returns lightweight list: `uid`, `name`, `deployment_status`, `date_modified`.

---

### 4. App: `services`

**Model: `WebhookService`**

```python
class WebhookService(models.Model):
    project = models.ForeignKey(
        'projects.MonitoredProject',
        on_delete=models.CASCADE,
        related_name='services'
    )
    label = models.CharField(max_length=100)
    action = models.CharField(max_length=50)   # must match a known Kobo action string
    target_url = models.URLField()
    # Encrypted JSON object of arbitrary key-value header pairs
    custom_headers = EncryptedTextField(blank=True, default='{}')
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
```

Multiple `WebhookService` records for the same `project` + `action` combination are
fully supported and intentional.

**Model: `DeliveryLog`**

```python
class DeliveryLog(models.Model):
    STATUS_CHOICES = [
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    service = models.ForeignKey(
        WebhookService,
        on_delete=models.CASCADE,
        related_name='delivery_logs'
    )
    # Idempotency key: SHA256 hash of (asset_uid + action + username + date_created)
    # Used to skip re-delivery if the same log entry is seen again due to cursor overlap.
    kobo_event_id = models.CharField(max_length=64, db_index=True)
    action = models.CharField(max_length=50)
    payload = models.JSONField()               # full normalised payload as sent
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    response_code = models.IntegerField(null=True, blank=True)
    response_body = models.TextField(blank=True)
    attempted_at = models.DateTimeField(auto_now_add=True)
    duration_ms = models.IntegerField(null=True, blank=True)

    class Meta:
        # Prevent duplicate delivery of the same Kobo log entry to the same service
        unique_together = [['service', 'kobo_event_id']]
```

**Endpoints:**

| Method | URL                          | Description                                      |
|--------|------------------------------|--------------------------------------------------|
| GET    | `/api/projects/:id/services/`| List services for a project                      |
| POST   | `/api/projects/:id/services/`| Register new webhook service                     |
| GET    | `/api/services/:id/`         | Retrieve service detail                          |
| PATCH  | `/api/services/:id/`         | Update service                                   |
| DELETE | `/api/services/:id/`         | Delete service                                   |
| GET    | `/api/services/:id/logs/`    | Delivery logs for this service                   |
| GET    | `/api/logs/`                 | All logs for current user (filterable)           |

**Log filter parameters:** `action`, `status`, `service_id`, `project_id`,
`date_from`, `date_to`, `limit` (default 50, max 200), `offset` (default 0).

**Dashboard summary endpoint:**

| Method | URL                              | Description                                  |
|--------|----------------------------------|----------------------------------------------|
| GET    | `/api/projects/:id/summary/`     | Event counts, delivery health, recent events |
| GET    | `/api/dashboard/`                | Aggregated summary across all user projects  |

`summary/` response shape:
```json
{
  "project_uid": "aKztqDwZAf6NghK3vKUTDr",
  "project_name": "My Assessment",
  "last_polled_at": "2026-04-22T10:30:00Z",
  "last_cursor_date": "2026-04-22T10:28:11Z",
  "poller_active": true,
  "event_counts_24h": {
    "add-submission": 142,
    "modify-submission": 7,
    "redeploy": 1
  },
  "delivery_health": {
    "success": 38,
    "failed": 2
  },
  "recent_events": [ ... ]   // last 10 DeliveryLog entries
}
```

---

### 5. App: `poller`

Uses `django-apscheduler`. The `start_scheduler` management command is run at container
startup alongside the Django/Gunicorn process.

#### Poll Cycle (per `MonitoredProject`)

```
poll_project(project_id):

1.  Load MonitoredProject, KoboConnection
2.  Build query URL:
      {base_url}/api/v2/assets/{uid}/history/?limit=100
      Append q=NOT+action%3A%27add-submission%27 UNLESS any active WebhookService
      on this project has action == 'add-submission'
3.  Paginate — collect ALL new entries since last_cursor_date:
      - Fetch page
      - If last_cursor_date is NULL (first run): stop after the first page
      - For each result: if date_created <= last_cursor_date → stop pagination
      - If next page exists AND all results on this page are newer → fetch next page
      - Accumulate results across pages
4.  Reverse accumulated results (now oldest-first)
5.  FIRST RUN (last_cursor_date is NULL):
      - Set last_cursor_date = date_created of last result (most recent, i.e. results[-1])
      - Set last_polled_at = now()
      - Save. Do not dispatch. Return.
6.  For each log entry (oldest-first):
      a. Compute kobo_event_id = SHA256(asset_uid + action + username + date_created)
      b. Build effective_actions list:
           - Start with [entry.action]
           - If entry.action == 'modify-submission' AND
             metadata.submission.status is present and non-null:
               → append 'modify-submission-validation'
      c. For each effective_action in effective_actions:
           - Find active WebhookService records where action == effective_action
           - For each matched service:
               - Check DeliveryLog for existing record with this (service, kobo_event_id)
               - If exists: skip (idempotency guard)
               - Build normalised payload with kobohooks_event = effective_action
               - POST to target_url with custom_headers, timeout=10s
               - Record DeliveryLog (success or failed, response_code, response_body,
                 duration_ms)
7.  Update last_cursor_date = date_created of last (most recent) processed entry
8.  Update last_polled_at = now()
9.  Save MonitoredProject
```

#### Normalised Payload (POSTed to target URLs)

```json
{
  "kobohooks_event": "modify-submission",
  "project_uid": "aKztqDwZAf6NghK3vKUTDr",
  "project_name": "My Assessment Form",
  "kobo_server": "https://kf.kobotoolbox.org",
  "polled_at": "2026-04-22T10:30:00Z",
  "original_log_entry": {
    "user": "https://kf.kobotoolbox.org/api/v2/users/wfp_logie/",
    "user_uid": "unUMDvYPqKQnx7T83HP9Hr",
    "username": "wfp_logie",
    "action": "modify-submission",
    "metadata": {
      "source": "No information available",
      "asset_uid": "aKztqDwZAf6NghK3vKUTDr",
      "ip_address": "172.70.43.203",
      "submission": {
        "root_uuid": "4ed97bd7-3c67-43d6-8b92-f626318ca580",
        "submitted_by": "AnonymousUser"
      },
      "log_subtype": "project",
      "project_owner": "bob_kobo"
    },
    "date_created": "2026-04-11T12:45:10Z"
  }
}
```

`metadata` is always passed through wholesale. No flattening.

#### Scheduler Management

- On `start_scheduler`: load all `MonitoredProject` where `active=True`, register one
  APScheduler interval job per project using `poll_interval_seconds`
- On project created or `active` set to `True` via API: register job dynamically
- On project `active` set to `False` or deleted via API: remove job dynamically
- Job IDs follow the pattern `poll_project_{project_id}` for reliable lookup

#### Error Handling

- Network errors or timeouts on Kobo API fetch: log warning, skip cycle, try next poll
- Network errors on webhook delivery: record as `failed` in `DeliveryLog`, continue
  processing remaining entries — one failed delivery does not abort the batch
- Never raise unhandled exceptions in the scheduler — always catch, log, continue

---

### 6. Auth Endpoints (JWT)

| Method | URL                        | Description                        |
|--------|----------------------------|------------------------------------|
| POST   | `/api/auth/token/`         | Obtain access + refresh tokens     |
| POST   | `/api/auth/token/refresh/` | Refresh access token               |
| POST   | `/api/auth/token/verify/`  | Verify token validity              |
| GET    | `/api/auth/me/`            | Current user (username, email)     |

---

## Frontend

### Setup

```bash
pnpm create vite frontend --template react-ts
cd frontend
pnpm add @mantine/core @mantine/hooks @mantine/notifications @mantine/dates \
         @mantine/charts @mantine/form
pnpm add @tanstack/react-query axios react-router-dom zustand dayjs
pnpm add -D @types/react @types/react-dom
```

---

### Route Structure

```tsx
<Routes>
  <Route path="/login" element={<LoginPage />} />

  <Route element={<AuthGuard />}>
    <Route element={<AppLayout />}>  {/* custom layout component — wraps Mantine AppShell */}

      <Route path="/" element={<DashboardPage />} />

      <Route path="/connections" element={<ConnectionsPage />} />
      <Route path="/connections/new" element={<NewConnectionPage />} />
      <Route path="/connections/:connectionId" element={<ConnectionDetailPage />} />
      <Route path="/connections/:connectionId/projects" element={<ProjectsPage />} />

      <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
      <Route path="/projects/:projectId/services" element={<ServicesPage />} />

      <Route path="/logs" element={<LogsPage />} />
      <Route path="/services/:serviceId/logs" element={<ServiceLogsPage />} />

    </Route>
  </Route>
</Routes>
```

`AuthGuard`: reads Zustand store for valid access token, redirects to `/login` if absent.
Token refresh handled by Axios 401 response interceptor. No Django middleware involved.

No-connection prompt: `DashboardPage` checks for at least one validated connection.
If none exist, renders a Mantine `Alert` with CTA link to `/connections/new`.
UI-level only.

---

### State & Data Fetching

**Zustand (`store/auth.ts`):**
```ts
interface AuthStore {
  accessToken: string | null
  refreshToken: string | null
  setTokens: (access: string, refresh: string) => void
  clearTokens: () => void
}
```
Tokens persisted to `localStorage`.

**Axios (`api/client.ts`):**
- Base URL from `VITE_API_BASE_URL` env var
- Request interceptor: attach `Authorization: Bearer {accessToken}`
- Response interceptor: on 401 attempt token refresh; on failure clear store and
  redirect to `/login`

**React Query hooks (typed, in `api/` directory):**
```ts
// Auth
useCurrentUser()

// Connections
useConnections()
useConnection(id)
useCreateConnection()
useUpdateConnection(id)
useDeleteConnection(id)
useValidateConnection(id)

// Projects
useAvailableProjects(connectionId)
useMonitoredProjects(connectionId)
useAddProject(connectionId)
useUpdateProject(id)
useDeleteProject(id)
useProjectSummary(id)

// Services
useServices(projectId)
useCreateService(projectId)
useUpdateService(id)
useDeleteService(id)

// Logs
useLogs(filters)
useServiceLogs(serviceId)

// Dashboard
useDashboard()
```

---

### Page Summaries

**LoginPage**
Mantine `TextInput` + `PasswordInput`. On submit calls `/api/auth/token/`, stores
tokens, redirects to `/`.

**DashboardPage**
Aggregated view across all projects. Cards per project showing: last polled timestamp,
poller status indicator (active/inactive, time since last poll), event counts in last
24h as a small bar chart using `@mantine/charts`, delivery success/failure rate.
No connections → `Alert` with CTA to `/connections/new`.

**ConnectionsPage**
Mantine `Table` listing connections: label, server, validated badge, last validated
date, action buttons (edit, delete, revalidate). Button to `/connections/new`.

**NewConnectionPage / ConnectionDetailPage**
Fields: label (`TextInput`), server (`SegmentedControl`: Global / EU / Custom),
custom URL field (shown conditionally), API key (`PasswordInput`).
"Test & Save" button calls validate endpoint, shows Mantine notification on
success/failure, redirects to connections list on success.

**ProjectsPage**
Dual-panel layout. Left: "Available Projects" fetched live from Kobo, searchable,
each row has "Add to Monitoring" button. Right: "Monitored Projects" with per-project
`NumberInput` for poll interval and `Switch` for active toggle. Adding a project
triggers immediate scheduler job registration.

**ProjectDetailPage**
Header: project name, connection label, kobo UID, poller status, last polled time,
last cursor date. Event timeline chart (event counts over last 24h, grouped by action
type). Recent events table (last 20 `DeliveryLog` entries). Link to services page.

**ServicesPage**
Services listed grouped by action type using Mantine `Accordion` or `Tabs`. Each
service shows: label, target URL, active badge, created date, delivery success rate,
action buttons. "Add Service" opens `Modal` with: label (`TextInput`), action
(`Select` using known action list below), target URL (`TextInput`), custom headers
(dynamic key-value pair builder). Multiple services per action fully supported.

Known actions for the `Select`. Native Kobo actions:
```
add-submission
allow-anonymous-submissions
delete-service
deploy
modify-submission
modify-user-permissions
redeploy
register-service
update-content
```
Synthetic KoboHooks actions (shown in Select with a distinguishing label/badge):
```
modify-submission-validation
```

**LogsPage**
Filterable `Table`: connection select, project select, service select, action select,
status select, date range picker. Expandable rows (or drawer) showing full JSON
payload and response body. Polling interval auto-refresh optional.

**ServiceLogsPage**
Same as LogsPage scoped to a single service. Accessible from service row action button.

---

## Docker Setup

**`docker-compose.yml` (production):**
```yaml
services:
  backend:
    build: ./backend
    env_file: .env
    volumes:
      - sqlite_data:/app/db
    expose:
      - "8000"
    command: >
      sh -c "python manage.py migrate &&
             python manage.py start_scheduler &
             gunicorn config.wsgi:application --bind 0.0.0.0:8000"

  frontend:
    build: ./frontend
    expose:
      - "80"

  caddy:
    image: caddy:2-alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      - backend
      - frontend

volumes:
  sqlite_data:
  caddy_data:
  caddy_config:
```

> **Note:** `start_scheduler &` is backgrounded within a single-shell entrypoint.
> Docker restarts the full container on failure, which also restarts the scheduler.
> If stronger process isolation is needed, split the scheduler into a separate compose
> service sharing the same `sqlite_data` volume.

**`docker-compose.dev.yml`:**
```yaml
services:
  backend:
    command: python manage.py runserver 0.0.0.0:8000
    volumes:
      - ./backend:/app

  frontend:
    command: pnpm dev --host
    volumes:
      - ./frontend:/app
    ports:
      - "5173:5173"
```

SQLite persisted via named volume. Switch to Postgres later by updating `DATABASE_URL`.

**`backend/Dockerfile`:**
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
```

**`frontend/Dockerfile`:**
```dockerfile
FROM node:20-slim AS builder
RUN corepack enable && corepack prepare pnpm@latest --activate
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
```

**`frontend/nginx.conf`:**
```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

**`Caddyfile`:**
```
kobo-hooks.imtools.info {
    handle /api/* {
        reverse_proxy backend:8000
    }
    handle /admin/* {
        reverse_proxy backend:8000
    }
    handle {
        reverse_proxy frontend:80
    }
}
```

---

## Environment Variables

**`backend/.env.example`:**
```
DJANGO_SETTINGS_MODULE=config.settings.development
SECRET_KEY=change-me
# Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
ENCRYPTION_KEY=
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173
DATABASE_URL=sqlite:///db/kobohooks.db
```

**`frontend/.env.example`:**
```
VITE_API_BASE_URL=http://localhost:8000
```

---

## README Spec

Contents of the repository root `README.md`:

---

### KoboHooks

Webhook proxy for KoboToolbox — polls the project audit log and fans out events to
registered webhook endpoints. Supports multiple Kobo server connections, per-project
monitoring, per-event-type webhook service registration, and a delivery log dashboard.

#### Requirements

- Docker and Docker Compose v2

---

#### Development

1. **Clone and copy env files:**
   ```bash
   cp backend/.env.example backend/.env
   cp frontend/.env.example frontend/.env
   ```

2. **Generate an encryption key** and set `ENCRYPTION_KEY` in `backend/.env`:
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. **Generate a secret key** and set `SECRET_KEY` in `backend/.env`:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```

4. **Start services:**
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.dev.yml up
   ```
   - Frontend: http://localhost:5173
   - Backend API: http://localhost:8000
   - Django admin: http://localhost:8000/admin/

5. **Create a superuser** (first run only):
   ```bash
   docker compose exec backend python manage.py createsuperuser
   ```

---

#### Production — kobo-hooks.imtools.info

1. **Point DNS** — create an A record for `kobo-hooks.imtools.info` pointing to the
   server's public IP address.

2. **Copy and configure the backend env file:**
   ```bash
   cp backend/.env.example backend/.env
   ```
   Edit `backend/.env`:
   ```
   DJANGO_SETTINGS_MODULE=config.settings.production
   SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_urlsafe(50))">
   ENCRYPTION_KEY=<generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
   ALLOWED_HOSTS=kobo-hooks.imtools.info
   CORS_ALLOWED_ORIGINS=https://kobo-hooks.imtools.info
   DATABASE_URL=sqlite:///db/kobohooks.db
   ```

3. **Create the frontend production env file** (`frontend/.env`):
   ```
   VITE_API_BASE_URL=https://kobo-hooks.imtools.info
   ```

4. **Build and start services** (Caddy handles TLS automatically via Let's Encrypt):
   ```bash
   docker compose up -d --build
   ```

5. **Create a superuser** (first run only):
   ```bash
   docker compose exec backend python manage.py createsuperuser
   ```

6. Access: **https://kobo-hooks.imtools.info**

---

## Build Order

1. **Backend scaffolding** — Django project, split settings, CORS, JWT endpoints,
   `/api/auth/me/`
2. **`accounts` app** — `KoboConnection` model with encrypted key, CRUD, validate action
3. **`projects` app** — `MonitoredProject` model with cursor field, available-projects
   proxy, CRUD
4. **`services` app** — `WebhookService` + `DeliveryLog` models, CRUD, log + summary
   endpoints
5. **`poller` app** — APScheduler setup, paginated poll loop, idempotent delivery engine,
   `start_scheduler` management command
6. **Frontend scaffolding** — Vite, Mantine provider, React Query client, Zustand store,
   Router skeleton, AppShell layout
7. **Auth flow** — LoginPage, JWT store, Axios interceptors, AuthGuard
8. **Connections UI** — ConnectionsPage, NewConnectionPage, ConnectionDetailPage
9. **Projects UI** — ProjectsPage dual-panel layout
10. **Services UI** — ServicesPage grouped by action, add/edit modal
11. **Dashboard + Project Detail UI** — summary cards, event timeline charts,
    recent events table
12. **Logs UI** — LogsPage, ServiceLogsPage, filters, expandable rows
13. **Docker** — Dockerfiles, `nginx.conf`, `Caddyfile`, compose files
14. **README** — dev and production setup instructions (per README Spec section above)

---

## Future Improvements (Parked)

The following are explicitly out of scope for MVP but should be designed to slot in
without breaking changes to the core pipeline.

### AI-Assisted Analysis

- Periodic windowed analysis job (e.g. every 2 hours) running alongside the poll jobs
- Fetches a window of `DeliveryLog` entries per project and sends to an AI provider
- Model-agnostic provider abstraction: `OpenAIProvider`, `AnthropicProvider`,
  `CustomProvider` (any OpenAI-compatible endpoint)
- Provider config stored per project: API key (encrypted), model name, endpoint URL,
  analysis window duration
- Analysis results stored in a new `AnalysisLog` model

**Open questions for AI implementation:**
- Rolling window from last analysis run, or fixed lookback (e.g. always last 2h)?
- Store all analysis runs or only flagged ones?
- What system prompt produces reliable anomaly detection for humanitarian data contexts?

### Alert Webhook Services

- New `WebhookService` type: `alert` (alongside existing `webhook`)
- Registered at project level against an alert condition, not a specific action type
- Fires with full log entry payload when AI analysis or rule engine flags an anomaly
- Payload includes AI natural language summary alongside raw log entries

**Open questions for alert implementation:**
- Rule-based thresholds vs. AI-flagged vs. both?
- Should alert services share the same `DeliveryLog` table or have a separate log?
- Should alerts have retry logic, unlike standard webhook delivery?

### Sharing & Multi-User Dashboard

- Project-level read access for non-owner users (share a project dashboard)
- Public read-only dashboard view (token-scoped, no auth required)
- Per-project collection window concept: mark a project as "actively collecting"
  to scope alert sensitivity and dashboard highlighting

### Operational

- Retry logic for failed webhook deliveries (configurable max retries,
  exponential backoff)
- Configurable `DeliveryLog` retention/pruning policy
- Postgres support as a first-class alternative to SQLite
- Email notification on sustained delivery failures
