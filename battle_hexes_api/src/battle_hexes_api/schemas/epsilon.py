"""Numeric contract shared by creation and saved scripted movement."""

from typing import Annotated

from pydantic import Field


Epsilon = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
