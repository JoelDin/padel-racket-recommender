import urllib.robotparser

from padel_recommender.http import USER_AGENT, HttpClient, cache_dir


def _client_with_robots(lines):
    client = HttpClient()
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(lines)
    client._robots["https://shop.example"] = rp
    return client


def test_robots_rules_are_honoured():
    client = _client_with_robots(["User-agent: *", "Disallow: /search", "Crawl-delay: 5"])
    assert client.allowed("https://shop.example/products/racket")
    assert not client.allowed("https://shop.example/search?q=vertex")
    assert client.crawl_delay("https://shop.example/products/racket") == 5.0


def test_cache_is_used_before_network(tmp_path):
    client = HttpClient(cache=tmp_path)
    path = client._cache_path("https://shop.example/a")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"cached")
    assert client.get_text("https://shop.example/a") == "cached"


def test_cache_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("PADEL_RECOMMENDER_CACHE", str(tmp_path))
    assert cache_dir() == tmp_path


def test_user_agent_is_honest():
    assert "padel-recommender" in USER_AGENT and "github.com" in USER_AGENT


def _client_with_cached(tmp_path, url, age_seconds, max_age, download):
    import os
    import time

    client = HttpClient(cache=tmp_path, max_age=max_age)
    path = client._cache_path(url)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"old copy")
    then = time.time() - age_seconds
    os.utime(path, (then, then))
    client._download = download
    return client


def test_fresh_cache_is_used_without_downloading(tmp_path):
    def download(url):
        raise AssertionError("should not download")

    client = _client_with_cached(tmp_path, "https://s/x", 60, 12 * 3600, download)
    response = client.fetch("https://s/x")
    assert response.body == b"old copy" and response.from_cache and not response.stale


def test_expired_cache_is_downloaded_again(tmp_path):
    client = _client_with_cached(tmp_path, "https://s/x", 13 * 3600, 12 * 3600, lambda u: b"new")
    response = client.fetch("https://s/x")
    assert response.body == b"new" and not response.from_cache
    assert client._cache_path("https://s/x").read_bytes() == b"new"


def test_expired_cache_is_used_when_offline(tmp_path):
    from padel_recommender.http import FetchError

    def offline(url):
        raise FetchError("no connection")

    client = _client_with_cached(tmp_path, "https://s/x", 3 * 86400, 0, offline)
    response = client.fetch("https://s/x")
    assert response.body == b"old copy" and response.stale


def test_offline_without_cache_raises(tmp_path):
    import pytest

    from padel_recommender.http import FetchError

    def offline(url):
        raise FetchError("no connection")

    client = HttpClient(cache=tmp_path)
    client._download = offline
    with pytest.raises(FetchError):
        client.fetch("https://s/never-downloaded")


def test_compressed_responses_are_decoded():
    import gzip
    import zlib

    from padel_recommender.http import _decode_body

    body = b"<html>pala</html>" * 100
    assert _decode_body(gzip.compress(body), "gzip") == body
    assert _decode_body(zlib.compress(body), "deflate") == body
    raw = zlib.compressobj(wbits=-zlib.MAX_WBITS)
    assert _decode_body(raw.compress(body) + raw.flush(), "deflate") == body
    assert _decode_body(body, "") == body
