---
name: social-posting
description: Use to write and publish a Facebook page post (text, link, image or video URL) with fb_post.
---
1. Ask (ask_user) which page if several are configured and the topic is unclear; otherwise use the first page.
2. Write the post: a hook in the first line, 2-4 short lines, one clear call to action, at most 3 hashtags. Use the user's language.
3. Only post original or properly licensed content. Do not repost other people's videos or images as your own.
4. Media must be a public https URL. Call fb_post; the user approves before it is sent.
5. Report the returned post id. If the tool returns an error, show it as is; do not retry blindly.
