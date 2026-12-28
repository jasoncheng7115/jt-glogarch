# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""config.yaml read and written with libyaml when PyYAML was built with it, else with plain Python.

The same safe loader and the same document either way. With 10,000 own addresses in the file the
plain Python one takes over two seconds for one save (measured), during which the web page waits."""
from __future__ import annotations

import yaml

_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_DUMPER = getattr(yaml, "CDumper", yaml.Dumper)


def load(stream):
    return yaml.load(stream, Loader=_LOADER)    # nosec B506 - a safe loader, C or Python


def dump(data, stream=None):
    return yaml.dump(data, stream, Dumper=_DUMPER, default_flow_style=False, allow_unicode=True, sort_keys=False)
