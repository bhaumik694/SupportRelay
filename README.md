# SupportRelay

SupportRelay is an AI-assisted customer-support email worker for Harbor & Pine. It reads Gmail threads, classifies customer requests, looks up approved answers in a Supabase knowledge base, and either replies or escalates the conversation for a person.

> **Before starting the worker:** SupportRelay sends real email. It searches the inbox for messages without the `ai-processed` label; that can include older messages, not just new or unread ones. There is no dry-run mode or inbox age filter. Start with a dedicated test mailbox and review its inbox before running the poller.

## What it does

- Polls Gmail on a configurable interval and avoids handling the same message twice.
- Uses configurable Gemini models for classification and drafting.
- Grounds drafted replies in the Supabase knowledge base.
- Applies deterministic Python rules for supported product-issue next steps.
- Escalates cases that need a person, labels them `needs-human`, and records the proposed action. An escalation sends an acknowledgement to the customer; it does **not** carry out a refund, replacement, or shipment.
- Stores processing events, tickets, messages, and knowledge-base entries in Postgres.
- Includes golden-email evaluations that exercise the decision path without connecting to Gmail or sending email.

## Architecture

```mermaid
flowchart LR
    Inbox["Gmail inbox"] --> Poller["Poller<br/>app/poller.py"]
    Poller --> Guards["Message guards<br/>app/guards.py"]
    Guards --> Pipeline["Email pipeline<br/>app/pipeline.py"]
    Pipeline --> Classifier["Classifier<br/>Gemini"]
    Classifier --> Agent["Reply agent<br/>Gemini + Pydantic AI"]
    Agent -->|read sections| KB[("Supabase<br/>knowledge_base")]
    Agent --> Rules["Decision rules<br/>Python"]
    Rules --> Pipeline
    Pipeline -->|reply + labels| Inbox
    Pipeline -->|events, tickets,<br/>messages| DB[("Supabase<br/>Postgres")]

    Files["knowledge_base/*.md"] --> Seed["Seeder<br/>scripts/seed_knowledge_base.py"]
    Seed --> KB

    Evals["Golden-email evals"] -->|calls decide() directly| Classifier
    Evals -. "Supabase reads" .-> KB
```

### Email flow

1. The poller searches the inbox for messages without `ai-processed`.
2. The pipeline claims each message in the `events` table, checks it is not automated or sent by the support account, and records the incoming message.
3. The classifier selects a knowledge-base section and identifies cases requiring a human.
4. The reply agent reads the relevant knowledge-base sections and drafts a response. Python rules decide whether the proposed product-issue next step is safe to send or should be escalated.
5. The pipeline sends the reply or escalation acknowledgement, updates the ticket, and applies Gmail labels.

The worker and HTTP app are separate. `app/main.py` currently provides only a `/health` endpoint; it is not an inbox dashboard or a control panel.

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- A Google account with the Gmail API enabled and OAuth credentials
- A Gemini API key
- A Supabase project with the project database connection string

## Setup

### 1. Install dependencies

```powershell
git clone https://github.com/bhaumik694/SupportRelay.git
Set-Location SupportRelay
uv sync
Copy-Item .env.example .env
```

Edit `.env` and add your Gemini API key as `GOOGLE_API_KEY`. The example file provides model names and a polling interval; use model identifiers available to your API account.

### 2. Create the Supabase tables

In the Supabase Dashboard, open **SQL Editor** and run the migration:

[`supabase/migrations/20261129231753_create_tables.sql`](supabase/migrations/20261129231753_create_tables.sql)

Set `DATABASE_URL` in `.env` to a Postgres connection string for the project that can access these tables.

### 3. Configure Gmail OAuth

1. Enable the Gmail API in your Google Cloud project and configure the OAuth consent screen. Add your account as a test user if the app is in testing mode.
2. Create an OAuth client for a desktop application and download its client JSON as `credentials.json` in the repository root.
3. Run the helper locally:

   ```powershell
   uv run python scripts/get_refresh_token.py
   ```

4. Copy the printed `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN` values into `.env`.

Treat `.env`, `credentials.json`, refresh tokens, and API keys as secrets. They are ignored by Git; do not paste them into issues or commit them.

### 4. Load the knowledge base

Apply the SQL migration before seeding. Then run:

```powershell
uv run python scripts/seed_knowledge_base.py
```

The script loads each `##` heading in `knowledge_base/*.md` as an entry. It can be run again safely: existing entries are updated rather than duplicated.

## Run evaluations

With the knowledge base seeded and `.env` configured:

```powershell
uv run python -m evals.run_evals
```

The 18 golden-email cases call `decide()` directly. They read Supabase and call the configured Gemini models, but do **not** connect to Gmail or send email. The runner checks for all required knowledge-base sections before making model calls and spaces cases 20 seconds apart to reduce rate-limit errors. It checks the expected section and action; a passing result does not guarantee every generated sentence is factually or stylistically perfect. Model output may vary, and API quota or service availability can still cause failures.

## Run the email worker

Only start this after confirming the connected Gmail account and its inbox are safe to process:

```powershell
uv run python -m app.poller
```

The worker runs continuously. Stop it with `Ctrl+C`. `POLL_INTERVAL_SECONDS` controls the delay between polling cycles.

The Gmail search is `in:inbox -label:ai-processed`; it is not limited to unread or newly arrived messages. Messages requiring a person receive an acknowledgement and the `needs-human` label. Review escalated threads manually.

## Configuration

| Variable | Purpose |
| --- | --- |
| `GOOGLE_CLIENT_ID` | Gmail OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Gmail OAuth client secret |
| `GOOGLE_REFRESH_TOKEN` | Gmail OAuth refresh token |
| `GOOGLE_API_KEY` | Gemini API key |
| `DATABASE_URL` | Supabase Postgres connection string |
| `CLASSIFIER_MODEL` | Pydantic AI model identifier for classification |
| `AGENT_MODEL` | Pydantic AI model identifier for reply drafting |
| `POLL_INTERVAL_SECONDS` | Delay between Gmail polling cycles |

See [`.env.example`](.env.example) for the checked-in defaults.

## Project layout

```text
app/
  ai/                 Classification, reply agent, schemas, and decision rules
  db.py               Postgres access
  gmail.py            Gmail API adapter
  pipeline.py         Per-message processing and persistence
  poller.py           Continuous inbox polling worker
evals/                Golden-email cases and evaluation runner
knowledge_base/       Source Markdown sections for the seeded knowledge base
scripts/              OAuth helper and knowledge-base seeder
supabase/migrations/  Database schema
```
