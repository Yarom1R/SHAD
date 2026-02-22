from aiohttp import web
import aiohttp
from yarl import URL

async def proxy_handler(request: web.Request) -> web.Response:
    """
    Check request contains http url in query args:
        /fetch?url=http%3A%2F%2Fexample.com%2F
    and trying to fetch it and return body with http status.
    If url passed without scheme or is invalid raise 400 Bad request.
    On failure raise 502 Bad gateway.
    :param request: aiohttp.web.Request to handle
    :return: aiohttp.web.Response
    """
    #type: ignore
    raw_url = request.query.get("url")
    if raw_url is None:
        raise web.HTTPBadRequest(text="No url to fetch")

    try:
        url = URL(raw_url)
    except Exception:
        raise web.HTTPBadRequest(text="Invalid url")

    if not url.scheme:
        raise web.HTTPBadRequest(text="Empty url scheme")

    if url.scheme not in ("http", "https"):
        raise web.HTTPBadRequest(text=f"Bad url scheme: {url.scheme}")

    session: aiohttp.ClientSession = request.app["session"]

    try:
        async with session.get(url) as resp:
            body = await resp.read()
            return web.Response(
                body=body,
                status=resp.status,
                #type: ignore
                headers=resp.headers,
            )
    except Exception:
        raise web.HTTPBadGateway()


async def setup_application(app: web.Application) -> None:
    """
    Setup application routes and aiohttp session for fetching
    :param app: app to apply settings with
    """
    app["session"] = aiohttp.ClientSession()
    app.router.add_get("/fetch", proxy_handler)


async def teardown_application(app: web.Application) -> None:
    """
    Application with aiohttp session for tearing down
    :param app: app for tearing down
    """
    await app["session"].close()
