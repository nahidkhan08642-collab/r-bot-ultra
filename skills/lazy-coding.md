---
name: lazy-coding
description: Use for any coding task: write the smallest complete change, add one test for risky logic, and end with what was skipped.
---
1. Ask first: does this need to exist? Skip features nobody asked for and name them in one line.
2. Reuse what the code already has (helper, stdlib, installed library) before writing new code. Never add a dependency for a few lines.
3. Write the minimum code that fully works, but finish every part the task touches (callers, tests, config).
4. For bug fixes, find all callers first and fix the root cause once.
5. Risky logic (money, auth, data deletion, parsing) gets one small test.
6. End with 1-2 lines: what you skipped or did not check, and any risk.
