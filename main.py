import os
from collections import deque
import logging
import random
import json
import asyncio
import time

from fastapi import FastAPI, Response, BackgroundTasks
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
if os.path.exists("data.json"):
    log.info("Loading data from disk")
    with open("data.json") as f:
        data = json.load(f)
    videos = {x: dm.Video(**v) for x, v in data.items()}
else:
    log.info("Fetching videos from S3")
    video_response = boto3.client("s3").list_objects_v2(
        Bucket=AWS_BUCKET, Prefix="full/", MaxKeys=1000
    )["Contents"]
    video_response = [x["Key"] for x in video_response if x["Key"].endswith(".mp4")]
    random.shuffle(video_response)

    videos = {x: dm.Video(id=x) for x in video_response}

queue = S3PreloadCycle(
    [k for k, v in videos.items() if not v.tag], AWS_BUCKET, download_dir=CACHE_DIR
)
log.info(f"Got {len(videos)} videos ({len(queue)} untagged)")


# create an async task to write data to the disk
async def write_data():
    json_data = {x.id: x.dict() for x in videos.values()}
    with open("data.json", "w") as f:
        json.dump(json_data, f)


app = FastAPI()

app.mount("/static", StaticFiles(directory="static", html=True), name="static")
app.mount("/media", StaticFiles(directory="media", html=True), name="media")


# bind the main page to /, in addition to the static mounting
@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.post("/tag/{video_id:path}")
async def tag(video_id, result: dm.TagRequest, r: Response, bg: BackgroundTasks):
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
    # queue up the background task of writing to disk
    bg.add_task(write_data)


@app.get("/next")
async def next_video(bg: BackgroundTasks) -> dm.NextResponse:
    """
    Returns the id of the first video in the queue, and moves it to the back of the queue.
    """
    remaining = len(queue)
    if not remaining:
        return dm.NextResponse(remaining=0)
    video = queue.next()
    # refill the queue after the request is sent
    bg.add_task(lambda: queue.fill())
    return dm.NextResponse(video_id=video, remaining=remaining)


@app.get("/video/{video_id:path}")
async def get_video(video_id, r: Response):
    # does the video exist?
    if video_id not in videos:
        r.status_code = 404
        return
    # do we have the video downloaded?
    video_path = os.path.join(CACHE_DIR, video_id)
    if not os.path.exists(video_path):
        log.warning("CACHE MISS!")
        # ok, let's download the video from s3
        queue.load(video_id)

    return FileResponse(video_path)
