---
name: review-changes
description: Review the current uncommitted changes and summarize risks before committing. Use when the user types /review-changes.
---

1. Run `git status` and `git diff` to see pending changes.
2. Summarize what changed in a few bullets.
3. Flag anything risky: bugs, missing tests, secrets, debug leftovers.
4. Suggest a concise commit message.
