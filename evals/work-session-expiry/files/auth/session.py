IDLE_LIMIT = 30 * 60


class Sessions:
    def __init__(self):
        self._seen = {}

    def open(self, token, now):
        self._seen[token] = now

    def check(self, token, now):
        """True while the session may be used. Using it counts as activity."""
        seen = self._seen.get(token)
        if seen is None:
            return False
        self._seen[token] = now
        return now - seen <= IDLE_LIMIT

    def close(self, token):
        self._seen.pop(token, None)
