"""Spatial strategy (#843): the contract, the gate and the geocoder that must be able to say no.

These tests are synthetic on purpose. No coordinate in this file refers to a real place, no request leaves the
machine, and the "remote" geocoder is a counter with a canned answer — which is the only way to prove that the
restricted branch never calls it.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.geo.geocoding import (
    Gazetteer,
    GeocodeCache,
    GeocoderError,
    GeocodingService,
    normalise_label,
)
from laclaugpt_data_analysis.geo.mentions import (
    LocationMention,
    assign_role,
    location_mentions,
    resolve_mentions,
)
from laclaugpt_data_analysis.geo.models import (
    Geometry,
    LocationCandidate,
    SpatialDataset,
    SpatialEdge,
    SpatialFeature,
    SpatialNode,
    TemporalExtent,
)
from laclaugpt_data_analysis.geo.settings import GeocodingSettings, SpatialSettings

POINT = Geometry(wkt="POINT (24.94 60.17)", crs="EPSG:4326", geometry_type="Point")


def feature(**overrides) -> SpatialFeature:
    payload = {
        "feature_id": "place:helsinki",
        "label": "Helsinki",
        "role": "event_location",
        "geometry": POINT,
        "precision": "locality",
        "evidence": ["ev-1"],
    }
    payload.update(overrides)
    return SpatialFeature(**payload)


# --- models ---------------------------------------------------------------------------------------


def test_a_coordinate_without_evidence_is_refused() -> None:
    with pytest.raises(ValidationError, match="guess"):
        feature(evidence=[])


def test_a_located_feature_must_state_its_precision() -> None:
    with pytest.raises(ValidationError, match="precision"):
        feature(precision="unknown")


def test_an_unresolved_feature_must_not_claim_a_precision() -> None:
    unresolved = feature(geometry=None, precision="unknown")
    assert unresolved.is_located is False
    with pytest.raises(ValidationError, match="unresolved"):
        feature(geometry=None, precision="locality")


def test_geometry_type_must_match_the_wkt() -> None:
    with pytest.raises(ValidationError, match="does not match"):
        Geometry(wkt="POINT (1 2)", crs="EPSG:4326", geometry_type="LineString")


def test_an_edge_geometry_is_never_a_point() -> None:
    with pytest.raises(ValidationError, match="line"):
        SpatialEdge(edge_id="e1", source="a", target="b", relation="funds", geometry=POINT)


def test_schematic_edge_is_visible_and_not_a_route() -> None:
    edge = SpatialEdge(edge_id="e1", source="a", target="b", relation="funds")
    assert edge.is_schematic is True
    line = Geometry(
        wkt="LINESTRING (24.9 60.1, 25.0 60.2)", crs="EPSG:4326", geometry_type="LineString"
    )
    assert (
        SpatialEdge(
            edge_id="e2", source="a", target="b", relation="cable", geometry=line
        ).is_schematic
        is False
    )


def test_temporal_kinds_enforce_their_own_shape() -> None:
    with pytest.raises(ValidationError, match="no end date"):
        TemporalExtent(kind="ongoing", start="2024-01-01T00:00:00", end="2024-06-01T00:00:00")
    with pytest.raises(ValidationError, match="unknown date"):
        TemporalExtent(kind="unknown", start="2024-01-01T00:00:00")
    with pytest.raises(ValidationError, match="instant"):
        TemporalExtent(kind="instant", start="2024-01-01T00:00:00", end="2024-02-01T00:00:00")
    ongoing = TemporalExtent(kind="ongoing", start="2024-01-01T00:00:00", precision="day")
    assert ongoing.is_open_ended


def test_a_dataset_refuses_a_dangling_edge_but_keeps_an_unmapped_node() -> None:
    dataset = SpatialDataset(
        project_id="ai26",
        nodes=[
            SpatialNode(node_id="place:helsinki", kind="location", feature_id="place:helsinki"),
            SpatialNode(node_id="actor:ministry", kind="institution"),
        ],
        features=[feature()],
        edges=[
            SpatialEdge(
                edge_id="e1", source="place:helsinki", target="actor:ministry", relation="hosts"
            )
        ],
    )
    dataset.validate_references()
    report = dataset.missing_location_report()
    assert report["nodes_unmapped"] == 1
    assert report["unmapped_node_ids"] == ["actor:ministry"]
    assert report["features_located"] == 1

    broken = SpatialDataset(
        project_id="ai26",
        nodes=[SpatialNode(node_id="place:helsinki", kind="location")],
        edges=[SpatialEdge(edge_id="e", source="place:helsinki", target="nobody", relation="x")],
    )
    with pytest.raises(ValueError, match="undeclared"):
        broken.validate_references()


def test_multiple_roles_for_one_place_are_allowed() -> None:
    dataset = SpatialDataset(
        project_id="ai26",
        features=[
            feature(feature_id="place:helsinki", role="headquarters"),
            feature(feature_id="place:helsinki-venue", role="event_location"),
        ],
    )
    assert {item.role for item in dataset.features} == {"headquarters", "event_location"}


# --- settings -------------------------------------------------------------------------------------


def test_settings_are_disabled_by_default_and_map_visible() -> None:
    settings = SpatialSettings()
    assert settings.analysis_enabled is False
    assert settings.map_visible is True
    assert settings.geocoding.remote_allowed is False


def test_enabling_analysis_requires_a_project() -> None:
    with pytest.raises(ValidationError, match="project_id"):
        SpatialSettings(analysis_enabled=True)


def test_unknown_setting_key_is_rejected() -> None:
    with pytest.raises(ValidationError):
        SpatialSettings.model_validate({"geocoding": {"remote_alowed": True}})


def test_shipped_example_is_disabled_and_loads() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    path = (
        root
        / "analytical_strategies"
        / "spatial_discursive_material_analysis"
        / "settings.example.json"
    )
    settings = SpatialSettings.load(path)
    assert settings.analysis_enabled is False
    assert settings.project_id == "ai26"
    assert settings.map.tiles is None
    assert settings.crs.distance == "EPSG:3067"


# --- geocoding ------------------------------------------------------------------------------------


class CountingGeocoder:
    name = "fake"
    version = "test-1"

    def __init__(
        self, answer: list[LocationCandidate] | None = None, error: Exception | None = None
    ):
        self.answer = answer if answer is not None else []
        self.error = error
        self.calls = 0

    def geocode(self, query: str) -> list[LocationCandidate]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.answer


def _service(tmp_path, remote, *, gazetteer: Gazetteer | None = None, remote_allowed: bool = True):
    settings = GeocodingSettings(
        provider="nominatim",
        remote_allowed=remote_allowed,
        cache_path=str(tmp_path / "cache.sqlite3"),
    )
    return GeocodingService(
        settings, gazetteer=gazetteer, cache=GeocodeCache(settings.cache_path), remote=remote
    )


def test_offline_gazetteer_resolves_and_attributes_itself(tmp_path) -> None:
    path = tmp_path / "gazetteer.json"
    path.write_text(
        json.dumps(
            {
                "places": [
                    {
                        "label": "Testville",
                        "aliases": ["Test City"],
                        "lon": 10.5,
                        "lat": 60.1,
                        "precision": "locality",
                        "country": "FI",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    service = _service(tmp_path, CountingGeocoder(), gazetteer=Gazetteer.from_json(path))
    outcome = service.resolve("test city", feature_id="place:testville", evidence=["ev-9"])
    assert outcome.status == "resolved"
    assert outcome.feature is not None
    assert outcome.feature.geometry.wkt == "POINT (10.5 60.1)"
    assert outcome.feature.provider == "offline_gazetteer"
    assert outcome.feature.review_status == "proposed"


def test_two_candidates_abstain_instead_of_picking_the_first(tmp_path) -> None:
    path = tmp_path / "ambiguous.json"
    path.write_text(
        json.dumps(
            {
                "places": [
                    {
                        "label": "Helsinki, Finland",
                        "aliases": ["Helsinki"],
                        "lon": 24.94,
                        "lat": 60.17,
                        "precision": "locality",
                        "country": "FI",
                    },
                    {
                        "label": "Helsinki, Illinois",
                        "aliases": ["Helsinki"],
                        "lon": -88.6,
                        "lat": 40.5,
                        "precision": "locality",
                        "country": "US",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    outcome = _service(tmp_path, CountingGeocoder(), gazetteer=Gazetteer.from_json(path)).resolve(
        "Helsinki", feature_id="place:helsinki", evidence=["ev-1"]
    )
    assert outcome.status == "ambiguous"
    assert outcome.feature is None
    assert len(outcome.candidates) == 2


def test_restricted_material_is_never_sent_to_a_remote_geocoder(tmp_path) -> None:
    remote = CountingGeocoder(
        [LocationCandidate(lon=1.0, lat=2.0, label="x", precision="locality")]
    )
    outcome = _service(tmp_path, remote).resolve(
        "Sealed Address", feature_id="place:sealed", sensitivity="restricted", evidence=["ev-2"]
    )
    assert outcome.status == "refused_restricted"
    assert remote.calls == 0


def test_without_permission_the_service_abstains_and_stays_offline(tmp_path) -> None:
    remote = CountingGeocoder(
        [LocationCandidate(lon=1.0, lat=2.0, label="x", precision="locality")]
    )
    outcome = _service(tmp_path, remote, remote_allowed=False).resolve(
        "Unknownplace", feature_id="place:unknown", evidence=["ev-3"]
    )
    assert outcome.status == "abstained"
    assert "not allowed" in outcome.reason
    assert remote.calls == 0


def test_a_resolved_lookup_is_cached_and_not_repeated(tmp_path) -> None:
    remote = CountingGeocoder(
        [
            LocationCandidate(
                lon=2.0, lat=3.0, label="Somewhere", precision="locality", provider="fake"
            )
        ]
    )
    service = _service(tmp_path, remote)
    first = service.resolve("Somewhere", feature_id="place:a", evidence=["ev-4"])
    second = service.resolve("somewhere ", feature_id="place:a", evidence=["ev-4"])
    assert first.status == "resolved" and second.status == "resolved"
    assert remote.calls == 1, "the second call must be served from the cache"


def test_provider_failure_is_reported_not_swallowed(tmp_path) -> None:
    remote = CountingGeocoder(error=GeocoderError("boom"))
    outcome = _service(tmp_path, remote).resolve(
        "Anywhere", feature_id="place:b", evidence=["ev-5"]
    )
    assert outcome.status == "provider_error"
    assert "boom" in outcome.reason


def test_an_empty_answer_is_unresolved_not_a_guess(tmp_path) -> None:
    outcome = _service(tmp_path, CountingGeocoder([])).resolve(
        "Nowhere", feature_id="place:c", evidence=["ev-6"]
    )
    assert outcome.status == "unresolved"
    assert outcome.feature is None


def test_labels_are_normalised_for_caching_and_never_fuzzy_matched() -> None:
    assert normalise_label("  Helsinki,  FINLAND ") == "helsinki finland"
    assert normalise_label("Helsínki") != normalise_label("Helsinki")


# --- mentions -------------------------------------------------------------------------------------

CUES = {"headquarters": ["headquarters", "pääkonttori"], "event_location": ["took place"]}


def test_only_place_like_entities_become_location_mentions() -> None:
    result = {
        "language": "en",
        "mentions": [
            {
                "mention_id": "m1",
                "surface_form": "Helsinki",
                "spacy_label": "GPE",
                "start_offset": 6,
                "end_offset": 14,
            },
            {
                "mention_id": "m2",
                "surface_form": "Marin",
                "spacy_label": "PERSON",
                "start_offset": 30,
                "end_offset": 35,
            },
            {
                "mention_id": "m3",
                "surface_form": "The Ministry",
                "spacy_label": "ORG",
                "start_offset": 40,
                "end_offset": 52,
            },
        ],
    }
    mentions = location_mentions(result)
    assert [item.surface for item in mentions] == ["Helsinki"]
    assert mentions[0].language == "en"


def test_a_cue_proposes_a_role_and_quotes_itself() -> None:
    text = "The company moved its headquarters to Helsinki in 2019."
    mention = LocationMention(
        mention_id="m1",
        surface="Helsinki",
        start=text.index("Helsinki"),
        end=text.index("Helsinki") + 8,
        label="GPE",
    )
    assignment = assign_role(text, mention, CUES)
    assert assignment.role == "headquarters"
    assert assignment.cue == "headquarters"
    assert assignment.confidence == 0.5
    assert assignment.review_status == "proposed"


def test_no_cue_means_mention_with_zero_confidence() -> None:
    text = "Helsinki is mentioned here."
    mention = LocationMention(mention_id="m1", surface="Helsinki", start=0, end=8, label="GPE")
    assignment = assign_role(text, mention, CUES)
    assert assignment.role == "mention"
    assert assignment.confidence == 0.0
    assert assignment.review_status == "abstained"


class TwoIds:
    def candidates(self, surface: str, *, language: str = "") -> list[str]:
        return ["place:helsinki-fi", "place:helsinki-us"]


class OneId:
    def candidates(self, surface: str, *, language: str = "") -> list[str]:
        return ["place:helsinki"]


def _mentions() -> list[LocationMention]:
    return [
        LocationMention(
            mention_id="m1",
            surface="Helsinki",
            start=0,
            end=8,
            label="GPE",
            evidence_id="ev-1",
            language="en",
        )
    ]


def test_an_ambiguous_resolution_keeps_both_candidates() -> None:
    resolved, unresolved = resolve_mentions(_mentions(), {}, TwoIds())
    assert resolved == []
    assert len(unresolved) == 1
    assert unresolved[0].alternatives == ["place:helsinki-fi", "place:helsinki-us"]
    assert "ambiguous" in unresolved[0].notes[0]


def test_a_single_resolution_carries_evidence() -> None:
    resolved, unresolved = resolve_mentions(_mentions(), {}, OneId())
    assert unresolved == []
    assert resolved[0].feature_id == "place:helsinki"
    assert resolved[0].evidence == ["ev-1", "m1"]


# --- reuse of the Stage 0 layer (#841) ------------------------------------------------------------


def test_stage0_registry_places_are_reused_without_minting_ids() -> None:
    from laclaugpt_data_analysis.geo.mentions import (
        Stage0Resolver,
        location_mentions_from_registry,
    )
    from laclaugpt_data_analysis.stage0.entities import Entity, EntityRegistry, match_entities

    registry = EntityRegistry(
        [
            Entity(
                canonical_id="place:helsinki",
                label="Helsinki",
                aliases=("Helsingfors",),
                entity_type="place",
            ),
            Entity(
                canonical_id="actor:ministry",
                label="Ministry",
                entity_type="institution",
            ),
        ]
    )
    text = "The Ministry met in Helsinki and Helsingfors was cold."
    mentions = location_mentions_from_registry(text, registry)
    assert [mention.surface for mention in mentions] == ["Helsinki", "Helsingfors"]
    assert {mention.label for mention in mentions} == {"LOC"}

    resolver = Stage0Resolver(match_entities(text, registry))
    assert resolver.candidates("Helsinki") == ["place:helsinki"]
    resolved, unresolved = resolve_mentions(mentions, {}, resolver)
    assert unresolved == []
    assert {reference.feature_id for reference in resolved} == {"place:helsinki"}
    assert sorted(resolved[0].mention_ids) == ["m0", "m1"]


def test_an_unresolved_stage0_record_returns_its_alternatives() -> None:
    from laclaugpt_data_analysis.geo.mentions import Stage0Resolver

    resolver = Stage0Resolver(
        [
            {
                "canonical_id": "place:helsinki-fi",
                "surface": "Helsinki",
                "start": 0,
                "end": 8,
                "method": "alias",
                "score": 1.0,
                "alternatives": [["place:helsinki-us", 1.0]],
                "resolved": False,
            }
        ]
    )
    assert resolver.candidates("helsinki") == ["place:helsinki-us"]
    assert resolver.candidates("Tampere") == []
