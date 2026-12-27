from subscriber import podaac_data_downloader as pdd
from subscriber import podaac_data_subscriber as pds
from subscriber import podaac_access as pa

from urllib.error import HTTPError
import requests
import pytest
import tenacity
import os
from pathlib import Path
import shutil
import json
import tempfile
from os.path import exists
from packaging import version



def test_temporal_range():

    assert pa.get_temporal_range(None, '2021-01-01T00:00:00Z', "2021-08-20T13:30:38Z") == "1900-01-01T00:00:00Z,2021-01-01T00:00:00Z"
    assert pa.get_temporal_range('2021-01-01T00:00:00Z', '2022-01-01T00:00:00Z', "2021-08-20T13:30:38Z") == "2021-01-01T00:00:00Z,2022-01-01T00:00:00Z"
    assert pa.get_temporal_range('2021-01-01T00:00:00Z', None, "2021-08-20T13:30:38Z") == "2021-01-01T00:00:00Z,2021-08-20T13:30:38Z"
    with pytest.raises(ValueError):
        pa.get_temporal_range(None, None, None) == "2021-01-01T00:00:00Z,2021-08-20T13:30:38Z"



data_dir_with_updates = "./test_update_format_change"

@pytest.fixture
def cleanup_update_test():
    yield None
    print("Cleanup...")
    shutil.rmtree(data_dir_with_updates)

@pytest.mark.regression
def test_create_citation_file():
    with tempfile.TemporaryDirectory() as tmpdirname:
        pa.create_citation_file("SWOT_SIMULATED_L2_KARIN_SSH_GLORYS_CALVAL_V1", "POCLOUD", tmpdirname)
        assert exists(tmpdirname+"/SWOT_SIMULATED_L2_KARIN_SSH_GLORYS_CALVAL_V1.citation.txt")

def test_citation_creation():
    collection_umm = '''{
        "DOI": {
            "DOI": "10.5067/KARIN-2GLC1",
            "Authority": "https://doi.org"
        },
        "CollectionCitations": [
            {
                "Creator": "SWOT",
                "ReleasePlace": "PO.DAAC",
                "Title": "SWOT Level-2 Simulated SSH from MITgcm LLC4320 Science Quality Version 1.0",
                "Publisher": "PO.DAAC",
                "ReleaseDate": "2022-01-31T00:00:00.000Z",
                "Version": "1.0"
            },
            {
                "Creator": "CNES/CLS",
                "ReleasePlace": "CNES/AVISO",
                "Title": "Simulated SWOT products",
                "OnlineResource": {
                    "Linkage": "http://doi.org/10.24400/527896/a01-2021.006",
                    "Name": " Simulated SWOT Sea Surface Height products",
                    "Description": "Simulated SWOT Sea Surface Height products KaRIn and Nadir.",
                    "MimeType": "text/html"
                },
                "Publisher": "PODAAC",
                "ReleaseDate": "2021-11-01T00:00:00.000Z",
                "Version": "1.0"
            }
        ]
    }
    '''
    collection_umm_json = json.loads(collection_umm)
    citation = pa.create_citation(collection_umm_json, "2022-07-21")
    assert citation == "SWOT. 2022. SWOT Level-2 Simulated SSH from MITgcm LLC4320 Science Quality Version 1.0. Ver. 1.0. PO.DAAC, CA, USA. Dataset accessed 2022-07-21 at https://doi.org/10.5067/KARIN-2GLC1"

def _swot_nalt_collection_umm(authority):
    return {
        "DOI": {
            "DOI": "10.5067/SWOT-NALT-IGDR-1.0",
            "Authority": authority
        },
        "CollectionCitations": [
            {
                "Creator": "SWOT",
                "ReleasePlace": "PO.DAAC",
                "Title": "SWOT Level-2 Nadir Altimeter IGDR",
                "Publisher": "PO.DAAC",
                "ReleaseDate": "2023-01-01T00:00:00.000Z",
                "Version": "1.0"
            }
        ]
    }


@pytest.mark.parametrize("authority", [
    "https://www.doi.org/",
    "https://www.doi.org//",
    "https://www.doi.org///",
])
def test_citation_doi_authority_trailing_slash_no_double_slash(authority):
    citation = pa.create_citation(_swot_nalt_collection_umm(authority), "2024-01-01")
    assert "at https://www.doi.org/10.5067/SWOT-NALT-IGDR-1.0" in citation
    assert "//10.5067" not in citation
    assert citation.endswith("at https://www.doi.org/10.5067/SWOT-NALT-IGDR-1.0")


