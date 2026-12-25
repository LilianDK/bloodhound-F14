# Interface to docsi

bloodhound sends chosen results of a meeting to the **inbox** of a docsi project. In docsi a
person decides about each entry. bloodhound never reads documentation and sends nothing on its
own.

docsi has this inbox since version 0.7.8, on the page "Eingang". The key is created there.

## Settings (API service)

```env
DOCSI_URL=http://docsi:8770
DOCSI_API_KEY=<key created by a docsi administrator>
```

Every request carries `Authorization: Bearer <DOCSI_API_KEY>` and `X-Docsi: 1`. The key belongs to certain
projects and only allows the two requests below. bloodhound does not follow redirects, so set
the final address.

## `GET /api/intake`

The projects the key may write to:

```json
{"projects": [{"id": "3f0c…", "name": "Web shop"}]}
```

bloodhound remembers the last list, so results can be chosen while docsi is down.

## `POST /api/intake/{id}`

```json
{
  "meeting": {"source": "arch-01.html", "title": "Architecture sync"},
  "current": ["1a2b3c4d", "5e6f7a8b"],
  "items": [
    {
      "id": "1a2b3c4d",
      "term": "decision",
      "text": "Use PostgreSQL.",
      "date": "2026-11-03",
      "topic": "Database",
      "quote": "We decided to go with PostgreSQL.",
      "warning": "Contradicts the later decision for MySQL."
    }
  ]
}
```

| Field | Meaning |
|-------|---------|
| `current` | ids of all results the meeting has now, so docsi can tell a new wording from a new result |
| `term` | `decision`, `requirement`, `assumption`, `issue` or `risk`; never `action_item` |
| `text` | the result, worded by the LLM (`RESULT_LANGUAGE`) |
| `quote` | passage of the minutes, in the original language; can be empty |
| `warning` | the conflicts bloodhound found for this result; usually empty |

At most 200 results per request, bloodhound sends more in several requests.

Any `2xx` answer means that docsi stored **all** results; the body is ignored. Any other answer
means that nothing was transferred: bloodhound keeps the results as "not transferred yet" with a
button to retry. `401` and `403` are shown as a refused key.

**The same result can arrive more than once** (retry, or an answer that got lost), so docsi has to
recognize it by `meeting.source` and `quote`, or by `text` if the quote is empty. `id` is not
enough: it changes as soon as the LLM words the same sentence differently.

Deleting a meeting in bloodhound does not send anything to docsi.
