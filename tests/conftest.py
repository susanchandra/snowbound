"""Shared fixtures. Everything here is synthetic: fictional places, fictional roads."""

import json
from pathlib import Path

import pytest

from src.resolve.aliases import build_alias_table
from src.resolve.network import network_from_dict

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def network_data() -> dict:
    """Raw synthetic network JSON."""
    return json.loads((FIXTURES / "synthetic_network.json").read_text(encoding="utf-8"))


@pytest.fixture
def network(network_data):
    """The synthetic network.

    O - A - B - C - D - F - H      (road R1; B-C is "Test Tunnel")
            |   |       \\- G -/    (D-G-H is road R4: two equally short ways from D to H)
            E   Y                  (B-E is road R2)
        A - X - Y - C              (road R3; X-Y-C is "Test Pass", node Y)
    """
    return network_from_dict(network_data)


@pytest.fixture
def aliases(network):
    """Alias table for the synthetic network."""
    data = json.loads((FIXTURES / "synthetic_aliases.json").read_text(encoding="utf-8"))
    return build_alias_table(network, data)