def test_citation_doi_authority_without_trailing_slash_unchanged():
    citation = pa.create_citation(_swot_nalt_collection_umm("https://doi.org"), "2024-01-01")
    assert citation.endswith("Dataset accessed 2024-01-01 at https://doi.org/10.5067/SWOT-NALT-IGDR-1.0")


@pytest.mark.regression
def test_search_after():
    # cmr query: https://cmr.earthdata.nasa.gov/search/granules.umm_json?page_size=2000&sort_key=-start_date&provider=POCLOUD&ShortName=JASON_CS_S6A_L2_ALT_LR_STD_OST_NRT_F&temporal=2000-01-01T10%3A00%3A00Z%2C2022-04-15T00%3A00%3A00Z&bounding_box=-180%2C-90%2C180%2C90
    # requires page-After
    #  ends up with 3748 granules
    params = {
        'page_size': 2000,
        'sort_key': "-start_date",
        'provider': "POCLOUD",
        'ShortName': "JASON_CS_S6A_L2_ALT_LR_STD_OST_NRT_F",
        'temporal': "2000-01-01T10:00:00Z,2022-04-15T00:00:00Z",
        'bounding_box': "-180,-90,180,90",
    }
    results = pa.get_search_results(params, True)
    # hits and items should always be more than 2000, ignoring page_size set
    assert results['hits'] > 2000
    assert len(results['items']) != 2000

def test_update_format_change(cleanup_update_test):
    print("Running Test")
    data_dir_with_updates = "./test_update_format_change"
    data_dir_with_no_updates = "./test_update_format_change_empty"

    collection_name_does_not_exist = "collectionNameNotfound"
    collection_name_exists = "collectionName"

    # Make directories and files...
    os.makedirs(data_dir_with_updates, exist_ok=True )
    Path(data_dir_with_updates+'/.update').touch()
    Path(data_dir_with_updates+'/.update__' + collection_name_exists).touch()

    assert pds.get_update_file(data_dir_with_no_updates, collection_name_does_not_exist) == None
    assert pds.get_update_file(data_dir_with_updates, collection_name_does_not_exist) == data_dir_with_updates+"/.update"
    assert pds.get_update_file(data_dir_with_updates, collection_name_exists) == data_dir_with_updates+'/.update__' + collection_name_exists


@pytest.mark.parametrize("cli", [pds, pdd])
def test_date_only_range(cli):
    args = cli.create_parser().parse_args([
        "-c", "dataset", "-d", "/data", "--start-date", "2024-02-29", "--end-date", "2024-02-29",
    ])
    pa.validate(args)
    cli.validate(args)
    assert pa.get_temporal_range(args.startDate, args.endDate, None) == "2024-02-29T00:00:00Z,2024-02-29T23:59:59Z"


def test_date_only_bounds():
    args = validate(["-c", "dataset", "-d", "/data", "-sd", "2020-01-01", "-ed", "2021-01-01T12:34:56Z"])
    assert args.startDate == "2020-01-01T00:00:00Z"
    assert args.endDate == "2021-01-01T12:34:56Z"

    args = validate(["-c", "dataset", "-d", "/data", "-sd", "2021-01-01T12:34:56Z", "-ed", "2021-01-01"])
    assert args.startDate == "2021-01-01T12:34:56Z"
    assert args.endDate == "2021-01-01T23:59:59Z"

    with pytest.raises(ValueError, match="--end-date must be greater than or equal to --start-date"):
        validate(["-c", "dataset", "-d", "/data", "-sd", "2021-01-02", "-ed", "2021-01-01"])


def test_single_date_bound():
    argv = ["-c", "dataset", "-d", "/data", "-ed", "2024-02-29"]
    args = validate(argv)
    pds.validate(args)
    assert args.startDate is False
    assert args.endDate == "2024-02-29T23:59:59Z"

    args = pdd.create_parser().parse_args(argv)
    pa.validate(args)
    with pytest.raises(ValueError, match="Both --start-date and --end-date must be specified"):
        pdd.validate(args)


