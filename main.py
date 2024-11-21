import os
from collections import deque
import logging

from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import boto3

from server import datamodel as dm
from server.preloadqueue import S3PreloadCycle

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

# App State
CACHE_DIR = "media/cache"
AWS_BUCKET = "flim-video"
# fetch a list of items from s3
log.info("Fetching videos from S3")
video_response = boto3.client("s3").list_objects_v2(
    Bucket=AWS_BUCKET, Prefix="full/", MaxKeys=12
)["Contents"]
video_response = [x["Key"] for x in video_response if x["Key"].endswith(".mp4")]

videos: dict[str, dm.Video] = {x: dm.Video(id=x) for x in video_response}
queue = S3PreloadCycle(
    [k for k, v in videos.items() if not v.tag], AWS_BUCKET, download_dir=CACHE_DIR
)
log.info(f"Got {len(videos)} videos ({len(queue)} untagged)")

app = FastAPI()

app.mount("/static", StaticFiles(directory="static", html=True), name="static")
app.mount("/media", StaticFiles(directory="media", html=True), name="media")


# bind the main page to /, in addition to the static mounting
@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.post("/tag/{video_id:path}")
async def tag(video_id, result: dm.TagRequest, r: Response):
    # check that the video exists in `videos`
    if video_id not in videos:
        r.status_code = 400
        return

    # make sure that the video hasn't already been tagged
    if videos[video_id].tag is not None:
        r.status_code = 400
        return

    # remove it from the processing queue
    try:
        queue.done(video_id)
    except ValueError:
        r.status_code = 400
        return

    # now we set the tag
    videos[video_id].tag = result.tag
    # remove the local video file
    video_path = f"media/cache/{video_id}"
    if os.path.exists(video_path):
        os.remove(video_path)


@app.get("/next")
async def next_video() -> dm.NextResponse:
    """
    Returns the id of the first video in the queue, and moves it to the back of the queue.
    """
    remaining = len(queue)
    if not remaining:
        return dm.NextResponse(remaining=0)
    video = queue.next()
    return dm.NextResponse(video_id=video, remaining=remaining)


@app.get("/video/{video_id:path}")
async def get_video(video_id, r: Response):
    # does the video exist?
    if video_id not in videos:
        r.status_code = 404
        return
    # do we have the video downloaded?
    video_path = f"media/cache/{video_id}"
    if not os.path.exists(video_path):
        # ok, let's download the video from s3
        queue.load(video_id)

    return FileResponse(video_path)
