"""Test the geocoder offline by replacing the Census service with a fake."""

from types import SimpleNamespace

import pytest

import censusbatchgeocoder

HEADER = (
    "id,geocoded_address,is_match,is_exact,returned_address,coordinates,"
    "tiger_line,side,state_fips,county_fips,tract,block"
)
ROWS = [
    {"id": "1", "address": "1 MAIN ST", "city": "TOWN", "state": "CA", "zipcode": "1"},
    {"id": "2", "address": "2 MAIN ST", "city": "TOWN", "state": "CA", "zipcode": "2"},
    {"id": "3", "address": "3 MAIN ST", "city": "TOWN", "state": "CA", "zipcode": "3"},
]


@pytest.fixture
def fake_census(monkeypatch):
    """Replace the network call with one that answers from the request rows.

    Args:
        monkeypatch: The pytest monkeypatch fixture.

    Returns:
        A list that collects the form data of every request made.
    """
    calls = []

    def fake_post(url, headers=None, files=None, data=None):
        calls.append({"url": url, "headers": headers, "data": data})
        lines = files["addressFile"][1].getvalue().splitlines()
        out = []
        for line in lines:
            row_id = line.split(",")[0]
            if row_id == "3":
                out.append(f'"{row_id}","x","No_Match"')
            else:
                out.append(
                    f'"{row_id}","x","Match","Exact","x","-118.5,34.0","1","L",'
                    '"06","037","1","1"'
                )
        return SimpleNamespace(text="\n".join(out) + "\n")

    monkeypatch.setattr(censusbatchgeocoder.requests, "post", fake_post)
    return calls


def test_geocode_parses_coordinates(fake_census):
    result = censusbatchgeocoder.geocode([dict(r) for r in ROWS], pooling=False)
    assert len(result) == 3
    assert result[0]["longitude"] == -118.5
    assert result[0]["latitude"] == 34.0


def test_unmatched_row_has_no_coordinates(fake_census):
    result = censusbatchgeocoder.geocode([dict(r) for r in ROWS], pooling=False)
    assert result[2]["longitude"] is None
    assert result[2]["latitude"] is None


def test_batch_size_splits_requests(fake_census):
    censusbatchgeocoder.geocode([dict(r) for r in ROWS], batch_size=2, pooling=False)
    assert len(fake_census) == 2


def test_payload_and_user_agent(fake_census):
    censusbatchgeocoder.geocode([dict(r) for r in ROWS], pooling=False)
    assert fake_census[0]["data"] == {
        "benchmark": "Public_AR_Current",
        "vintage": "Current_Current",
        "returntype": "locations",
    }
    assert "python-censusbatchgeocoder" in fake_census[0]["headers"]["User-Agent"]