def test_validate():
    # work
    a = validate(["-c", "viirs", "-d", "/data"])
    assert a.collection == "viirs"
    assert a.outputDirectory == "/data"

    a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180,90"])
    assert a.bbox == "-180,-90,180,90"

    a = validate(["-c", "viirs", "-d", "/data", "-b=-170,-80,170,20"])
    assert a.bbox == "-170,-80,170,20"

    a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180,90", "-m", "100"])
    assert a.minutes == 100, "should equal 100"

    a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180,90", "-e", ".txt", "-e", ".nc"])
    assert ".txt" in a.extensions
    assert ".nc" in a.extensions

    a = validate(["-c", "viirs", "-d", "/data", "-dydoy", "-e", ".nc", "-m", "60", "-b=-180,-90,180,90"])
    assert a.outputDirectory == "/data"
    assert a.dydoy is True

    a = validate(["-c", "viirs", "-d", "/data", "-dymd", "-e", ".nc", "-m", "60", "-b=-180,-90,180,90"])
    assert a.outputDirectory == "/data"
    assert a.dymd is True

    a = validate(["-c", "viirs", "-d", "/data", "-dy", "-e", ".nc", "-m", "60", "-b=-180,-90,180,90"])
    assert a.outputDirectory == "/data"
    assert a.dy is True

    a = validate(["-c", "JASON_CS_S6A_L2_ALT_LR_STD_OST_NRT_F", "-d", "/data", "-dc", "-e", ".nc", "-m", "60", "-b=-180,-90,180,90"])
    assert a.collection == "JASON_CS_S6A_L2_ALT_LR_STD_OST_NRT_F"
    assert a.outputDirectory == "/data"
    assert a.cycle is True

    a = validate(["-c", "dataset", "-d", "/data", "-sd", "2020-01-01T00:00:00Z", "-ed", "2021-01-01T00:00:00Z"])
    assert a.startDate == '2020-01-01T00:00:00Z'
    assert a.endDate == '2021-01-01T00:00:00Z'
    assert a.provider == "POCLOUD"

    # start date equal to end date is allowed
    validate(["-c", "dataset", "-d", "/data", "-sd", "2021-01-01T00:00:00Z", "-ed", "2021-01-01T00:00:00Z"])

    # start date after end date should raise a clear error
    with pytest.raises(ValueError):
        validate(["-c", "dataset", "-d", "/data", "-sd", "2021-01-01T00:00:00Z", "-ed", "2020-01-01T00:00:00Z"])

    a = validate(["-c", "dataset", "-d", "/data", "-p", "ANEWCLOUD"])
    assert a.provider == 'ANEWCLOUD'

    with pytest.raises(ValueError, match="--start-date"):
        validate(["-c", "dataset", "-d", "/data", "-sd", "2023-02-29", "-ed", "2024-01-01T00:00:00Z"])

    with pytest.raises(ValueError, match="--end-date"):
        validate(["-c", "dataset", "-d", "/data", "-sd", "2020-01-01T00:00:00Z", "-ed", "2021-01-01T12:00"])

    with pytest.raises(ValueError):
        a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180,90anc", "-m", "100"])

    with pytest.raises(ValueError):
        a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180,90,100", "-m", "100"])

    with pytest.raises(ValueError):
        a = validate(["-c", "viirs", "-d", "/data", "-b=-180,-90,180", "-m", "100"])

    # bbox crossing the IDL should not raise exception
    validate(["-c", "viirs", "-d", "/data", "-dy", "-e", ".nc", "-m", "60", "-b=120,-60,-120,60"])
    # valid bbox values should not raise exception
    validate(["-c", "viirs", "-d", "/data", "-dy", "-e", ".nc", "-m", "60", "-b=-180,-60,-120,60"])
    validate(["-c", "viirs", "-d", "/data", "-dy", "-e", ".nc", "-m", "60", "-b=-170,-20,-30,20"])

    # bbox with invalid latitude values should raise an exception
    with pytest.raises(ValueError):
        validate(["-c", "viirs", "-d", "/data", "-b=-180,90,180,-90", "-m", "100"])


    # #don't work
    # with pytest.raises(SystemExit):
    #     a = validate([])
    #
    # #don't work
    # with pytest.raises(SystemExit):
    #     a = validate(["-c", "viirs"])
    #
    # with pytest.raises(SystemExit):
    #     a = validate(["-d", "/data"])
    #
    # with pytest.raises(ValueError):
    #     a = validate(["-c", "viirs", "-d", "/data", "-ds", "2021-01-01T00:00:Z"])
    #
    # with pytest.raises(ValueError):
    #     a = validate(["-c", "viirs", "-d", "/data", "-b=-170abc,-80,170,20"])
    #
    # with pytest.raises(SystemExit):
    #     a = validate(["-c", "viirs", "-d", "/data", "-m","60b"])

