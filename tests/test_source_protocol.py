"""The photo-source protocol (astro_id/sources/base.py) on both Facet clients, and the SyncContext seam."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from astro_id.facet import sync as S
from astro_id.facet.client import FacetClient, connect
from astro_id.facet.ledger import Ledger, library_key
from astro_id.sources import CORE, OPTIONAL, FacetError, feature_on, missing
from astro_id.sources import base as B
from fake_facet import FakeFacet
from fake_facet_mcp import ASTRO_TOOLS
from test_facet_addon import TOKEN, photos


@pytest.fixture()
def fake():
    with FakeFacet(photos()) as f:
        yield f


@pytest.fixture()
def mcp_fake():
    with FakeFacet(photos(), addon_token=TOKEN, mcp_tools=ASTRO_TOOLS) as f:
        yield f


def test_facet_error_is_the_one_error_type():
    from astro_id.facet import client

    assert FacetError is client.FacetError and B.FacetError is client.FacetError


def test_feature_on_defaults():
    assert feature_on({}, "tags") and feature_on({}, "gps")
    assert not feature_on({}, "albums") and not feature_on({}, "annotations_put")
    assert not feature_on({"tags": False}, "tags") and feature_on({"albums": True}, "albums")


def test_api_client_meets_the_protocol(fake):
    c = FacetClient(fake.url + "/", edition_password="pw")
    feats = c.features()
    assert missing(c, feats) == []
    assert c.kind == "facet" and c.name == "Facet"
    assert c.key == library_key(fake.url) and c.key == fake.url.lower()
    assert c.can_write is True and FacetClient(fake.url).can_write is False
    assert feats["albums"] is True and isinstance(c.albums(), list)


def test_mcp_client_meets_the_protocol(mcp_fake):
    c = connect(mcp_fake.url, token=TOKEN)
    feats = c.features()
    assert missing(c, feats) == []
    assert c.kind == "facet" and c.name == "Facet"
    assert c.key == library_key(mcp_fake.url) and c.can_write is True
    assert feats["albums"] is ("list_albums" in ASTRO_TOOLS)


def test_missing_names_core_and_switched_on_groups():
    bare = SimpleNamespace()
    assert set(missing(bare, {})) == set(CORE) | set(OPTIONAL["tags"])     # tags count as on when absent
    assert set(missing(bare, {"tags": False, "albums": True})) == set(CORE) | {"albums"}


def test_sync_library_comes_from_the_source_key(fake, tmp_path):
    led = Ledger(tmp_path / "l.sqlite")
    c = FacetClient(fake.url, edition_password="pw")
    assert S.SyncContext(client=c, ledger=led).prepare().library == library_key(fake.url)   # unchanged for Facet

    class Keyed(FacetClient):
        key = "other-library"
    k = Keyed(fake.url, edition_password="pw")
    assert S.SyncContext(client=k, ledger=led).prepare().library == "other-library"

    class NoKey:                     # an old-style client without ``key``: keyed by URL as before
        url = fake.url + "/"

        def server_version(self):
            return "x"

        def features(self):
            return {}
    assert S.SyncContext(client=NoKey(), ledger=led, annotations=False).prepare().library == library_key(fake.url)
    led.close()


def test_standalone_source_without_labels_gets_no_facet_warning(tmp_path):
    class Standalone:
        key, url = "local", ""

        def server_version(self):
            return None

        def features(self):
            return {"standalone": True, "annotations_put": False}
    with Ledger(tmp_path / "l.sqlite") as led:
        ctx = S.SyncContext(client=Standalone(), ledger=led).prepare()
    assert ctx.mode is None and ctx.warnings == [] and ctx.library == "local"
