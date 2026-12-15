"""The source classes: their properties, ids, validation, and reading them back from desired properties."""

from typing import ClassVar

import pytest
from pydantic import ValidationError

from beacontower.apiproviders import Entsoe, OpenMeteo, OtherSource, Riksbank, Source, source_class, source_classes
from beacontower.apiproviders import sources as sources_module


def test_the_source_is_a_property_and_there_are_no_tags() -> None:
    assert OpenMeteo(latitude=55.605, longitude=13.0038).properties()["source"] == "openmeteo"
    assert Riksbank().properties() == {"source": "riksbank", "historyDays": 0}
    assert not hasattr(Entsoe(bidding_zone="SE3"), "tags")


def test_open_meteo_properties_leave_out_what_is_not_set() -> None:
    properties = OpenMeteo(latitude=55.605, longitude=13.0038, history_days=30).properties()
    assert properties == {"source": "openmeteo", "historyDays": 30, "latitude": 55.605, "longitude": 13.0038}


def test_open_meteo_variables_are_a_list_property() -> None:
    properties = OpenMeteo(latitude=55.7047, longitude=13.191, variables=("temperature_2m", "precipitation")).properties()
    assert properties["variables"] == ["temperature_2m", "precipitation"]


@pytest.mark.parametrize(
    "fields",
    [
        {"latitude": 91, "longitude": 13.0038},
        {"latitude": 55.605, "longitude": -181},
        {"latitude": 55.605, "longitude": 13.0038, "history_days": 3661},
        {"latitude": 55.605, "longitude": 13.0038, "history_days": -1},
        {"latitude": 55.605, "longitude": 13.0038, "variables": ()},
        {"latitude": 55.605, "longitude": 13.0038, "variables": ("Temperature",)},
        {"lattitude": 55.605, "longitude": 13.0038},
    ],
)
def test_open_meteo_refuses_bad_settings(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        OpenMeteo(**fields)  # type: ignore[arg-type]


def test_default_ids_hold_no_dot() -> None:
    assert OpenMeteo(latitude=55.605, longitude=13.0038).default_instance_id() == "openmeteo-55_6050n-13_0038e"
    # Every Swedish position is north and east; Malmö mirrored gives the s and the w.
    assert OpenMeteo(latitude=-55.605, longitude=-13.0038).default_instance_id() == "openmeteo-55_6050s-13_0038w"
    assert Entsoe(bidding_zone="se3").default_instance_id() == "entsoe-se3-dayaheadprices"
    assert Riksbank().default_instance_id() == "riksbank"


def test_entsoe_zone_is_upper_case_and_checked() -> None:
    assert Entsoe(bidding_zone=" se3 ").properties() == {
        "source": "entsoe",
        "historyDays": 0,
        "biddingZone": "SE3",
        "dataType": "dayAheadPrices",
    }
    with pytest.raises(ValidationError):
        Entsoe(bidding_zone="SE 3")


def test_identity_values_follow_the_identity_settings() -> None:
    assert OpenMeteo(latitude=57.7089, longitude=11.9746, history_days=9).identity_values() == (57.7089, 11.9746)
    assert Entsoe(bidding_zone="SE1").identity_values() == ("SE1", "dayAheadPrices")
    assert Riksbank(history_days=30).identity_values() == ()


def test_properties_are_read_back_into_the_source_class() -> None:
    desired = {"source": "openmeteo", "latitude": 55.605, "longitude": 13.0038, "historyDays": 30, "somethingElse": 1}
    assert Source.from_properties(desired) == OpenMeteo(latitude=55.605, longitude=13.0038, history_days=30)


def test_an_unknown_source_is_read_as_other_source() -> None:
    read = Source.from_properties({"source": "nordpool", "area": "SE3"})
    assert read == OtherSource(source="nordpool", settings={"area": "SE3"})


def test_properties_the_class_cannot_read_are_kept_as_they_are() -> None:
    read = Source.from_properties({"source": "openmeteo", "latitude": 200, "longitude": 13.0038})
    assert read == OtherSource(source="openmeteo", settings={"latitude": 200, "longitude": 13.0038})


def test_a_new_source_registers_itself() -> None:
    class Weatherstation(Source):
        name: ClassVar[str] = "weatherstation"
        model_id: ClassVar[str] = "dtmi:apiproviders_weatherstation;1.2"
        identity: ClassVar[tuple[str, ...]] = ("stationId",)

        station_id: str

    try:
        assert source_class("weatherstation") is Weatherstation
        assert "weatherstation" in source_classes()
        read = Source.from_properties({"source": "weatherstation", "stationId": "52350"})
        assert read == Weatherstation(station_id="52350")
        assert read.properties() == {"source": "weatherstation", "historyDays": 0, "stationId": "52350"}
    finally:
        sources_module._SOURCES.pop("weatherstation")


def test_a_source_name_is_registered_once() -> None:
    with pytest.raises(TypeError, match="already registered"):

        class Again(Source):
            name: ClassVar[str] = "openmeteo"


def test_the_shipped_sources_are_registered() -> None:
    assert list(source_classes()) == ["entsoe", "openmeteo", "riksbank"]