def test_param_update():
    params = [
        ('sort_key', "-start_date"),
        ('provider', "'POCLOUD'"),
        ('token', "123"),
    ]

    for  i, p in enumerate(params) :
        if p[1] == "token":
            params[i] = ("token", "newToken")

    for i,p in enumerate(params) :
        if p[1] == "token":
            assert p[2] == "newToken"

def test_downloader_retry(mocker):
    response = requests.Response()
    response.status_code = 503
    error = requests.exceptions.HTTPError(response=response)
    mck = mocker.patch('subscriber.podaac_access.earthaccess.get_requests_https_session', side_effect=error)
    try:
        pa.download_file("myUrl", "outputPath")
    except Exception:
        pass
    assert mck.call_count == 3

def validate(args):
    parser = pds.create_parser()
    args2 = parser.parse_args(args)
    pa.validate(args2)
    return args2


def _bbox_args(bbox):
    from types import SimpleNamespace
    return SimpleNamespace(
        bbox=bbox, startDate=None, endDate=None, minutes=None,
        cycle=False, dydoy=False, dymd=False, dy=False,
        subset=False,
    )


def test_bbox_with_spaces_after_commas_is_accepted_and_normalized():
    args = _bbox_args("-75.61, 38.4, 84.1, 50")
    pa.validate(args)  # must not raise
    assert args.bbox == "-75.61,38.4,84.1,50"


@pytest.mark.parametrize("spaced", [
    "  -75.61 ,38.4,  84.1,50  ",
    " -75.61,38.4,84.1,50 ",
    "-75.61 , 38.4 , 84.1 , 50",
])
def test_bbox_whitespace_ignored_and_matches_no_space_form(spaced):
    args = _bbox_args(spaced)
    pa.validate(args)
    assert args.bbox == "-75.61,38.4,84.1,50"


@pytest.mark.parametrize("bad", [
    "1, 2, x, 4",
    "1, 2, 3",
    " 1 , 2 , 3 ",
])
def test_malformed_bbox_with_spaces_raises_bounds_error(bad):
    args = _bbox_args(bad)
    with pytest.raises(ValueError, match="Error parsing '--bounds'"):
        pa.validate(args)

@pytest.mark.regression
def test_check_updates():
    version.parse(pa.get_latest_release())

def test_compare_release():
    tag="1.11.0"
    assert pa.release_is_current(tag,"1.11.0")
    assert pa.release_is_current(tag,"2.10.0")
    assert pa.release_is_current(tag,"1.11.1")

    assert not pa.release_is_current(tag,"1.10.0")
    assert not pa.release_is_current(tag,"1.10.5")
    assert not pa.release_is_current(tag,"0.9000.5")

@pytest.mark.parametrize("value, expected", [
    ("2024-01-02T03:04:05.000Z", 1704164645),
    ("2024-01-02T03:04:05Z", 1704164645),
    ("2024-01-02T03:04:05.123456Z", 1704164645),
])
def test_parse_production_datetime_to_utc_epoch(value, expected):
    assert pa.parse_production_datetime_epoch(value) == expected


def test_extensions():
    assert pa.search_extension('\\.tiff', "myfile.tiff") == True
    assert pa.search_extension('\\.tiff', "myfile.tif") == False
    assert pa.search_extension('\\.tiff', "myfile.gtiff") == False
    assert pa.search_extension('\\.tif', "myfile.tif") == True
    assert pa.search_extension('\\.tif', "myfile.tiff") == False
    assert pa.search_extension('PTM_\\d+', "myfile.PTM_1") == True
    assert pa.search_extension('PTM_\\d+', "myfile.PTM_10") == True
    assert pa.search_extension('PTM_\\d+', "myfile.PTM_09") == True
    assert pa.search_extension('PTM_\\d+', "myfile.PTM_9") == True


