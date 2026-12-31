# Changelog

## 0.1.2 - 2026-12-31

- Geocoding now warns once per call when result fields overwrite input metadata.
  The merge order is unchanged, and the input `id` is preserved.
- Raise `requests.HTTPError` when the Census service returns an HTTP error,
  instead of treating the error response as geocoding data.
