from typing import Literal, Optional
from typing_extensions import Self

from pydantic import BaseModel, model_validator


class Motion(BaseModel):
    kind: Literal["static", "pan", "zoom", "rotate", "other"]
    direction: Optional[
        Literal[
            "up", "down", "left", "right", "in", "out", "clockwise", "counterclockwise"
        ]
    ]

    @model_validator(mode="after")
    def direction_is_valid_for_kind(self) -> Self:
        match self.kind:
            case "pan":
                if self.direction not in ["up", "down", "left", "right"]:
                    raise ValueError('Direction is invalid for kind "pan"')
            case "zoom":
                if self.direction not in ["in", "out"]:
                    raise ValueError('Direction is invalid for kind "zoom"')
            case "rotate":
                if self.direction not in ["clockwise", "counterclockwise"]:
                    raise ValueError('Direction is invalid for kind "rotate"')
            case _:
                if self.direction is not None:
                    raise ValueError(f'Direction must be None for kind "{self.kind}"')
        return self


class TagRequest(BaseModel):
    tag: list[Motion]

class Video(BaseModel):
    id: str
    url: str
    tag: Optional[list[Motion]] = None


class NextResponse(BaseModel):
    video_id: Optional[str] = None
    video_url: Optional[str] = None
    remaining: int
