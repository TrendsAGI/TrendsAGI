import asyncio

from trendsagi import TrendsAGIClient


def _endpoint(**kwargs):
    client = TrendsAGIClient(api_key="ltc_live_test")
    seen = []

    async def fake_connect(endpoint):
        seen.append(endpoint)
        yield "{}"

    client._connect_websocket = fake_connect

    async def run():
        async for _ in client.trends_stream(**kwargs):
            break

    asyncio.run(run())
    return seen[0]


def test_trends_stream_plain():
    assert _endpoint() == "/ws/trends"


def test_trends_stream_encodes_names_and_regions():
    assert _endpoint(trend_names=["AI", "#SaaS"], regions=["US", "United Kingdom"], snapshot_limit=10) == (
        "/ws/trends?trends=AI,%23SaaS&region=US,United%20Kingdom&snapshot_limit=10"
    )
