# SupportRelay

## Run the AI pipeline evaluations

The golden-email evaluations call the configured Gemini models and read the knowledge base from Supabase. They do not connect to Gmail or send email, but they do use Gemini API quota. The runner checks Supabase before making model calls and spaces cases out by 20 seconds to reduce free-tier rate-limit errors.

With the knowledge base seeded and `.env` configured, run:

```powershell
uv run python -m evals.run_evals
```

The report compares each decision's section and action with 18 expected cases. Failed cases or assertions return a non-zero exit code. Model results can vary between runs, so review failures before changing prompts or knowledge-base content.