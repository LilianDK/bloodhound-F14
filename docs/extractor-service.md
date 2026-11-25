# Using another text extractor service

bloodhound needs plain text from every document before the LLM can work with it. By default
it uses its own built-in extractor for Confluence HTML exports (`bloodhound_f14/extract.py`).
You can replace it with any HTTP service — for example one that also reads PDF or Word files —
by changing **one setting**.

## Switch

In `.env` next to `docker-compose.yml`:

```env
BLOODHOUND_EXTRACTOR_URL=http://my-extractor:9000/extract
```

Then restart: `docker compose up -d` (no rebuild needed). Without Docker, set the same
environment variable before starting `bloodhound-f14-api`.

Check that it is active: `GET http://localhost:8000/health` shows `"extractor": "<your URL>"`
(or `"built-in"`). Leave the variable empty to go back to the built-in extractor.

> If the service runs on your machine (not in Docker), use
> `http://host.docker.internal:9000/extract` as the URL.

## Contract the service has to fulfil

**Request**

```
POST <BLOODHOUND_EXTRACTOR_URL>
Content-Type: multipart/form-data

file=<the document, with its file name>
```

**Response** (`200`, JSON)

```json
{ "text": "Plain text, one paragraph per line ...", "title": "Optional page title" }
```

- `text` is required. Paragraphs separated by line breaks work best for the LLM.
- `title` is optional; without it the file name is used. It becomes the meeting title on the
  timeline.
- Any other fields are ignored.
- Errors (non-2xx answers, timeouts after 120 s) stop processing of that batch and are
  reported by the API.

The built-in `POST /extract` endpoint of the bloodhound API follows exactly this contract, so
you can also point one bloodhound installation at another one:
`BLOODHOUND_EXTRACTOR_URL=http://other-host:8000/extract`.

## Where it is wired up

- `bloodhound_f14/config.py` reads `BLOODHOUND_EXTRACTOR_URL`.
- `bloodhound_f14/extract.py` → `get_extractor()` returns `HttpExtractor(url)` if it is set,
  otherwise `BuiltinExtractor()`.
- `bloodhound_f14/pipeline.py` calls the extractor for every document.

To add a different kind of extractor in code (e.g. a Python library), write a class with
`__call__(self, path) -> ExtractedText` and return it from `get_extractor()`.
