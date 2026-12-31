"""Test the geocoder offline by replacing the Census service with a fake."""

from unittest.mock import Mock

import pytest
import requests

import censusbatchgeocoder

pytestmark = pytest.mark.component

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
        response = requests.Response()
        response.status_code = 200
        response._content = ("\n".join(out) + "\n").encode()
        return response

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


def test_custom_benchmark_and_vintage_in_payload(fake_census):
    """Forward custom Census settings in the request payload.

    Args:
        fake_census: The fake Census service and its recorded requests.
    """
    censusbatchgeocoder.geocode(
        [dict(ROWS[0])],
        benchmark="Public_AR_Census2020",
        vintage="Census2010_Census2020",
        return_type="geographies",
        pooling=False,
    )
    assert fake_census[0]["data"] == {
        "benchmark": "Public_AR_Census2020",
        "vintage": "Census2010_Census2020",
        "returntype": "geographies",
    }


@pytest.mark.parametrize("pooling", [False, True])
def test_connection_error_propagates(monkeypatch, pooling):
    """Surface connection failures with or without parallel requests.

    Args:
        monkeypatch: The pytest monkeypatch fixture.
        pooling: Whether to use parallel requests.
    """
    monkeypatch.setattr(
        censusbatchgeocoder.requests,
        "post",
        Mock(side_effect=requests.ConnectionError("Census unavailable")),
    )
    with pytest.raises(requests.ConnectionError, match="Census unavailable"):
        censusbatchgeocoder.geocode([dict(ROWS[0])], pooling=pooling)


@pytest.mark.component
@pytest.mark.parametrize("pooling", [False, True])
@pytest.mark.parametrize("status_code", [400, 503])
def test_http_error_propagates(monkeypatch, pooling, status_code):
    """Surface the HTTP status and response instead of parsing an error as CSV.

    Args:
        monkeypatch: The pytest monkeypatch fixture.
        pooling: Whether to use parallel requests.
        status_code: The Census response's HTTP status.
    """
    response = requests.Response()
    response.status_code = status_code
    response.url = censusbatchgeocoder.Geocoder.URL
    response._content = b"Service unavailable"
    monkeypatch.setattr(
        censusbatchgeocoder.requests, "post", Mock(return_value=response)
    )
    with pytest.raises(requests.HTTPError, match=str(status_code)) as error:
        censusbatchgeocoder.geocode([dict(ROWS[0])], pooling=pooling)
    assert error.value.response is response
    assert error.value.response.status_code == status_code


@pytest.mark.component
@pytest.mark.parametrize("pooling", [False, True])
def test_successful_response_is_parsed(fake_census, pooling):
    """Parse a successful response with or without parallel requests.

    Args:
        fake_census: The fake Census service and its recorded requests.
        pooling: Whether to use parallel requests.
    """
    result = censusbatchgeocoder.geocode([dict(ROWS[0])], pooling=pooling)
    assert result[0]["id"] == "1"
    assert result[0]["latitude"] == 34.0
    assert result[0]["longitude"] == -118.5
    assert len(fake_census) == 1
