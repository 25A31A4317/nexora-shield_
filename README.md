# NEXORA — Student Recruitment Scam Protection Platform

NEXORA is an AI-powered full-stack web application and Progressive Web App (PWA) designed to protect students from fake internships, fraudulent job offers, upfront registration/training/security fees, credential/OTP phishing, and impersonated recruiters.

## Architecture

- **Frontend**: React, Vite, JavaScript, Tailwind CSS, React Router, Axios, PWA (`manifest.webmanifest`, `sw.js`, `offline.html`), complete English + Telugu (`en` / `te`) i18n, and Browser Text-to-Speech (`te-IN` / `en`).
- **Backend**: Python FastAPI, SQLAlchemy, Pydantic, SQLite, JWT + `bcrypt` authentication, Fernet-encrypted Google OAuth 2.0 Gmail API integration (`gmail.readonly`), Google Cloud Pub/Sub webhook + periodic fallback synchronization, PDF/TXT/CSV attachment text extraction, modular contextual AI risk analyzer, DNS/HTTPS company verification, SMTP guardian invitations (including secure resend), and role-protected admin endpoints.

## Project Structure

```text
FakeOffer_Shield/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── dependencies.py
│   │   ├── schemas.py
│   │   ├── models/models.py
│   │   ├── routers/ (auth, profile, gmail, alerts, guardian, admin)
│   │   └── services/ (security, email_service, company_verifier, ai_analyzer, gmail_service)
│   ├── tests/test_nexora.py
│   └── requirements.txt
└── frontend/
    ├── public/ (manifest.webmanifest, offline.html, sw.js, icons/)
    ├── src/
    │   ├── components/ (Layout, VoiceExplanationControls)
    │   ├── context/ (AuthContext, LanguageContext)
    │   ├── i18n/translations.js
    │   ├── pages/ (Register, Login, ForgotPassword, ResetPassword, StudentProfile, Dashboard, ConnectProtect, AlertsSafety, GuardianAccept, Admin)
    │   └── services/ (api.js, voiceService.js)
    └── package.json
```

---

## Local Setup & Environment Variables (Windows)

### 1. Create `backend\.env`

```powershell
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield"
Copy-Item .env.example backend\.env
```

Never commit `backend\.env` or `.db` files to Git (both are excluded in `.gitignore`).

### 2. Security Keys (Required)

Generate strong local keys in `backend\.env`:
- `SECRET_KEY`: 32+ character random secret for JWT signing and OAuth state HMAC signatures.
- `TOKEN_ENCRYPTION_KEY`: Valid 44-character Fernet key for encrypting stored Gmail OAuth access/refresh tokens.

You can generate both locally without printing secrets into logs:
```powershell
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield\backend"
.\.venv\Scripts\python.exe -c "import secrets; from cryptography.fernet import Fernet; print('Generate keys in .env manually or update .env safely')"
```
> Note: Changing `SECRET_KEY` invalidates active JWT login sessions (existing database accounts remain intact and users simply log in again).

### 3. Google OAuth 2.0 & Gmail Automatic Scanning

Until Google OAuth credentials are set, **Connect & Protect** displays **Setup Required**.

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create/select a project.
2. Enable the **Gmail API** (**APIs & Services → Library → Gmail API → Enable**).
3. Configure **OAuth Consent Screen**:
   - Choose **External** (or Internal for Google Workspace).
   - Add scope: `https://www.googleapis.com/auth/gmail.readonly`.
   - If the app is in **Testing** mode, add your Gmail address under **Test users**.
4. Create **OAuth Client ID** (**APIs & Services → Credentials → Create Credentials → OAuth client ID → Web application**):
   - Authorized JavaScript origins: `http://localhost:5173`, `http://127.0.0.1:5173`
   - Authorized redirect URI: `http://localhost:8000/api/gmail/callback`
5. Set in `backend\.env`:
   - `GOOGLE_CLIENT_ID=<your-client-id>`
   - `GOOGLE_CLIENT_SECRET=<your-client-secret>`
   - `GOOGLE_REDIRECT_URI=http://localhost:8000/api/gmail/callback`

#### Optional Real-Time Gmail Push (Google Cloud Pub/Sub)
- If `GMAIL_PUBSUB_TOPIC` is omitted, NEXORA automatically runs periodic inbox synchronization (`GMAIL_SYNC_INTERVAL_SECONDS=120`) and supports manual **Sync Inbox Now** triggers.
- To enable push notifications: create a Pub/Sub topic, grant `gmail-api-push@system.gserviceaccount.com` the **Pub/Sub Publisher** role on that topic, configure a push subscription targeting `<PUBLIC_HTTPS_BACKEND_URL>/api/gmail/pubsub/webhook?token=<GMAIL_PUBSUB_VERIFICATION_TOKEN>`, and set `GMAIL_PUBSUB_TOPIC` + `GMAIL_PUBSUB_VERIFICATION_TOKEN` in `backend\.env`.

