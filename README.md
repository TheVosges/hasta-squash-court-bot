# Hasta Squash Court Automation 🎾
### CasaOS + n8n + Python Playwright FastAPI Microservice

An end-to-end automation stack running on **CasaOS** that synchronizes squash court bookings based on Facebook Messenger poll reactions and automates post-game financial settlements using BLIK and Revolut.

---

## 🏗 System Architecture

```mermaid
flowchart TD
    subgraph CasaOS["CasaOS Server (Docker Environment)"]
        subgraph Net["Network: hasta-network"]
            N8N["n8n Orchestrator\n(Port 5678)"]
            FASTAPI["FastAPI Playwright Service\n(Port 8000)"]
        end
        
        VOL[("Persistent Volume\nhasta_browser_data\n(/app/browser_data)")]
        VOL_N8N[("Persistent Volume\nhasta_n8n_data\n(/home/node/.n8n)")]
        
        FASTAPI -->|Read / Write session & cookies| VOL
        N8N -.->|Shared Read-Only Access| VOL
        N8N -->|Workflows & SQLite| VOL_N8N
    end

    EXT_FB["Facebook / Messenger\n(mbasic.facebook.com)"]
    EXT_HASTA["Hasta la Vista Booking System\n(system.hastalavista.pl)"]

    FASTAPI -->|Headless Browser| EXT_FB
    FASTAPI -->|Headless Browser| EXT_HASTA
    N8N -->|REST API HTTP Calls| FASTAPI
```

---

## 🚀 Key Deliverables

### 1. Python Playwright FastAPI Endpoints

| Endpoint | Method | Payload / Parameters | Description |
|---|---|---|---|
| `/login` | `POST` | `{"email": "...", "password": "..."}` | Automated browser login via Playwright using credentials (or uses `.env`). |
| `/submit-2fa` | `POST` | `{"code": "123456"}` | Submits 6-digit checkpoint 2FA code and confirms "Remember Browser". |
| `/send-message` | `POST` | `{"group_chat_id": "...", "message": "..."}` | Dispatches a message directly into a Messenger group via `mbasic.facebook.com`. |
| `/scrape-reactions` | `POST` | `{"target_date": "...", "group_chat_id": "..."}` | Scrapes poll reactions to extract attendee names and counts. |
| `/sync-courts` | `POST` | `{"target_date": "...", "required_courts": X}` | Books/cancels courts to match requirements, or retrieves cost and cashback balance (`dry_run: true`). |
| `/session-status` | `GET` | *None* | Verifies if persistent session is authenticated on Facebook. |
| `/import-cookies` | `POST` | `{"cookies": [...]}` | Injects exported cookies directly into persistent storage (optional fallback). |
| `/health` | `GET` | *None* | Container healthcheck endpoint. |

---

## 🎯 Robust DOM Interaction on `mbasic.facebook.com`

Using `mbasic.facebook.com` provides significant operational advantages over `www.messenger.com`:
- **Zero Heavy React Hydration**: `mbasic` uses pure, server-rendered semantic HTML forms.
- **Low Memory & CPU**: Does not require WebSocket keeps or heavy canvas rendering, reducing RAM usage to under 150 MB.
- **Resilient Selectors**: Minimal obfuscation compared to the main Facebook single-page application.

### DOM Selectors & Handling Strategy

1. **Cookie Consent Handling**:
   - European GDPR banners are detected and dismissed automatically using multi-lingual selectors:
     - `input[type="submit"][value*="Zezwól na wszystkie"]`
     - `input[type="submit"][value*="Accept all"]`
     - `button[data-cookiebanner="accept_button"]`
2. **Thread Navigation**:
   - Normalizes numeric thread IDs to group thread format: `https://mbasic.facebook.com/messages/read/?tid=cid.g.{group_chat_id}`.
3. **Text Area Locator**:
   - Primary: `textarea[name="body"]`
   - Secondary: `#composerInput`
   - Fallback: `form[action*="/messages/send/"] textarea`
4. **Message Dispatch**:
   - Populates via Playwright's `fill()` method to safely preserve newlines and unicode emojis.
   - Primary submit button: `input[type="submit"][name="send"]`
   - Fallbacks: `input[value="Wyślij"]`, `input[value="Send"]`, or direct form submission `form.submit()`.

---

## 🔄 n8n Workflows Overview

