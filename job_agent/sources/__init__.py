from __future__ import annotations

from .a16z import A16zSource
from .ashby import AshbySource
from .builtin import BuiltInSource
from .greenhouse import GreenhouseSource
from .lever import LeverSource
from .remoteok import RemoteOKSource


SOURCE_REGISTRY = {
    "a16z": A16zSource,
    "ashby": AshbySource,
    "builtin": BuiltInSource,
    "remoteok": RemoteOKSource,
    "lever": LeverSource,
    "greenhouse": GreenhouseSource,
}
