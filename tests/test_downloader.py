from os.path import join

import pytest

from subscriber import podaac_access as pa
from subscriber import podaac_data_downloader as pdd

GRANULE_URL = "https://archive.example.gov/collection/granule_20200101.nc"


def _search_results():
    return {
        "hits": 1,
        "items": [{
            "meta": {"native-id": "granule_20200101"},
            "umm": {
                "RelatedUrls": [{"URL": GRANULE_URL, "Type": "GET DATA"}],
                "TemporalExtent": {
                    "RangeDateTime": {"BeginningDateTime": "2020-01-01T21:00:00.000Z"}
                },
            },
        }],
    }


@pytest.mark.parametrize("flags, expected_dir", [
    (["-dy"], "2020"),
    (["-dydoy"], join("2020", "001")),
    (["-dymd"], join("2020", "01", "01")),
    (["-dymd", "--offset", "4"], join("2020", "01", "02")),
])
def test_time_based_output_directories(tmp_path, monkeypatch, flags, expected_dir):
    downloaded = []
    monkeypatch.setattr(pa, "get_search_results", lambda *args, **kwargs: _search_results())
    monkeypatch.setattr(pa, "download_file", lambda url, path, *args, **kwargs: downloaded.append(path))

    args = pdd.create_parser().parse_args([
        "-c", "COLLECTION", "-d", str(tmp_path),
        "-sd", "2020-01-01T00:00:00Z", "-ed", "2020-01-02T00:00:00Z", *flags])

    assert pdd.cmr_downloader(args, "token", str(tmp_path)) == 1
    assert downloaded == [join(str(tmp_path), expected_dir, "granule_20200101.nc")]