#### Attachment Processing & OCR Scope
- Supports text extraction from **PDF** (`.pdf` selectable text via `pypdf`, up to 10 pages / 2 MB), **TXT** (`.txt`), and **CSV** (`.csv`) attachments, plus suspicious attachment detection (`.exe`, `.apk`, `.js`, `.bat`, `.html`, etc.).
- **Limitation**: Image-only/scanned PDFs (without embedded text) and binary archive/Office formats (`.zip`, `.docx`) are not OCR-parsed in the web backend.

### 4. SMTP Email Delivery (Guardian Invitations & Password Reset)

Guardian invitations, resends, high-risk guardian summaries, and password resets require real SMTP credentials in `backend\.env`:
- **Gmail SMTP (with 2-Step Verification App Password)**:
  - `SMTP_HOST=smtp.gmail.com`
  - `SMTP_PORT=587`
  - `SMTP_USE_TLS=true`
  - `SMTP_USERNAME=<your-gmail-address>`
  - `SMTP_PASSWORD=<16-char-app-password>`
  - `SMTP_FROM_EMAIL=<your-gmail-address>`
- Or use a transactional SMTP provider (Brevo, Mailgun, Postmark, Amazon SES). When SMTP is unconfigured, endpoints return HTTP `503` instead of faking email delivery.

### 5. Optional Integrations

- **AI/LLM Semantic Enrichment (`AI_API_KEY`)**: Optional. NEXORA always runs its explainable contextual rules + DNS/HTTPS company verification engine (`contextual_rules`) without an external API key. Setting `AI_API_KEY` enables optional OpenAI-compatible semantic enrichment (`contextual_rules+llm`).
- **Bootstrap Admin Account (`ADMIN_EMAIL`, `ADMIN_PASSWORD`)**: Optional. If set on startup, creates an admin account (`role="admin"`) accessible via `/admin` (never shown in student navigation).

---

## Exact Windows Run & Test Commands

### Terminal 1 — Start Backend

```powershell
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield\backend"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend API & Swagger Docs: `http://127.0.0.1:8000/docs`

### Terminal 2 — Start Frontend

```powershell
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield\frontend"
npm install
npm run dev
```

Open `http://127.0.0.1:5173` (or `http://localhost:5173`).

### Run Automated Tests & Production Build

```powershell
# Backend test suite
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield\backend"
.\.venv\Scripts\python.exe -m pytest -v

# Frontend production build
cd "c:\Users\SRI SATYA SAI\OneDrive\Desktop\project\FakeOffer_Shield\frontend"
npm run build
```

---

## Deploying Publicly (Render + Vercel) for Any-Gmail Access

To publish your Google OAuth app so any Gmail user can connect (beyond the 100-user Testing cap) and optionally enable Google Cloud Pub/Sub push notifications:

1. **Push to GitHub**: Ensure `.gitignore` excludes `backend/.env`, `*.db`, `.venv/`, `node_modules/`, and `dist/`.
2. **Backend (Render)**:
   - Deploy using [`render.yaml`](render.yaml) (or create a Web Service with Root Directory `backend`, Build `pip install -r requirements.txt`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and link a PostgreSQL database via `DATABASE_URL`).
   - Set `APP_ENV=production`, `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_*`, `FRONTEND_URL=https://<your-vercel-app>.vercel.app`, `BACKEND_URL=https://<your-render-app>.onrender.com`, `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`, and `GOOGLE_REDIRECT_URI=https://<your-render-app>.onrender.com/api/gmail/callback`.
3. **Frontend (Vercel)**:
   - Import the repo with Root Directory `frontend` (uses [`frontend/vercel.json`](frontend/vercel.json) for SPA routing).
   - Set `VITE_API_URL=https://<your-render-app>.onrender.com` and deploy.
4. **Google Cloud Console (Branding & Publish App)**:
   - Add `https://<your-vercel-app>.vercel.app` to **Authorized JavaScript origins** and `https://<your-render-app>.onrender.com/api/gmail/callback` to **Authorized redirect URIs**.
   - On **Google Auth Platform → Branding**, set Home Page (`https://<your-vercel-app>.vercel.app`), Privacy Policy (`https://<your-vercel-app>.vercel.app/privacy`), Terms (`https://<your-vercel-app>.vercel.app/terms`), and Authorized Domain, then click **Publish app** on **Audience**.