### Workflow 1: The Booking Sync Loop
- **Trigger**: Schedule Node running daily at **18:00, Thursday through Monday** (`0 18 * * 1,4,5,6,0`).
- **Logic**:
  1. **Calculates upcoming Tuesday's date** dynamically in JavaScript.
  2. Queries `/scrape-reactions` for attendee count.
  3. Evaluates court demand rules:
     - $0 - 3$ players $\rightarrow$ **0 courts**
     - $4 - 5$ players $\rightarrow$ **2 courts**
     - $6 - 7$ players $\rightarrow$ **3 courts**
     - $8+$ players $\rightarrow$ **4 courts**
  4. Calls `/sync-courts` to book or cancel the delta.
  5. **IF Node**: Verifies if `courts_changed == true`. If court count did not change, execution halts immediately without spamming the chat.
  6. Formats update text and calls `/send-message` to inform the group.

### Workflow 2: Wednesday Settlement
- **Trigger**: Schedule Node running every **Wednesday at 10:00 AM** (`0 10 * * 3`).
- **Logic**:
  1. Calculates **yesterday's date** (the Tuesday game that just completed).
  2. Calls `/scrape-reactions` to obtain the final confirmed player list.
  3. Calls `/sync-courts` with `required_courts: -1, dry_run: true` to scrape total cost and club cashback balance without modifying bookings.
  4. Computes per-person share:
     $$\text{Per Person} = \frac{\text{Total Cost} - \text{Cashback Balance}}{\text{Player Count}}$$
  5. Formats settlement text with `@player` tags, BLIK telephone number, and Revolut payment link.
  6. Calls `/send-message` to request payments in the Messenger group.

---

## 📦 CasaOS Deployment Guide

### 1. Place Files in CasaOS
Clone or copy the `HASTA_BOT` directory onto your CasaOS server:
```bash
cd /DATA/AppData/hasta_bot  # or your preferred CasaOS app path
```

### 2. Configure Environment (.env)
Copy the example file and fill in your values:
```bash
cp .env.example .env
nano .env
```
Fill in:
- `FB_GROUP_CHAT_ID`: Your target Messenger group chat ID.
- `BLIK_PHONE_NUMBER`: Your telephone number for Polish BLIK payments.
- `REVOLUT_LINK`: Your Revolut payment URL.

### 3. Launch with Docker Compose
```bash
docker compose up -d --build
```
Check container logs:
```bash
docker compose logs -f
```

### 4. Authenticate Facebook (One-Time Setup)

#### Option A: Fully Automated Credential Login (Recommended - No Cookie Copying!)
Simply provide your Facebook credentials in `.env`:
```ini
FB_EMAIL=your_facebook_email_or_phone@example.com
FB_PASSWORD=your_facebook_password
```

1. **Trigger Automated Login**:
   ```bash
   curl -X POST http://<casaos-ip>:8000/login
   ```
   *Playwright opens Chromium in the background, inputs your email and password, handles cookie banners, and clicks "Remember Browser".*

2. **If Facebook requests a 2FA code (SMS / Authenticator app)**:
   The endpoint responds with `{"status": "2fa_required"}`. Simply submit your 6-digit code:
   ```bash
   curl -X POST http://<casaos-ip>:8000/submit-2fa \
     -H "Content-Type: application/json" \
     -d '{"code": "123456"}'
   ```
   *Playwright types the code, confirms "Save Browser", and permanently stores the authenticated session in the `hasta_browser_data` volume!*

3. **Verify authentication status**:
   ```bash
   curl http://<casaos-ip>:8000/session-status
   ```
   *Expected response:* `{"is_facebook_authenticated": true, ...}`

#### Option B: Manual Cookie Injection (Alternative Fallback)
If you prefer exporting cookies from your desktop browser:
1. Export cookies for `.facebook.com` using the **Cookie-Editor** extension.
2. Post the JSON array to:
   ```bash
   curl -X POST http://<casaos-ip>:8000/import-cookies \
     -H "Content-Type: application/json" \
     -d '{"cookies": [ <paste your cookies json here> ]}'
   ```

### 5. Import Workflows in n8n
1. Open n8n in your browser: `http://<casaos-ip>:5678`.
2. Navigate to **Workflows** $\rightarrow$ **Import from File**.
3. Import `n8n/workflows/workflow_1_booking_sync_loop.json`.
4. Import `n8n/workflows/workflow_2_wednesday_settlement.json`.
5. Toggle both workflows to **Active**.
