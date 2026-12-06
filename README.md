# bloodhound

**bloodhound** sniffs through your meeting documentation and keeps track of what was decided,
assumed, risked, required, assigned and left open — and where meetings contradict or repeat
each other.

After a few meetings nobody knows any more where a topic came from, whether something is
being discussed again, or whether today's decision contradicts last month's. bloodhound reads
the minutes (Confluence HTML exports or protocols written directly in the app), lets a
**local LLM** (Ollama) sort them into topics and result types, and shows the development of
every topic on one time axis with the conflicts highlighted.

- **Timeline** – one lane per topic on a real time axis; months open like an accordion.
  Click a result for its source (meeting, document, quoted passage); click a curve for the
  LLM's explanation of the conflict, repeat or relation.
- **Findings** – conflicts (prominent), relations between topics, repeated discussions.
- **New meeting** – write a protocol from a template; on save it is analyzed at once and
  checked against the timeline.
- **Documents** – everything processed, with AI topics and a Situation / Complication /
  Solution summary; upload, open the original, delete.
- Everything runs locally; the LLM in use is shown in the sidebar.

Result types (definitions in `definitions/`): `decision`, `assumption`, `risk`,
`requirement`, `action_item`, `issue`.

---

## Quick start (Docker)

Requires Docker Desktop.

```bash
cp .env.example .env          # optional: choose model, extractor, ...
docker compose up --build
```

| Service | URL |
|---------|-----|
| UI | http://localhost:8501 |
| API (interactive docs) | http://localhost:8000/docs |
| Ollama | http://localhost:11434 |

- On first start the model is downloaded (`llama3.1`, about 5 GB). The UI works right away
  with sample data; the sidebar turns 🟢 when the model is ready.
- Upload documents in **Documents → Upload documents**, or put them into `input/confluence/`
  and call `POST /confluence/process`.
- `input/`, `data/`, `output/`, `prompt/` and `definitions/` are mounted from the project
  folder: prompt and definition changes apply without rebuilding. Delete `data/` to start
  fresh, `SEED_DEMO=0` disables the sample data.

## Kubernetes

Deploy the API and UI with the [Bloodhound Helm chart](charts/bloodhound/README.md).

## Configuration

All settings are environment variables (in Docker: the `.env` file). Defaults work locally.

| Variable | Default | Meaning |
|----------|---------|---------|
| `OLLAMA_MODEL` | `llama3.1` | LLM used for all steps |
| `OLLAMA_HOST` | `http://localhost:11434` | where Ollama runs (Docker: set automatically) |
| `BLOODHOUND_EXTRACTOR_URL` | *(empty = built-in)* | external text extractor service |
| `BLOODHOUND_API_URL` | `http://localhost:8000` | how the UI server reaches the API |
| `BLOODHOUND_API_PUBLIC_URL` | = `BLOODHOUND_API_URL` | how your browser reaches the API (links to originals) |
| `BLOODHOUND_ROOT` | current folder | project folder with `input/`, `data/`, ... |
| `SEED_DEMO` | `1` | Docker only: sample data on first start |

### Optional Langfuse tracing

To trace Ollama calls, set `LANGFUSE_BASE_URL` to your Langfuse instance and set
`LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to its project keys. Use `.env` for
Docker Compose or export the variables for local execution. Restart the API after changing
these settings. Without all three, no traces are sent. Keep the secret key out of Git.

Each classification or analysis call appears as one generation with its step name, model,
duration and error status. Prompts, meeting text, responses and exception messages are
not included. Status checks in the sidebar are not traced.

### Using another document extractor service

Set one variable, restart, done:

```env
BLOODHOUND_EXTRACTOR_URL=http://my-extractor:9000/extract
```

The service receives `POST` with the file as multipart field `file` and answers
`{"text": "...", "title": "..."}`. `GET /health` shows which extractor is active. Details:
[docs/extractor-service.md](docs/extractor-service.md).

## How it works

```
document ──▶ store original ──▶ extract text ──▶ LLM: topics ──▶ LLM: meeting? ──yes──▶
LLM: results + quotes ──▶ LLM: Situation/Complication/Solution ──▶ timeline
                                    └──▶ LLM: conflicts & repeats per topic,
                                         relations / conflicts across topics ──▶ findings
```

Prompts live in `prompt/`, the term definitions in `definitions/` and are inserted into the
prompts via placeholders (see below). Architecture, modules and data files:
[docs/architecture.md](docs/architecture.md).

## API

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | status, configured model and extractor |
| GET | `/llm` | LLM in use; Ollama reachable, model pulled |
| POST | `/extract` | one HTML file → text (built-in extractor; also the extractor contract) |
| POST | `/classify` | classify a text (topics, meeting yes/no, results, S/C/S) |
| GET | `/confluence` | files waiting in `input/confluence` |
| POST | `/confluence/process` | process all of them (`?classify=false`: extract only) |
| POST | `/documents` | upload files (`files`), store and process them |
| GET | `/documents/{name}/original` | the stored original |
| DELETE | `/documents/{name}` | delete a document with its results and findings |
| POST | `/analyze` | re-run the analysis over all results |
| GET | `/findings` | conflicts, repeats and relations from the last analysis |

## Prompts and definitions

Each file in `definitions/` holds the text for one term, so it can be inserted into a
prompt as is. Placeholders in `prompt/*.md`:

| Placeholder | Replaced by |
|-------------|-------------|
| `{{definition:risk}}` | one definition, wrapped as `<definition term="risk">…</definition>` |
| `{{definitions}}` | all six definitions |
| `{{input}}`, `{{topics}}`, … | values passed by the code |

An unknown placeholder or a missing definition raises an error, so nothing is left empty
silently.

## Project layout

```
bloodhound-f14/
├── docker-compose.yml, Dockerfile, .env.example
├── input/confluence/     Confluence HTML exports to process
├── prompt/               one prompt per LLM step
├── definitions/          one definition per result type
├── data/                 generated: JSON data + store/ with the originals
├── output/               generated: extracted text and LLM answer per document
├── docs/                 architecture, extractor service
├── src/bloodhound_f14/   the code (see docs/architecture.md)
└── tests/
```

## Development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ollama pull llama3.1             # Ollama must be running locally

bloodhound-f14-api               # API on http://127.0.0.1:8000
bloodhound-f14-ui                # UI on http://localhost:8501
bloodhound-f14-demo              # write sample data to data/
bloodhound-f14                   # show folders and file counts

pytest                           # tests use a fake LLM, no Ollama needed
ruff check . && ruff format --check .
```

## License

MIT, see [LICENSE](LICENSE).
