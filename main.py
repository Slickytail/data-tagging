from collections import deque
import logging

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server import datamodel as dm

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# App State
videos: dict[str, dm.Video] = {}
to_be_processed = deque([k for k, v in videos.items() if v.tag is None])
logger.info(f"Got {len(videos)} videos ({len(to_be_processed)} untagged)")

app = FastAPI()

app.mount("/static", StaticFiles(directory="static", html=True), name="static")
app.mount("/media", StaticFiles(directory="media", html=True), name="media")

# bind the main page to /, in addition to the static mounting
@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.post("/tag/{video_id}")
async def tag(video_id, result: dm.TagRequest, response: Response):
    # check that the video exists in `videos`
    if video_id not in videos:
        response.status_code = 400
        return

    # make sure that the video hasn't already been tagged
    if videos[video_id].tag is not None:
        response.status_code = 400
        return

    # remove it from the processing queue
    try:
        to_be_processed.remove(video_id)
    except ValueError:
        response.status_code = 400
        return

    # now we set the tag
    videos[video_id].tag = result.tag

    # should we sync the database or something??


@app.get("/next")
async def next_video() -> dm.NextResponse:
    """
    Returns the id of the first video in the queue, and moves it to the back of the queue.
    """
    remaining = len(to_be_processed)
    if not remaining:
        return dm.NextResponse(remaining=0)
    video = to_be_processed.popleft()
    to_be_processed.append(video)  # move the video to the end of the "serve queue"
    return dm.NextResponse(
        video_id=video, video_url=videos[video].url, remaining=remaining
    )
