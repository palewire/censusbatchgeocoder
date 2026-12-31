"""Test the geocoder against the real Census service.

Every test here calls the Census geocoding service, so all of them are marked
``live``. Run them with ``make test-live``.
"""

import io
from pathlib import Path

import pytest

import censusbatchgeocoder

pytestmark = pytest.mark.live

THIS_DIR = Path(__file__).resolve().parent
COLUMNS = {
    "id": "Affidavit ID",
    "address": "Street",
    "city": "City",
    "state": "State",
    "zipcode": "Zip",
}


def test_stringio():
    with (THIS_DIR / "small.csv").open() as f:
        sample = io.StringIO(f.read())
    result = censusbatchgeocoder.geocode(sample)
    assert len(result) == 5


def test_path():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "small.csv"))
    assert len(result) == 5


def test_list():
    my_list = [
        {
            "address": "521 SWARTHMORE AVENUE",
            "city": "PACIFIC PALISADES",
            "id": "1",
            "state": "CA",
            "zipcode": "90272-4350",
        },
        {
            "address": "2015 W TEMPLE STREET",
            "city": "LOS ANGELES",
            "id": "2",
            "state": "CA",
            "zipcode": "90026-4913",
        },
    ]
    result = censusbatchgeocoder.geocode(my_list)
    assert len(result) == 2


def test_extra_columns():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "extra.csv"))
    assert [d["metadata_1"] for d in result] == ["foo", "bar", "baz", "bada", "bing"]
    assert [d["metadata_2"] for d in result] == [
        "eenie",
        "meenie",
        "miney",
        "moe",
        "catch a tiger by the toe",
    ]
    assert len(result) == 5


def test_weird_headers():
    result = censusbatchgeocoder.geocode(
        str(THIS_DIR / "weird.csv"),
        id="foo",
        address="bar",
        city="baz",
        state="bada",
        zipcode="boom",
    )
    assert len(result) == 5


def test_wide():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "wide.csv"), **COLUMNS)
    assert len(result) == 10


def test_bom():
    result = censusbatchgeocoder.geocode(
        str(THIS_DIR / "bom.csv"), encoding="utf-8-sig", **COLUMNS
    )
    assert len(result) == 4


def test_no_state_and_zipcode():
    result = censusbatchgeocoder.geocode(
        str(THIS_DIR / "incomplete.csv"), state=None, zipcode=None
    )
    assert len(result) == 5


def test_nopooling():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "small.csv"), pooling=False)
    assert len(result) == 5


def test_batch_size():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "small.csv"), batch_size=2)
    assert len(result) == 5


def test_coordinates():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "small.csv"))
    for row in result:
        assert "latitude" in row
        assert "longitude" in row


def test_big_batch():
    result = censusbatchgeocoder.geocode(str(THIS_DIR / "big.csv"))
    assert len(result) == 1498
