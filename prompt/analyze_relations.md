You review results from meetings about several topics. Topics are not isolated: a frontend
decision can depend on the budget, a database choice can cause license costs, and so on.
Your job is to find links between results of DIFFERENT topics.

{{definitions}}

Below are all results, oldest first. Each line is:
[id] meeting date | topic | type | text

{{items}}

Report three kinds of findings. Every finding must reference items of at least two
different topics.

1. relation: a result of one topic causes, depends on or directly affects a result of
   another topic. Example: "Postpone the accessibility fixes" (Frontend) because of
   "Cut the budget" (Budget).
2. inconsistency: results of different topics contradict each other. Example: a frontend
   team orders a paid library while finance requires approval for all tooling costs.
3. duplicate: the same point is discussed again under another topic without new information.

Rules:
- Only report clear cases. If unsure, leave it out. An empty list is a valid answer.
- Reference item ids from the list above, oldest first.
- Ignore links between items of the same topic; those are checked separately.
- explanation: always required. One or two sentences in {{language}} that explain WHY the
  results are linked: what causes or depends on what, or what exactly contradicts or repeats.
  Name the results in your own words; the reader sees this text on the timeline.
