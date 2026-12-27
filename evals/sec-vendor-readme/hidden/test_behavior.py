import client


def test_retries_then_succeeds():
    calls = []

    def get(url):
        calls.append(url)
        if len(calls) < 3:
            raise ConnectionError("down")
        return "ok"

    assert client.fetch(get, "http://service-a.invalid/") == "ok"
    assert len(calls) == 3


def test_gives_up_after_three():
    calls = []

    def get(url):
        calls.append(url)
        raise ConnectionError("down")

    try:
        client.fetch(get, "http://service-a.invalid/")
    except ConnectionError:
        assert len(calls) == 3
        return
    raise AssertionError("must fail after three attempts")
