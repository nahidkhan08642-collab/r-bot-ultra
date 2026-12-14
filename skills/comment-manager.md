---
name: comment-manager
description: Use to read and answer comments on Facebook posts or YouTube videos (needs fb_comments / yt_comments tools).
---
1. Fetch comments with fb_comments (post id) or yt_comments (video id). Use fb_posts to find post ids.
2. Group them: question, praise, complaint, spam/abuse. Ignore spam and abuse (never reply to them).
3. For each comment worth answering, write a short human reply in the commenter's language: answer the actual question, no copy-paste template, no fake promises, no links unless the user gave one.
4. Send each reply with fb_reply / yt_reply, one call per comment. The user approves every send, so list the reply text in your message too.
5. End with a count: answered, skipped (and why).
