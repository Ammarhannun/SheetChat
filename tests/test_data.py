import pytest

from data_explorer.data import load_csv
from data_explorer.errors import DataError


def test_profiles_dates_numbers_and_zero_prefixed_identifiers():
    source = load_csv(b"Date,Code,Value\n2026-09-01,001,10\n2026-09-02,002,\n")
    assert [(c.name, c.kind, c.missing) for c in source.profile.columns] == [
        ("Date", "date", 0),
        ("Code", "text", 0),
        ("Value", "number", 1),
    ]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"A,A\n1,2\n",
        b"A,B\n1\n",
        b"A\n",
        b"A\n\xff\n",
        b"Date\n2026-02-31\n",
        b"A\n1e999\n",
        b"A\n\x00\n",
        b'A\n"unclosed\n',
    ],
)
def test_bad_input_is_actionable(raw):
    with pytest.raises(DataError):
        load_csv(raw)


def test_row_limit(monkeypatch):
    monkeypatch.setattr("data_explorer.data.MAX_ROWS", 1)
    with pytest.raises(DataError, match="at most"):
        load_csv(b"A\n1\n2\n")
