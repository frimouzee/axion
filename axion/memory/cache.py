import json


class CacheNamespace(dict):
    def get(self, key, default=None):
        return super().get(str(key), default)

    def set(self, key, value):
        self[str(key)] = value


class BotCache:
    def __init__(self):
        self.guilds = CacheNamespace()
        self.automod = CacheNamespace()
        self.antinuke_settings = CacheNamespace()
        self.music = CacheNamespace()
        self.command_access = CacheNamespace()
        self.giveaways_permissions = CacheNamespace()
        self.welcomer_settings = CacheNamespace()
        self.ticket_settings = CacheNamespace()


cache = BotCache()
