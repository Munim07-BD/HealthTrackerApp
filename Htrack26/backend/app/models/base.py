from pydantic import BaseModel, ConfigDict


class RequestModel(BaseModel):
    """Base for request bodies: trims surrounding whitespace on every string."""

    model_config = ConfigDict(str_strip_whitespace=True)
