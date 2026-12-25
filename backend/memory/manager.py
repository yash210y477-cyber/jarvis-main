from config.caller import user_scope
from memory import db
from memory.memory import Memory
from memory.storage import Storage, data_dir, user_data_dir


class MemoryManager:

    def __init__(self, memory=None):

        self._default = memory or Memory()

        # One database per logged-in member, opened on first use.
        self._scoped = {}

    @property
    def memory(self):
        """The memory of whoever is asking: main account or one member."""

        scope = user_scope()

        if not scope:
            return self._default

        key = (scope, str(data_dir()))

        found = self._scoped.get(key)

        if found is None:
            # TiDB Cloud: the storage picks this account's tables itself.
            if db.tidb_enabled():
                found = Memory(Storage())
            else:
                found = Memory(Storage(user_data_dir() / "jarvis.db"))
            self._scoped[key] = found

        return found

    @memory.setter
    def memory(self, value):
        self._default = value

    @property
    def profile(self):
        """Profile of whoever is asking."""

        return self.memory.profile

    # -----------------------------
    # Conversation
    # -----------------------------

    def add_user_message(self, message: str):

        self.memory.remember_conversation("user", message)

    def add_assistant_message(self, message: str):

        self.memory.remember_conversation("assistant", message)

    def get_messages(self):

        return self.memory.recent_conversation(limit=100000)

    def message_count(self) -> int:

        return self.memory.message_count()

    # -----------------------------
    # Chat history (dated)
    # -----------------------------

    def chats(self, limit: int = 60) -> list:

        return self.memory.chats(limit)

    def chat_messages(self, chat_id) -> list:

        return self.memory.chat_messages(chat_id)

    def start_chat(self, title: str = "") -> int:

        return self.memory.start_chat(title)

    def delete_chat(self, chat_id) -> bool:

        return self.memory.delete_chat(chat_id)

    def trim_messages(self, keep: int) -> int:

        return self.memory.trim_conversation(keep)

    def clear_messages(self):

        self.memory.conversation.clear()

    # -----------------------------
    # Profile
    # -----------------------------

    def remember(self, key: str, value: str):

        return self.memory.remember(key, value)

    def recall(self, key: str):

        return self.memory.recall(key)

    def get_profile(self):

        return self.memory.profile.get_profile()

    def all_facts(self):

        return self.memory.all_facts()

    def forget(self, key: str):

        return self.memory.forget(key)

    # -----------------------------
    # Free-form notes
    # -----------------------------

    def add_note(self, text: str):

        return self.memory.add_note(text)

    def notes(self):

        return self.memory.notes()

    def delete_note(self, index: int):

        return self.memory.delete_note(index)

    # -----------------------------
    # Utility
    # -----------------------------

    def stats(self):

        return self.memory.stats()

    def clear(self):

        self.memory.reset()