def test_default_extensions_include_tif():
    assert any(pa.search_extension(ext, "myfile.tif") for ext in pa.extensions)
    assert any(pa.search_extension(ext, "myfile.tiff") for ext in pa.extensions)

def test_get_latest_release_from_json():
    f = open('tests/releases.json')
    release_json = json.load(f)
    latest_release = pa.get_latest_release_from_json(release_json)
    assert latest_release == "1.12.0"


# ---------------------------------------------------------------------------
# --subset behaviour in run()
# ---------------------------------------------------------------------------

from datetime import datetime as _dt


def _subset_args(tmp_path, extra=None):
    parser = pds.create_parser()
    argv = ["-c", "C-SHORT", "-d", str(tmp_path), "--subset", "-m", "60", "-sd", "x"]
    argv = ["-c", "C-SHORT", "-d", str(tmp_path), "--subset", "-m", "60"]
    if extra:
        argv += extra
    return parser.parse_args(argv)


def _granule(begin, cid="G1"):
    return {
        "meta": {"concept-id": cid, "native-id": cid + ".nc"},
        "umm": {
            "TemporalExtent": {"RangeDateTime": {"BeginningDateTime": begin}},
            "RelatedUrls": [],
            "CollectionReference": {},
        },
    }


@pytest.fixture
def subset_mocks(mocker):
    mocker.patch.object(pa, "validate")
    mocker.patch.object(pa, "refresh_token", return_value="tok")
    mocker.patch.object(pa, "get_cmr_collection_id", return_value="C1-PROV")
    mocker.patch.object(pa, "create_citation_file")
    mocker.patch.object(pds.subsetting, "is_subsettable", return_value=True)
    subset_mock = mocker.patch.object(pds.subsetting, "subset", return_value=(1, 0))
    cmr_mock = mocker.patch.object(pds, "cmr_downloader", return_value=(0, 0, 0))
    return {"subset": subset_mock, "cmr": cmr_mock}


def test_subset_zero_granules_no_harmony_and_logs(tmp_path, mocker, caplog, subset_mocks):
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 0, "items": []})
    subset_mock = subset_mocks["subset"]
    args = _subset_args(tmp_path)
    args.verbose = True
    with caplog.at_level("INFO"):
        pds.run(args)  # must not raise IndexError / SystemExit
    subset_mock.assert_not_called()
    assert "0 new granules found for C-SHORT since" in caplog.text


def test_subset_start_date_passed_to_harmony(tmp_path, mocker, subset_mocks):
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 1, "items": [_granule("2024-01-02T03:04:05.000Z")]})
    subset_mock = subset_mocks["subset"]
    args = _subset_args(tmp_path, ["-sd", "2024-01-01T00:00:00Z", "-ed", "2024-01-05T00:00:00Z"])
    pds.run(args)
    kwargs = subset_mock.call_args.kwargs
    assert kwargs["start_date_time"] == "2024-01-01T00:00:00Z"


def test_subset_end_date_passed_to_harmony(tmp_path, mocker, subset_mocks):
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 1, "items": [_granule("2024-01-02T03:04:05.000Z")]})
    subset_mock = subset_mocks["subset"]
    args = _subset_args(tmp_path, ["-sd", "2024-01-01T00:00:00Z", "-ed", "2024-01-05T00:00:00Z"])
    pds.run(args)
    kwargs = subset_mock.call_args.kwargs
    assert kwargs["end_date_time"] == "2024-01-05T00:00:00Z"


def test_subset_no_start_date_uses_earliest_granule_begin_utc(tmp_path, mocker, subset_mocks):
    items = [
        _granule("2024-01-03T00:00:00.000Z", "G2"),
        _granule("2024-01-02T03:04:05.000Z", "G1"),
    ]
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 2, "items": items})
    subset_mock = subset_mocks["subset"]
    args = _subset_args(tmp_path, ["-ed", "2024-01-05T00:00:00Z"])
    pds.run(args)
    kwargs = subset_mock.call_args.kwargs
    assert kwargs["start_date_time"] == "2024-01-02T03:04:05Z"


