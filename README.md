# SignalHire → Zoho CRM Enrichment — MCP Server

Automatically enriches Zoho CRM `Enrich` records using SignalHire.
Create a record with a LinkedIn URL, email, or phone — and all 22 fields
(experience, education, certifications, AI snapshot, and more) get populated
automatically.

---

## Architecture

```
Zoho "Enrich" record created
        │  (Info = linkedin URL / email / phone)
        ▼
[Trigger: Zoho Webhook  OR  MCP Poller]
        │
        ▼
[SignalHire /candidate/search]  →  async, 201 accepted
        │
        ▼  (10s – 5min later)
[FastAPI Callback Server]  ←  SignalHire POSTs results here
        │
        ├─ format_candidate()      clean all 20 text fields
        ├─ generate_ai_snapshot()  Claude writes 2-4 sentence summary
        │
        ▼
[Zoho CRM update]  →  all 22 fields written to Enrich record
```

---

## Project Structure

```
signalhire_mcp/
├── main.py                    # Entrypoint — starts everything
├── requirements.txt
├── .env.example               # Copy to .env and fill in
├── src/
│   ├── config.py              # Settings (pydantic-settings)
│   ├── server.py              # FastMCP server + all MCP tools
│   ├── models/
│   │   └── signalhire.py      # Pydantic models for API responses
│   ├── tools/
│   │   ├── zoho.py            # Zoho CRM API client (OAuth2)
│   │   ├── signalhire.py      # SignalHire API client
│   │   ├── formatter.py       # Candidate → CRM field formatter
│   │   └── ai_summary.py      # Claude AI snapshot generator
│   └── callback/
│       ├── server.py          # FastAPI server (receives SignalHire callbacks)
│       └── poller.py          # Zoho polling worker (alternative to webhook)
└── tests/
    └── test_formatter.py      # Unit tests for formatting logic
```

---

## Setup

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in all required values
```

**Required values in `.env`:**

| Variable | Where to get it |
|---|---|
| `ZOHO_CLIENT_ID` | Zoho Developer Console → API Console |
| `ZOHO_CLIENT_SECRET` | Same as above |
| `ZOHO_REFRESH_TOKEN` | Generate via Zoho OAuth2 flow (see below) |
| `SIGNALHIRE_API_KEY` | SignalHire dashboard → API Settings |
| `CALLBACK_BASE_URL` | Public URL of your server (e.g. `https://yourapp.render.com`) |
| `ANTHROPIC_API_KEY` | console.anthropic.com |

### 3. Get a Zoho Refresh Token

```
1. Go to: https://api-console.zoho.com/
2. Create a "Self Client" application
3. Scopes needed: ZohoCRM.modules.ALL, ZohoCRM.settings.ALL
4. Generate a code (10-min expiry) then exchange it:

curl -X POST https://accounts.zoho.com/oauth/v2/token \
  -d "grant_type=authorization_code" \
  -d "client_id=YOUR_CLIENT_ID" \
  -d "client_secret=YOUR_CLIENT_SECRET" \
  -d "code=YOUR_CODE" \
  -d "redirect_uri=https://www.zohoapis.com"

# Copy the refresh_token from the response
```

### 4. Create Zoho CRM Fields

In Zoho CRM → Setup → Modules → Enrich → Fields, create:

| Field Label | API Name | Type |
|---|---|---|
| Info | `Info` | Single Line (255) |
| Enrich Status | `Enrich_Status` | Single Line (100) |
| Full Name | `Full_Name` | Single Line (120) |
| Gender | `Gender` | Single Line (20) |
| Headline | `Headline` | Single Line (255) |
| Location | `Location` | Single Line (255) |
| Photo URL | `Photo_URL` | URL |
| Profile UID | `Profile_UID` | Single Line (50) |
| Summary | `Summary` | Long Text |
| Skills | `Skills` | Long Text |
| Experience | `Experience` | Long Text |
| Education | `Education` | Long Text |
| Certifications | `Certifications` | Long Text |
| Publications | `Publications` | Long Text |
| Patents | `Patents` | Long Text |
| Awards | `Awards` | Long Text |
| Projects | `Projects` | Long Text |
| Courses | `Courses` | Long Text |
| Organizations | `Organizations` | Long Text |
| Languages | `Languages` | Long Text |
| Contacts | `Contacts` | Long Text |
| Socials | `Socials` | Long Text |
| AI Profile Snapshot | `AI_Profile_Snapshot` | Long Text |

### 5. Run the server

```bash
# stdio mode — for Claude Desktop / local MCP clients
python main.py

# HTTP mode — for remote deployments
python main.py --mcp-transport http
```

The server starts:
- **MCP server** (stdio or HTTP on port 8000)
- **Callback server** (HTTP on port 8080)
- **Poller** (every 30s, if `POLL_INTERVAL_SECONDS > 0`)

---

## Triggering Enrichment

### Option A: Zoho Webhook (Recommended — instant)

Configure a Workflow Rule in Zoho:
```
Module:  Enrich
Trigger: Record is Created
Action:  Webhook
  URL:   https://your-server.com/trigger/enrich
  Method: POST
  Body (JSON):
    {
      "record_id": "${Enrich.id}",
      "info": "${Enrich.Info}"
    }
```

### Option B: Polling (No Zoho setup required)

Leave `POLL_INTERVAL_SECONDS=30` in `.env`.
The poller will check for records with empty `Enrich_Status` every 30 seconds.

### Option C: Claude / MCP client (Manual)

Use MCP tools directly from Claude:
```
Enrich this person: https://linkedin.com/in/jane-smith
→ Claude calls enrich_search_and_trigger
→ Wait 30s
→ Claude calls enrich_check_status to confirm
```

---

## MCP Tools

| Tool | Description |
|---|---|
| `enrich_trigger_record` | Trigger enrichment by Zoho record ID |
| `enrich_search_and_trigger` | Find record by Info value then trigger |
| `enrich_check_status` | Check Enrich_Status + key fields for a record |
| `enrich_get_credits` | Check remaining SignalHire credits |
| `enrich_format_preview` | Dry-run: see formatted output for any candidate JSON |
| `enrich_reprocess_failed` | Batch re-trigger failed records |

---

## Claude Desktop Integration

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "signalhire_enrichment": {
      "command": "/path/to/.venv/bin/python",
      "args": ["/path/to/signalhire_mcp/main.py"],
      "env": {
        "ZOHO_CLIENT_ID": "...",
        "ZOHO_CLIENT_SECRET": "...",
        "ZOHO_REFRESH_TOKEN": "...",
        "SIGNALHIRE_API_KEY": "...",
        "CALLBACK_BASE_URL": "https://your-callback-server.com",
        "ANTHROPIC_API_KEY": "..."
      }
    }
  }
}
```

---

## Deploy to Production (Render.com example)

```yaml
# render.yaml
services:
  - type: web
    name: signalhire-enrichment
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: python main.py --mcp-transport http
    envVars:
      - key: ZOHO_CLIENT_ID
        sync: false
      # ... etc
```

Set `CALLBACK_BASE_URL` to your Render service URL.

---

## Running Tests

```bash
pytest tests/ -v
```

---

## Enrich Status Values

| Status | Meaning |
|---|---|
| *(blank)* | Newly created — not yet picked up |
| `Pending` | Submitted to SignalHire; awaiting callback |
| `Success` | Fully enriched — all fields populated |
| `Failed: not found` | SignalHire couldn't find this person |
| `Failed: no credits` | SignalHire account out of credits |
| `Duplicate` | Same identifier queried very recently |
| `Error: <reason>` | Internal pipeline error — check logs |
