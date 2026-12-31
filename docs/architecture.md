# Architecture

```
            ┌──────────────── Docker Compose ───────────────────────────────────┐
 Browser ──▶│ ui (Streamlit, :8501) ──HTTP──▶ api (FastAPI, :8000) ──▶ ollama   │
            │        │                             │        │          (:11434) │
            │        └──── reads ──────────────────┴── data/, input/, output/   │
            │                                      └─▶ extractor service (opt.) │
            └───────────────────────────────────────────────────────────────────┘
```

- **ui** shows the data and lets you write protocols, upload and delete documents. It only
  reads the files under `data/`; every change is made by the API. Only if the API is down
  are new documents put into `input/` and the store, to be processed later.
- **api** runs the pipeline: store → extract → classify → analyze. It is the only process that
  changes the data, one change after the other (`jsonstore.DATA_LOCK`), always starting from the
  current files. Run it with a single worker.
- **docsi** (optional) receives the results a person chose under "Send to docsi", see
  [docsi.md](docsi.md).
- **ollama** runs the LLM locally. No document is sent to a cloud service. Instead of the bundled
  Ollama you can connect your own local LLM server (`LLM_PROVIDER`, `LLM_URL`, see README).
- Both services share the project folders as volumes; all state is in plain JSON/HTML files.

## Pipeline (`pipeline.py`)

| Step | Module | Output |
|------|--------|--------|
| 1. keep the original | `store.py` | `data/store/<name>` |
| 2. extract text | `extract.py` (built-in or external service) | `output/confluence/<name>.txt` |
| 3. topics | `classify.py` + `prompt/classify_topics.md` | |
| 4. meeting documentation? | `prompt/classify_meeting.md` | |
| 5. results (6 types) with source quote | `prompt/extract_items.md` + `definitions/*.md` | `data/items.json`, `data/meetings.json` |
| 6. Situation / Complication / Solution | `prompt/summarize_scs.md` | `data/processed.json` |
| 7. per topic: conflicts, repeats | `prompt/analyze_topic.md` | `data/findings.json` |
| 8. across topics: relations, conflicts, repeats | `prompt/analyze_relations.md` | `data/findings.json` |

Steps 3–6 run per document, 7–8 once per batch over all results of the projects
concerned. Results of different projects are never compared. Every LLM call asks
for JSON that matches a schema (temperature 0), so answers can be parsed reliably. Each
finding carries an `explanation` written by the LLM, shown in the UI.

**Long documents** (`reading.py`): a document that does not fit into `LLM_CONTEXT` is read in
overlapping parts of at most 8,000 characters. Results found twice in an overlap are merged. If
the server reports that it cut the prompt or the answer, the part is halved and asked again.
Whatever stays unread is shown as a percentage in the documents list. Results are written in the
language of the document (`RESULT_LANGUAGE` overrides it), quotes stay as written.

## Modules (`src/bloodhound_f14/`)

| Module | Responsibility |
|--------|----------------|
| `config.py` | all settings from environment variables |
| `paths.py` | project folders and files; loading prompts and definitions |
| `jsonstore.py` | reading and writing lists of records as JSON |
| `multipart.py` | file uploads to the API and to an extractor service |
| `prompts.py` | placeholder rendering (`{{definitions}}`, `{{definition:risk}}`, `{{var}}`) |
| `extract.py` | document → text; built-in and HTTP extractor |
| `llm.py` | Client for the local LLM (Ollama or OpenAI-compatible), cloud guard, status |
| `classify.py` | the LLM steps 3–8 |
| `reading.py` | long documents: parts, merging, language |
| `schemas.py` | JSON schemas of the LLM answers |
| `tracing.py` | optional Langfuse tracing of the LLM calls |
| `pipeline.py` | runs the steps for a batch of documents |
| `items.py` | `Item`, `Meeting`, `Finding` and their JSON files; topic lineage |
| `documents.py` | processed-documents list |
| `store.py` | document store: keep, open, delete (with all derived data) |
| `projects.py` | projects, their documents and the docsi project they are linked to |
| `docsi.py` | sends chosen results to docsi |
| `transfers.py` | what was sent to docsi and what is still open |
| `protocol.py` | template and HTML for protocols written in the UI |
| `translations.py` | these protocols in German and English (rules: `bilingual.py`, storage: `bilingual_texts.py`) |
| `api.py` | FastAPI endpoints (thin layer over the modules above) |
| `timeline_svg.py` | the timeline graphic: SVG and the HTML page around it |
| `timeline_layout.py` | positions of months, lanes and boxes |
| `timeline_palette.py` | labels and colours of the timeline |
| `assets/timeline.js`, `assets/timeline.css` | interactions and style of the timeline |
| `theme.py` | colour scheme of the whole UI |
| `logo.py` | pixel-art dog: logo, sitting and sleeping poses |
| `ui/` | Streamlit pages, see `ui/__init__.py` |
| `demo.py`, `demo_data.py` | writes the sample project / its content |
| `cli.py` | command line entry points |

## Data files (`data/`)

| File | Content |
|------|---------|
| `processed.json` | every processed document: name, date, type, topics, S/C/S summary |
| `meetings.json` | meetings: source document, title, date, topics |
| `items.json` | results: type, text, date, source, topic, quote |
| `findings.json` | conflicts / repeats / relations: kind, topic(s), item ids, explanation |
| `transfers.json` | results sent to docsi: result, project, sent or open, time, error |
| `projects.json` | projects: name, linked docsi project, names of their documents |
| `docsi_projects.json` | the docsi projects listed last |
| `translations.db` | protocols written in the UI: the other language and the lineage of each translation |
| `store/` | the original files |

Item ids are stable hashes of source, type and text, so re-processing a document replaces
its results instead of duplicating them.

Document names are unique across all projects. A document that is in no project shows up under
"No project"; this is also where everything from before projects existed can be found.
