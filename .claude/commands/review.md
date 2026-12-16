---
description: Independent review of a milestone branch before merge
argument-hint: <milestone-id>
---

Use the milestone-reviewer subagent to review the branch for milestone $1 (milestone/$1-*).
Pass it the milestone id "$1". Don't review the code yourself and don't change any files.
When it finishes, show me the findings table from docs/build/reviews/$1.md and the number of findings per severity.
Finally, briefly summarize everything with the help of examples. Show a visualization of the architecture that was implemented (if any). 