def test_subset_no_end_date_uses_pre_search_timestamp(tmp_path, mocker, subset_mocks):
    fixed_now = _dt(2024, 6, 1, 12, 0, 0)

    class _FrozenDatetime(_dt):
        @classmethod
        def utcnow(cls):
            return fixed_now

    mocker.patch.object(pds, "datetime", _FrozenDatetime)
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 1, "items": [_granule("2024-01-02T03:04:05.000Z")]})
    subset_mock = subset_mocks["subset"]
    args = _subset_args(tmp_path, ["-sd", "2024-01-01T00:00:00Z"])
    pds.run(args)
    kwargs = subset_mock.call_args.kwargs
    assert kwargs["end_date_time"] == "2024-06-01T12:00:00Z"


def test_no_subset_never_calls_harmony(tmp_path, mocker, subset_mocks):
    mocker.patch.object(pa, "get_search_results",
                        return_value={"hits": 1, "items": [_granule("2024-01-02T03:04:05.000Z")]})
    parser = pds.create_parser()
    args = parser.parse_args(["-c", "C-SHORT", "-d", str(tmp_path), "-m", "60"])
    pds.run(args)
    subset_mocks["subset"].assert_not_called()
    subset_mocks["cmr"].assert_called_once()


# ---------------------------------------------------------------------------
# UAT / production CMR endpoint selection tests
# ---------------------------------------------------------------------------

PROD_CMR_HOST = "https://cmr.earthdata.nasa.gov"
UAT_CMR_HOST = "https://cmr.uat.earthdata.nasa.gov"


class _FakeResponse:
    def __init__(self, body=None):
        self._body = body if body is not None else {"items": [{"meta": {"concept-id": "C1-TEST"}}], "hits": 0}

    def read(self):
        return json.dumps(self._body).encode()

    def info(self):
        return {}


def _capture_urlopen(monkeypatch, body=None):
    captured = []

    def fake_urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else req
        captured.append(url)
        return _FakeResponse(body)

    monkeypatch.setattr(pa, "urlopen", fake_urlopen)
    return captured


def test_uat_flag_parsed_by_create_parser():
    parser = pds.create_parser()
    args = parser.parse_args(["-c", "dataset", "-d", "/data", "-m", "60", "--uat"])
    assert args.uat is True


def test_no_uat_flag_defaults_to_production():
    parser = pds.create_parser()
    args = parser.parse_args(["-c", "dataset", "-d", "/data", "-m", "60"])
    assert getattr(args, "uat", False) is False


def test_granule_search_targets_uat_host_when_uat(monkeypatch):
    captured = _capture_urlopen(monkeypatch)
    params = [('provider', 'POCLOUD'), ('ShortName', 'dataset'), ('token', 'abc')]
    pa.get_search_results(params, False, uat=True)
    assert captured, "no CMR request was made"
    assert all(u.startswith(UAT_CMR_HOST) for u in captured)


def test_collection_search_targets_uat_host_when_uat(monkeypatch):
    captured = _capture_urlopen(monkeypatch)
    params = {'provider': 'POCLOUD', 'ShortName': 'dataset', 'token': 'abc'}
    pa.get_cmr_collections(params, False, uat=True)
    assert captured, "no CMR request was made"
    assert all(u.startswith(UAT_CMR_HOST) for u in captured)


def test_granule_search_targets_production_host_without_uat(monkeypatch):
    captured = _capture_urlopen(monkeypatch)
    params = [('provider', 'POCLOUD'), ('ShortName', 'dataset'), ('token', 'abc')]
    pa.get_search_results(params, False)
    assert captured, "no CMR request was made"
    assert all(u.startswith(PROD_CMR_HOST) for u in captured)
    assert not any("uat" in u for u in captured)


def test_collection_search_targets_production_host_without_uat(monkeypatch):
    captured = _capture_urlopen(monkeypatch)
    params = {'provider': 'POCLOUD', 'ShortName': 'dataset', 'token': 'abc'}
    pa.get_cmr_collections(params, False)
    assert captured, "no CMR request was made"
    assert all(u.startswith(PROD_CMR_HOST) for u in captured)
    assert not any("uat" in u for u in captured)


def test_uat_and_subset_rejected_during_validation():
    parser = pds.create_parser()
    args = parser.parse_args(["-c", "dataset", "-d", "/data", "-m", "60", "--uat", "--subset"])
    with pytest.raises(ValueError):
        pa.validate(args)
        pds.validate(args)


