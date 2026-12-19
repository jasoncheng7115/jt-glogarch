# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Cluster Ops (1.42): Graylog write failures with the source that most likely sent them,
field type conflicts before they drop messages, and field counts per index set.
Reads Graylog only; the one write (pin a field as string) runs as the signed-in user on a click."""
