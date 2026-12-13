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
