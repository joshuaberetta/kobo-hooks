# KoboHooks

Webhook proxy for KoboToolbox — polls the project audit log and fans out events to registered webhook endpoints. Supports multiple Kobo server connections, per-project monitoring, per-event-type webhook service registration, and a delivery log dashboard.

## Requirements

- Docker and Docker Compose v2

---

## Development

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

## Production — kobo-hooks.imtools.info

1. **Point DNS** — create an A record for `kobo-hooks.imtools.info` pointing to the server's public IP address.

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

4. **Build and start services:**
   ```bash
   docker compose up -d --build
   ```
   - Backend API: http://localhost:8003
   - Frontend: http://localhost:3001

5. **Create a superuser** (first run only):
   ```bash
   docker compose exec backend python manage.py createsuperuser
   ```

6. **Set up system nginx** — copy the provided config and enable it:
   ```bash
   sudo cp nginx/nginx.conf /etc/nginx/sites-available/kobo-hooks
   sudo ln -s /etc/nginx/sites-available/kobo-hooks /etc/nginx/sites-enabled/kobo-hooks
   sudo nginx -t && sudo systemctl reload nginx
   ```

7. **Obtain a TLS certificate:**
   ```bash
   sudo certbot --nginx -d kobo-hooks.imtools.info
   ```
   Certbot will update the nginx config and set up automatic renewal.

8. Access: **https://kobo-hooks.imtools.info**
