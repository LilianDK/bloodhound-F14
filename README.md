# bloodhound

**bloodhound** sniffs through your meeting documentation and keeps track of what was decided,
assumed, risked, required, assigned and left open — and where meetings contradict or repeat
each other.

After a few meetings nobody knows any more where a topic came from, whether something is
being discussed again, or whether today's decision contradicts last month's. bloodhound reads
the minutes (Confluence HTML exports or protocols written directly in the app), lets a
**local LLM** (Ollama or any local OpenAI-compatible server) sort them into topics and result types, and shows the development of
every topic on one time axis with the conflicts highlighted.

- **Timeline** – one lane per topic on a real time axis; months open like an accordion.
  Click a result for its source (meeting, document, quoted passage); click a curve for the
  LLM's explanation of the conflict, repeat or relation.
- **Findings** – conflicts (prominent), relations between topics, repeated discussions.
- **New meeting** – write a protocol from a template; on save it is analyzed at once and
  checked against the timeline.
- **Documents** – everything processed, with AI topics and a Situation / Complication /
  Solution summary; upload, open the original, delete.
- **Projects** – every project has its own documents, timeline and findings; choose it in the
  sidebar, assign documents and link it to a docsi project.
- **Send to docsi** – choose results of a meeting and send them to the inbox of a docsi project
  (optional, see below).
- Everything runs locally; the intro text names the LLM in use.

Result types (definitions in `definitions/`): `decision`, `assumption`, `risk`,
`requirement`, `action_item`, `issue`.

---

## Quick start (Docker)

