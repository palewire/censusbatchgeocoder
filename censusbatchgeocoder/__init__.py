"""Geocode batches of addresses with the U.S. Census Geocoding Services API."""

import io
import logging
import multiprocessing
import warnings
from collections.abc import Iterable
from multiprocessing.pool import ThreadPool
from typing import Any, ClassVar, TextIO, TypedDict, Unpack, cast

import agate
import requests

logger = logging.getLogger(__name__)


class GeocoderOptions(TypedDict, total=False):
    """The keyword arguments that `Geocoder` and `geocode` accept."""

    benchmark: str
    vintage: str
    return_type: str
    batch_size: int
    pooling: bool
    id: str
    address: str
    city: str
    state: str | None
    zipcode: str | None
    encoding: str | None
    user_agent: str


class Geocoder:
    """Wrapper on the Census Geocoding Services API batch service.

    Examples:
        >>> geocoder = Geocoder(batch_size=500, pooling=False)
        >>> geocoder.batch_size
        500
    """

    URL = "https://geocoding.geo.census.gov/geocoder/geographies/addressbatch"
    RESULT_HEADER: ClassVar[list[str]] = [
        "id",
        "geocoded_address",
        "is_match",
        "is_exact",
        "returned_address",
        "coordinates",
        "tiger_line",
        "side",
        "state_fips",
        "county_fips",
        "tract",
        "block",
    ]

    def __init__(
        self,
        benchmark: str = "Public_AR_Current",
        vintage: str = "Current_Current",
        return_type: str = "locations",
        batch_size: int = 1000,
        pooling: bool = True,
        id: str = "id",
        address: str = "address",
        city: str = "city",
        state: str | None = "state",
        zipcode: str | None = "zipcode",
        encoding: str | None = None,
        user_agent: str = "python-censusbatchgeocoder (https://github.com/datadesk/python-censusbatchgeocoder)",
    ) -> None:
        """Set up a geocoder.

        Args:
            benchmark: The Census benchmark to geocode against.
            vintage: The Census vintage to geocode against.
            return_type: The Census return type, "locations" or "geographies".
            batch_size: The number of addresses to send in each request.
            pooling: Whether to send requests in parallel threads.
            id: The name of the input column with your unique identifier.
            address: The name of the input column with the street address.
            city: The name of the input column with the city.
            state: The name of the input column with the state, or None.
            zipcode: The name of the input column with the ZIP Code, or None.
            encoding: The text encoding used when reading a file path.
            user_agent: The User-Agent header sent to the Census.

        Examples:
            >>> Geocoder(pooling=False).pooling
            False
        """
        self.benchmark = benchmark
        self.vintage = vintage
        self.return_type = return_type
        self.batch_size = batch_size
        self.pooling = pooling
        self.field_names: dict[str, Any] = {
            "id": id,
            "address": address,
            "city": city,
            "state": state,
            "zipcode": zipcode,
        }
        self.encoding = encoding
        self.agate_options: dict[str, Any] = {}
        self.user_agent = user_agent
        self._warning_stacklevel = 2

    def get_payload(self) -> dict[str, str]:
        """Return the payload to include with the geocoder request.

        Returns:
            The form fields sent to the Census.

        Examples:
            >>> Geocoder().get_payload()["benchmark"]
            'Public_AR_Current'
        """
        return {
            "benchmark": self.benchmark,
            "vintage": self.vintage,
            "returntype": self.return_type,
        }

    def get_response(self, address_file: io.StringIO) -> requests.Response:
        """Return the raw geocoder result for the provided address file.

        Args:
            address_file: A file object holding the CSV of addresses to send.

        Returns:
            The response from the Census service.
        """
        files = {"addressFile": ("batch.csv", address_file, "text/csv")}
        headers = {"User-Agent": self.user_agent}
        logger.debug("Sending request")
        return requests.post(
            self.URL, headers=headers, files=files, data=self.get_payload()
        )

    def get_chunks(self, li: list[Any]) -> Iterable[list[Any]]:
        """Break up the provided list into chunks.

        Args:
            li: The list to split.

        Yields:
            Successive slices of the list, each at most ``batch_size`` long.

        Examples:
            >>> list(Geocoder(batch_size=2).get_chunks([1, 2, 3]))
            [[1, 2], [3]]
        """
        # For item i in a range that is a length of l,
        for i in range(0, len(li), self.batch_size):
            # Create an index range for l of n items:
            end = i + self.batch_size
            yield li[i:end]

    def _handle_chunk(self, chunk: list[dict[str, Any]]) -> None:
        """Geocode the provided chunk and append it to the response file.

        HTTP errors from the Census service propagate as `requests.HTTPError`.

        Args:
            chunk: The input rows to geocode.

        Examples:
            >>> Geocoder(pooling=False)._handle_chunk([])  # doctest: +SKIP
        """
        io_klass = io.StringIO

        # Convert the chunk into a file object again
        chunk_file = io_klass()
        chunk_writer = agate.csv.writer(chunk_file)
        for row_dict in chunk:
            # Start off with the required fields
            row_list = [
                row_dict[self.field_names["id"]],
                row_dict[self.field_names["address"]],
                row_dict[self.field_names["city"]],
            ]

            # Add optional fields, if they are provided
            if self.field_names["state"] is not None:
                row_list.append(row_dict[self.field_names["state"]])
            else:
                row_list.append("")
            if self.field_names["zipcode"] is not None:
                row_list.append(row_dict[self.field_names["zipcode"]])
            else:
                row_list.append("")

            # Write it out to the file object
            chunk_writer.writerow(row_list)

        # Request batch from the API
        request_file = io_klass(chunk_file.getvalue())
        response = self.get_response(request_file)
        response.raise_for_status()

        # Add the response to what we return
        self.response_file.write(response.text)

    def geocode(
        self, string_or_stream: str | TextIO | list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Accept a file object or path with a batch of addresses and geocode it.

        HTTP errors from the Census service propagate as `requests.HTTPError`.

        Args:
            string_or_stream: A file object, a path to a CSV file, or a list of
                dictionaries, one per address.

        Returns:
            The input rows, each combined with the Census results.

        Examples:
            >>> Geocoder(pooling=False).geocode([])
            []
        """
        # Depending on what kind of data has been submitted prepare the file object
        if hasattr(string_or_stream, "read"):
            # This if for file objects
            request_file = cast("TextIO", string_or_stream)
            request_csv = list(agate.csv.DictReader(request_file, **self.agate_options))
        elif isinstance(string_or_stream, str):
            # This is for strings that should be a path leading to a file
            with open(string_or_stream, encoding=self.encoding or None) as request_file:
                request_csv = list(
                    agate.csv.DictReader(request_file, **self.agate_options)
                )
        else:
            # Otherwise we assume it's a list of dictionaries ready to go
            request_csv = string_or_stream

        # The merge drops the response ID and adds two derived fields.
        result_fields = set(self.RESULT_HEADER) - {"id"}
        result_fields.update({"longitude", "latitude"})
        conflicts = {key for row in request_csv for key in row if key in result_fields}
        if conflicts:
            warnings.warn(
                f"Geocoding results will overwrite input fields: {', '.join(sorted(conflicts))}",
                stacklevel=self._warning_stacklevel,
            )

        # Break it into chunks
        request_chunks = list(self.get_chunks(request_csv))

        # Create the string we'll build on the fly as we hit the API and process responses
        self.response_file = io.StringIO()

        # Toss in the header
        self.response_file.write(
            "{}\n".format(",".join(self.RESULT_HEADER)),
        )

        # Loop through the chunks and get results for them one at a time
        if self.pooling:
            cpu_count = multiprocessing.cpu_count()
            logger.debug("Pooling on %s CPUs", cpu_count)
            pool = ThreadPool(processes=cpu_count)
            pool.map(self._handle_chunk, request_chunks)
        else:
            [self._handle_chunk(c) for c in request_chunks]

        # Parse the response file as a CSV
        csv_io_klass = io.StringIO
        csv_file = csv_io_klass(self.response_file.getvalue())

        # Read it back in
        response_list = list(agate.csv.DictReader(csv_file))

        # Merge it with the input file by first making a lookup by id
        response_lookup = {d["id"]: d for d in response_list}

        # Create a new list to store the combined data
        combined_list = []

        # Loop through all of the rows in the request
        for request_row in request_csv:
            # For each one grab the response data
            row_key = "{}".format(request_row[self.field_names["id"]])
            response_row = response_lookup[row_key]

            # Pop the id out of the response since it's already in the request
            del response_row["id"]

            # Parse the latitude and longitude out of the coordinates response
            if response_row["coordinates"]:
                response_row["longitude"], response_row["latitude"] = map(
                    float, response_row["coordinates"].split(",")
                )
            else:
                response_row["longitude"], response_row["latitude"] = None, None

            # Add the response data to the request row
            request_row.update(response_row)

            # Add it to the combined list
            combined_list.append(request_row)

        # Pass it back
        return combined_list


def geocode(
    string_or_stream: str | TextIO | list[dict[str, Any]],
    **kwargs: Unpack[GeocoderOptions],
) -> list[dict[str, Any]]:
    """Accept a file object or path with a batch of addresses and geocode it.

    HTTP errors from the Census service propagate as `requests.HTTPError`.

    Args:
        string_or_stream: A file object, a path to a CSV file, or a list of
            dictionaries, one per address.
        **kwargs: Options passed to `Geocoder`.

    Returns:
        The input rows, each combined with the Census results.

    Examples:
        >>> geocode([], pooling=False)
        []
    """
    obj = Geocoder(**kwargs)
    obj._warning_stacklevel = 3
    return obj.geocode(string_or_stream)
