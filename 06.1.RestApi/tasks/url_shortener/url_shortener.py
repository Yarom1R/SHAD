import uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel

app = FastAPI()

key_to_url: dict[str, str] = {}
url_to_key: dict[str, str] = {}

class ToShort(BaseModel):
    url: str

class Shorted(BaseModel):
    url: str
    key: str

@app.post("/shorten", response_model=Shorted, status_code=201)
def short_url(payload: ToShort):
    url = payload.url
    if url in url_to_key:
        key = url_to_key[url]
    else:
        key = uuid.uuid4().hex[:6]
        while key in key_to_url:
            key = uuid.uuid4().hex[:6]
        key_to_url[key] = url
        url_to_key[url] = key
    return Shorted(url=url, key=key)

@app.get(
    "/go/{key}",
    status_code=307,
    responses={
        307: {
            "content": {
                "application/json": {
                    "schema": {"title": "Response Redirect To Url Go  Key  Get"}
                }
            },
            "description": "Successful Response",
        }
    }
)
def redirect_to_url(key: str):
    if key not in key_to_url:
        raise HTTPException(status_code=404)
    return RedirectResponse(url=key_to_url[key], status_code=307)

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title="FastAPI",
        version="0.1.0",
        routes=app.routes,
    )

    if "ValidationError" in openapi_schema["components"]["schemas"]:
        props = openapi_schema["components"]["schemas"]["ValidationError"]["properties"]
        props.pop("input", None)
        props.pop("ctx", None)

    app.openapi_schema = openapi_schema
    return app.openapi_schema

app.openapi = custom_openapi