def test_uat_cmr_http_error_propagates(monkeypatch):
    def fake_urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else req
        assert url.startswith(UAT_CMR_HOST)
        raise HTTPError(url, 500, "Server Error", {}, None)

    monkeypatch.setattr(pa, "urlopen", fake_urlopen)
    params = {'provider': 'POCLOUD', 'ShortName': 'dataset', 'token': 'abc'}
    with pytest.raises(HTTPError):
        pa.get_cmr_collections(params, False, uat=True)


def test_uat_collection_lookup_empty_raises_value_error(monkeypatch):
    monkeypatch.setattr(pa, "get_cmr_collections",
                        lambda *a, **k: {"items": []})
    with pytest.raises(ValueError):
        pa.get_cmr_collection_id("dataset", "POCLOUD", "abc", False, uat=True)


def test_uat_401_retry_targets_uat_host(monkeypatch):
    captured = []
    calls = {"n": 0}

    def fake_urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else req
        captured.append(url)
        calls["n"] += 1
        if calls["n"] == 1:
            raise HTTPError(url, 401, "Unauthorized", {}, None)
        return _FakeResponse({"items": []})

    def fake_refresh_token(params=None):
        new_params = [(k, "newtoken" if k == "token" else v) for k, v in params]
        return "newtoken", new_params

    monkeypatch.setattr(pa, "urlopen", fake_urlopen)
    monkeypatch.setattr(pa, "refresh_token", fake_refresh_token)

    params = {'provider': 'POCLOUD', 'ShortName': 'dataset', 'token': 'abc'}
    pa.get_cmr_collections(params, False, uat=True)
    assert len(captured) >= 2
    assert all(u.startswith(UAT_CMR_HOST) for u in captured)


def _harmony_run(job_id='job-1'):
    return {'collection_id': 'C1', 'starttime': 's', 'endtime': 'e', 'bbox': 'b',
            'jobid': job_id, 'granules': None}


def _harmony_calls(output_dir):
    return [
        lambda: pa.find_harmony_runs('C1', 'b', 's', 'e', output_dir),
        lambda: pa.remove_harmony_run('job-1', output_dir),
        lambda: pa.save_harmony_run('C1', 'b', 's', 'e', 'job-2', output_dir),
    ]


@pytest.mark.parametrize('content, reason', [
    ('{not json', 'not valid JSON'),
    ('', 'not valid JSON'),
    ('{"jobid": "job-1"}', 'expected a list'),
    ('["job-1"]', 'entry 0 is not a run'),
    ('[{"jobid": "job-1"}]', 'entry 0 is missing collection_id'),
])
def test_malformed_harmony_file_gives_clear_error(tmp_path, content, reason):
    statefile = tmp_path / '.harmony'
    statefile.write_text(content)
    for call in _harmony_calls(str(tmp_path)):
        with pytest.raises(ValueError, match=reason) as error:
            call()
        assert str(tmp_path) + '/.harmony' in str(error.value)
    assert statefile.read_text() == content


def test_valid_harmony_file_still_works(tmp_path):
    output_dir = str(tmp_path)
    assert pa.find_harmony_runs('C1', 'b', 's', 'e', output_dir) is None
    pa.save_harmony_run('C1', 'b', 's', 'e', 'job-1', output_dir)
    assert json.loads((tmp_path / '.harmony').read_text()) == [_harmony_run()]
    assert pa.find_harmony_runs('C1', 'b', 's', 'e', output_dir) == 'job-1'
    pa.remove_harmony_run('job-1', output_dir)
    assert pa.find_harmony_runs('C1', 'b', 's', 'e', output_dir) is None


def test_get_search_results_retries_on_rate_limit(monkeypatch):
    calls = []

    def fake_urlopen(req, *args, **kwargs):
        calls.append(req)
        if len(calls) < 3:
            raise HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
        return _FakeResponse()

    monkeypatch.setattr(pa, "urlopen", fake_urlopen)
    monkeypatch.setattr(pa.get_search_results.retry, "wait", tenacity.wait_none())
    results = pa.get_search_results([('provider', 'POCLOUD')], False)
    assert len(calls) == 3
    assert results["items"]
