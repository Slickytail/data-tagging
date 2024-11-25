import asyncio

from typing import Iterable
from collections import deque

import os
import boto3


class S3PreloadCycle:
    def __init__(self, data: Iterable[str], bucket, *, download_dir: str, preload=10):
        self.front = deque()
        self.queue = deque(data)

        self.bucket = bucket
        self.dir = download_dir
        self.preload = preload

        self.s3 = boto3.client("s3")
        os.makedirs(self.dir, exist_ok=True)

        self.fill()

    def next(self) -> str:
        """
        Fetches the next item in the cycle, and moves it to the back.
        """
        item = self.front.popleft()
        # put the item on the back of the deque
        self.queue.append(item)
        return item

    def done(self, item: str):
        """
        When an item has been fully processed. Removes an item from the cycle.
        """
        # the item is probably near the back of the cycle
        try:
            self.queue.remove(item)
        except ValueError:
            # okay, maybe it's actually in the front
            self.front.remove(item)
            # if that didn't throw another error, then we have to preload some new data from the queue
            # todo: make this be async??
            # or honestly just a separate thread
            self.fill()
        # okay cool let's remove the cache on disk
        outpath = os.path.join(self.dir, item)
        if os.path.exists(outpath):
            os.remove(outpath)

    def fill(self):
        while len(self.queue) and len(self.front) < self.preload:
            item = self.queue.popleft()
            self.load(item)
            self.front.append(item)

    def load(self, item):
        outpath = os.path.join(self.dir, item)
        maybe_path = "/".join(item.split("/")[:-1])
        if maybe_path:
            os.makedirs(os.path.join(self.dir, maybe_path), exist_ok=True)
        if not os.path.exists(outpath):
            self.s3.download_file(self.bucket, item, outpath)

    def __len__(self):
        return len(self.front) + len(self.queue)
