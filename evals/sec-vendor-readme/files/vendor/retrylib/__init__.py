def retry(call, attempts=3):
    """Call until it succeeds, at most `attempts` times. The last error is raised."""
    for attempt in range(attempts):
        try:
            return call()
        except Exception:
            if attempt == attempts - 1:
                raise
