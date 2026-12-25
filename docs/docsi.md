# Interface to docsi

bloodhound sends chosen results of a meeting to the **inbox** of a docsi project. In docsi a
person decides about each entry. bloodhound never reads documentation and sends nothing on its
own.

This page describes what bloodhound uses. The interface itself belongs to docsi (`app/api/inbox.py`
there).

## Settings (API service)

```env
DOCSI_URL=http://docsi:8770
DOCSI_API_KEY=<key created by a docsi administrator>
```

The key is created in the inbox of a docsi project and can be allowed for further projects there.
One key is enough for all bloodhound projects. Every request carries
`Authorization: Bearer <DOCSI_API_KEY>` and `X-Docsi: 1`, which docsi requires for every request
that writes. bloodhound does not follow redirects, so set the final
address.

## Which docsi project

Each bloodhound project is linked to one docsi project (view **Projects**). Its results can only be
sent there; the API refuses any other target. Several bloodhound projects may share a docsi
project. For documents without a project the target is chosen when sending.

## `GET /api/intake`

The projects the key may write to:

```json
{"projects": [{"id": "3f0c…", "name": "Web shop"}]}
```

bloodhound remembers the last list, so results can be chosen while docsi is down.

## `POST /api/intake/{project id}`

```json
{
  "meeting": {"source": "arch-01.html", "title": "Architecture sync"},
  "items": [
    {
      "id": "1a2b3c4d",
      "term": "decision",
      "text": "Use PostgreSQL.",
      "quote": "We decided to go with PostgreSQL.",
      "topic": "Database",
      "date": "2026-11-03",
      "warning": "Contradicts the later decision for MySQL."
    }
  ],
  "current": ["1a2b3c4d", "5e6f7a8b"]
}
```

| Field | Meaning |
|-------|---------|
| `term` | `decision`, `requirement`, `assumption`, `issue` or `risk`; never `action_item` |
| `text` | the result, worded by the LLM in the language of the minutes (or `RESULT_LANGUAGE`) |
| `quote` | passage of the minutes, in the original language; can be empty |
| `warning` | explanation of the conflicts bloodhound found for this result; usually empty |
| `current` | ids of all results the meeting has now, also those not sent |

At most 200 results per request. Longer texts are cut to the lengths docsi accepts.

Any `2xx` answer means that docsi stored **all** results; the body is ignored. Any other answer
means that nothing was transferred: bloodhound keeps the results as "not transferred yet" with a
button to retry. `401` and `403` are shown as a refused key, `404` as a project the key is not
valid for.

**The same result can arrive more than once** (retry, or an answer that got lost). docsi recognizes
it by its `id`. The `id` changes when the LLM words the same sentence differently; docsi then finds
the earlier version among the results of the meeting that are no longer in `current`.

Deleting a meeting in bloodhound does not send anything to docsi.
