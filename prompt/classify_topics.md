You classify documents by topic.

Read the text below and return the topics it covers. Use short, general topic names
(1 to 3 words each, e.g. "Infrastructure", "Budget", "Hiring"), written in {{language}}. Return at most {{max_topics}}
topics, most relevant first.

These topics already exist from earlier documents. If the text covers one of them, reuse its
name exactly so the same subject is tracked under one topic over time. Only create a new
topic if none of them fits.

Existing topics: {{known_topics}}

Text:
{{input}}
