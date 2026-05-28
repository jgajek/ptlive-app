"""Smoke tests for vendored RotoWire CSV parsing."""

from pathlib import Path

from ptlive.sync.rotowire_parse import (
    join_lookup_name,
    read_rotowire_rows,
    rotowire_franchise,
    row_has_batting,
)


def test_rotowire_franchise_ath_to_oak() -> None:
    assert rotowire_franchise("ATH") == "OAK"
    assert rotowire_franchise("LAD") == "LAD"


def test_join_lookup_name_middle_initial() -> None:
    assert join_lookup_name("Jose A. Ferrer") == join_lookup_name("Jose Ferrer")


def test_read_rotowire_rows_banner_and_header() -> None:
    csv_text = (
        "RotoWire MLB Daily Projections\n"
        "Name,Pos,Team,Opp,AB,H,1B,2B,3B,R,HR,RBI,SB,BB,K,IP,H,R,ER,HR,K,BB,W,L,SV,HLD,QS\n"
        "Test Player,1B,LAD,SF,4,1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0\n"
    )
    path = Path(__file__).resolve().parent / "_tmp_rotowire.csv"
    path.write_text(csv_text, encoding="utf-8")
    try:
        header, rows = read_rotowire_rows(path)
        assert header[0] == "Name"
        assert len(rows) == 1
        assert rows[0][0] == "Test Player"
        assert row_has_batting(rows[0])
    finally:
        path.unlink(missing_ok=True)
