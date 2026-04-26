from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel, Field
from typing import List, Optional
import secrets

app = FastAPI()

USERS = {}
TRACKS = {}
TRACKS_COUNT = 0

class User(BaseModel):
    name: str
    age: int

class Track(BaseModel):
    name: str
    artist: str
    year: Optional[int] = None
    genres: List[str] = Field(default_factory=list)

def get_token_header(x_token: Optional[str] = Header(None, alias="x-token")):
    if x_token is None:
        raise HTTPException(status_code=401, detail="Missing token")
    if x_token not in USERS:
        raise HTTPException(status_code=401, detail="Incorrect token")
    return x_token

@app.post("/api/v1/registration/register_user")
def register_user(user: User):
    token = secrets.token_hex(20)
    USERS[token] = user
    return {"token": token}

@app.get("/api/v1/tracks/all")
def get_all_tracks(token: str = Depends(get_token_header)):
    return list(TRACKS.values())

@app.get("/api/v1/tracks/search")
def search_tracks(
    name: Optional[str] = None,
    artist: Optional[str] = None,
    token: str = Depends(get_token_header)
):
    if name is None and artist is None:
        raise HTTPException(status_code=422, detail="You should specify at least one search argument")

    results = []
    for t_id, track in TRACKS.items():
        match_name = (name == track.name) if name else True
        match_artist = (artist == track.artist) if artist else True

        if match_name and match_artist:
            results.append(t_id)

    return {"track_ids": results}

@app.post("/api/v1/tracks/add_track", status_code=201)
def add_track(track: Track, token: str = Depends(get_token_header)):
    global TRACKS_COUNT
    TRACKS_COUNT += 1
    TRACKS[TRACKS_COUNT] = track
    return {"track_id": TRACKS_COUNT}

@app.get("/api/v1/tracks/{track_id}")
def get_track(track_id: int, token: str = Depends(get_token_header)):
    if track_id not in TRACKS:
        raise HTTPException(status_code=404, detail="Invalid track_id")

    track = TRACKS[track_id]
    return {"name": track.name, "artist": track.artist}

@app.delete("/api/v1/tracks/{track_id}")
def delete_track(track_id: int, token: str = Depends(get_token_header)):
    if track_id not in TRACKS:
        raise HTTPException(status_code=404, detail="Invalid track_id")

    TRACKS.pop(track_id)
    return {"status": "track removed"}
