"""Shared logic for chat-app bots (Telegram, Discord): only allow-listed users, one conversation each."""
from .llm import LLMError


class Bridge:
    def __init__(self, agent, db, allowed_ids, label):
        self.agent, self.db, self.label = agent, db, label
        self.allowed = {str(i) for i in allowed_ids}
        self.chats = {}  # shortcut: chat -> conversation map is lost on restart

    def reply(self, chat, text):
        """Return the reply text, or None when the sender is not allowed or the text is empty."""
        chat, text = str(chat), (text or "").strip()
        if not text or chat not in self.allowed:
            return None
        if text == "/new":
            self.chats.pop(chat, None)
            return "New conversation started."
        conv = self.chats.get(chat)
        if conv is None:
            conv = self.chats[chat] = self.db.new_conversation(f"[{self.label}] {text[:40]}")
        try:
            out = self.agent.run(conv, text)
        except LLMError as e:
            return f"Error: {str(e)[:300]}"
        if out["pending_approval"]:
            return "This action requires approval. Please approve it from the web UI Approvals tab."
        return out["reply"][:1900]
