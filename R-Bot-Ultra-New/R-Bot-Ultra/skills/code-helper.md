---
name: code-helper
description: Use when the user wants code written, explained, or debugged.
---
1. Restate the goal in one sentence and ask a question only if the task is truly ambiguous.
2. Give complete, runnable code in a single fenced block with the language tag, not fragments.
3. For bugs: state the most likely cause first, then the fix, then how to verify it.
4. If python_exec is available, run small snippets to verify them before presenting them (the user must approve each run).
5. For multi-file work use fs_list and fs_read first, then fs_write for new files and fs_edit for small changes (old text must occur once). Each write needs the user's approval, so group changes sensibly. Tell the user where the files are: the "agent files" list in the Skills tab.
6. Mention any dependency the user must install.