Requires Docker Desktop and a free Docker account: the base images are
[Docker Hardened Images](https://docs.docker.com/dhi/) from `dhi.io`, which need a login.

```bash
docker login dhi.io           # once, with your Docker ID
cp .env.example .env          # optional: choose model, extractor, ...
docker compose up --build
```

| Service | URL |
|---------|-----|
| UI | http://localhost:8501 |
| API (interactive docs) | http://localhost:8000/docs |
| Ollama | http://localhost:11434 |

- On first start the model is downloaded (`llama3.1`, about 5 GB). The UI works right away
  with sample data; `GET /llm` shows when the model is ready.
- Upload documents in **Documents → Upload documents**, or put them into `input/confluence/`
  and call `POST /confluence/process`.
- `input/`, `data/`, `output/`, `prompt/` and `definitions/` are mounted from the project
  folder: prompt and definition changes apply without rebuilding. Delete `data/` to start
  fresh, `SEED_DEMO=0` disables the sample data.
- The containers run as a non-root user. On Linux without Docker Desktop, set
  `APP_USER=<uid>:<gid>` in `.env` to the owner of the project folder and create the data
  folder first (`mkdir -p data output`), otherwise they cannot write there.
- The bundled Ollama container uses the CPU only. For a GPU, connect your own server (see below).
- Updating from a version before the hardened images: the model is downloaded again into the new
  volume `ollama-home`. The old volume `<project>_ollama` can be deleted.

## Languages

The interface is available in English and German. The button **DE** or **EN** in the sidebar
switches it. The choice is part of the address (`?lang=de`), so it survives a reload and can be
bookmarked. English is the language in the code; the
German texts are in `src/bloodhound_f14/ui/german.py`, and `tests/test_language.py` fails if one
is missing.

The button changes menus, labels, hints, messages and dates. Results and findings stay in the
language they were written in. `RESULT_LANGUAGE` sets the language of new results
(see [Configuration](#configuration)).

### Translation of protocols

Protocols written under "New meeting" are available in German and English, and both languages have
equal rank. The language of the interface while writing is the source. The connected LLM
translates the text in the background. A translation never starts another one.

- **Reading:** "Documents", choose the protocol, "Open". The translation is shown above the
  original if the interface is in the other language.
- **Original:** the stored document and the analysis always keep the text as it was written. To
  change a protocol, upload the changed file under the same name. New text is then translated
  again.
- **Not translated:** uploaded documents, titles, dates, participants, names of projects and
  topics, entries of fewer than three words, and everything the LLM wrote (results, findings,
  summaries). Protocols from versions before 0.4.0 do not say which language they are in and
  count as uploaded documents.
- **Without a model:** the protocol is saved, and the page says "Translation pending". The API
  tries again after every upload and every 5 minutes.
- **Check:** an answer that is empty, far too long or short, or that has lost a number is
  rejected. The translation then stays pending until the next restart.
- **Lineage:** `data/translations.db` records source, translation, direction, time, model and
  prompt version of every translation. The page shows the list under "Translations", the API under
  `GET /documents/{name}/protocol`. bloodhound has no login, so no person is recorded. The log of
  the API contains direction, model and prompt version, but neither texts nor names. Deleting a
  document deletes its translations as well.

The rules and the prompt are in `src/bloodhound_f14/bilingual.py`, the storage is in
`bilingual_texts.py`, and `translations.py` connects both to the protocols.

## Kubernetes

Deploy the API and UI with the [Bloodhound Helm chart](charts/bloodhound/README.md).

## Docker image

The GitHub Actions workflow [Docker image](.github/workflows/docker-image.yml) builds the image for
linux/amd64, starts it and checks UI and API. On a pull request it stops there. To publish, raise
the version in `pyproject.toml` (and `src/bloodhound_f14/__init__.py`), merge, then start the
workflow on `main` under **Actions → Docker image → Run workflow**. It pushes
`schiggyldk/bloodhound-f14:<version>` and `latest` to Docker Hub and attaches a fresh SBOM to
the run. It needs the repository secret `DOCKERHUB_TOKEN` (Docker Hub access token with write
access), which is also the login for the hardened base images on `dhi.io`. Pull requests from
forks have no access to it, so the workflow is skipped there.

The image has no shell and no package manager and runs as user `nonroot` (65532). Volumes
mounted to `/app/input`, `/app/data` and `/app/output` must be writable for this user.

## Configuration

All settings are environment variables (in Docker: the `.env` file). Defaults work locally.

| Variable | Default | Meaning |
|----------|---------|---------|
| `LLM_MODEL` | `llama3.1` | LLM used for all steps (old name `OLLAMA_MODEL` still works) |
| `LLM_PROVIDER` | `ollama` | `ollama` or `openai` (any local OpenAI-compatible server) |
| `LLM_URL` | `http://localhost:11434` (`ollama`), `http://localhost:1234/v1` (`openai`) | where the local LLM server runs (old name `OLLAMA_HOST` still works; Docker: the bundled Ollama) |
| `LLM_API_KEY` | *(empty)* | only if your local server wants a key |
| `LLM_VERIFY_TLS` | `true` | `false` accepts any certificate of the LLM server; better: trust the internal CA with `SSL_CERT_FILE` |
| `LLM_CONTEXT` | `8192` | tokens the model reads at once. Longer documents are read in overlapping parts. With `ollama` bloodhound sets it itself, for `openai` enter the value of the server |
| `RESULT_LANGUAGE` | *(empty)* | language of the results, e.g. `German`. Empty = the language of the document. Quotes always stay as written |
| `SSL_CERT_FILE` | *(empty)* | PEM file with the CA certificates to trust, for an LLM server with a certificate from an internal CA |
| `BLOODHOUND_EXTRACTOR_URL` | *(empty = built-in)* | external text extractor service |
| `DOCSI_URL` | *(empty = off)* | docsi server that receives chosen results |
| `DOCSI_API_KEY` | *(empty)* | key created by a docsi administrator |
| `BLOODHOUND_API_URL` | `http://localhost:8000` | how the UI server reaches the API |
| `BLOODHOUND_API_PUBLIC_URL` | = `BLOODHOUND_API_URL` | how your browser reaches the API (links to originals) |
| `BLOODHOUND_ROOT` | current folder | project folder with `input/`, `data/`, ... |
| `SEED_DEMO` | `1` | Docker only: sample data on first start |
| `APP_USER` | `65532:65532` | Docker Compose only: user and group the app containers run as |

### Connecting your own local LLM

bloodhound works with any LLM that runs on your own machine or in your own network. It never
connects to a public cloud: addresses of cloud LLM APIs (OpenAI, Azure, Google, Anthropic,
OpenRouter, ...) and Ollama cloud models (`...-cloud`) are refused.

| Local server | `LLM_PROVIDER` | `LLM_URL` from Docker | `LLM_URL` without Docker |
|--------------|----------------|-----------------------|--------------------------|
| Ollama (bundled container, default) | `ollama` | *(empty)* | – |
| Ollama on your computer | `ollama` | `http://host.docker.internal:11434` | `http://localhost:11434` |
| LM Studio | `openai` | `http://host.docker.internal:1234/v1` | `http://localhost:1234/v1` |
| llama.cpp `llama-server` | `openai` | `http://host.docker.internal:8080/v1` | `http://localhost:8080/v1` |
| vLLM, LocalAI, Jan, GPU server | `openai` | `http://<host>:<port>/v1` | `http://<host>:<port>/v1` |

Put the values into `.env` (see `.env.example`), set `LLM_MODEL` to the model name your server
shows, and start only bloodhound, without the bundled Ollama container:

```sh
docker compose up --build api ui
```

With the image from Docker Hub alone:

```sh
docker run -p 8000:8000 --add-host host.docker.internal:host-gateway \
  -e LLM_PROVIDER=openai -e LLM_URL=http://host.docker.internal:1234/v1 -e LLM_MODEL=qwen3:8b \
  schiggyldk/bloodhound-f14
```

`GET /llm` of the API shows which server and model are in use and whether the model is ready.
For `openai` servers bloodhound asks for JSON that follows a schema; servers that do not
support schemas automatically get plain JSON mode with the schema in the prompt.

### Optional Langfuse tracing

To trace Ollama calls, set `LANGFUSE_BASE_URL` to your Langfuse instance and set
`LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` to its project keys. Use `.env` for
Docker Compose or export the variables for local execution. Restart the API after changing
these settings. Without all three, no traces are sent. Keep the secret key out of Git.

Each classification or analysis call appears as one generation with its step name, model,
duration and error status. Prompts, meeting text, responses and exception messages are
not included. Status checks (`GET /llm`) are not traced.

### Using another document extractor service

Set one variable, restart, done:

```env
BLOODHOUND_EXTRACTOR_URL=http://my-extractor:9000/extract
```

The service receives `POST` with the file as multipart field `file` and answers
`{"text": "...", "title": "..."}`. `GET /health` shows which extractor is active. Details:
[docs/extractor-service.md](docs/extractor-service.md).

### Sending results to docsi

With `DOCSI_URL` and `DOCSI_API_KEY` set, link each project to a docsi project in the view
**Projects**. **Send to docsi** then offers the results of a meeting for exactly that docsi project.
For documents without a project you choose the docsi project when sending. Decisions and requirements are preselected, action items stay in
bloodhound. Nothing is sent automatically. Results that did not arrive are kept as "not
transferred yet" and can be sent again. The interface is described in
[docs/docsi.md](docs/docsi.md).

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
| GET | `/llm` | LLM in use; server reachable, model available |
| POST | `/extract` | one HTML file → text (built-in extractor; also the extractor contract) |
| POST | `/classify` | classify a text (topics, meeting yes/no, results, S/C/S) |
| GET | `/confluence` | files waiting in `input/confluence` |
| POST | `/confluence/process` | process all of them (`?classify=false`: extract only) |
| POST | `/documents` | upload files (`files`), store and process them (optional: `?project=<id>`) |
| GET | `/documents/{name}/original` | the stored original |
| GET | `/documents/{name}/protocol` | a protocol written in the UI in the language of the header `X-Language` (`de`, `en`), with the lineage of its translations |
| DELETE | `/documents/{name}` | delete a document with its results and findings |
| POST | `/analyze` | re-run the analysis over all results |
| GET | `/findings` | conflicts, repeats and relations from the last analysis |
| GET, POST | `/projects` | list or create projects |
| PUT, DELETE | `/projects/{id}` | rename or link to docsi, delete (documents stay) |
| POST | `/projects/assign` | move documents to a project |
| GET | `/docsi` | docsi connected? projects the key may write to |
| POST | `/docsi/send` | send chosen results of a meeting to a docsi project |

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
├── docs/                 architecture, extractor service, docsi
├── sbom/                 software bill of materials (CycloneDX)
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

## Software bill of materials (SBOM)

[`sbom/bloodhound-f14.cdx.json`](sbom/bloodhound-f14.cdx.json) lists every Python package of the
Docker image with version, license and dependencies (CycloneDX 1.6, JSON). It does not cover the
Debian packages of the base image `dhi.io/python:3.12-debian13` or the separate Ollama container.

Dependencies are not pinned, so an image built later can contain newer versions. Update the file
with every release (needs [uv](https://docs.astral.sh/uv/)); the Docker image workflow also
writes it for every build (run artifact `sbom-<version>`):

```bash
sh scripts/sbom.sh
```

## License

MIT, see [LICENSE](LICENSE).
