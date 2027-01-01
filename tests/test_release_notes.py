"""Fenêtre « Nouveautés » : chaque version publiée a sa note, lisible par un utilisateur, réservée aux personnes connectées."""
import json
import re
from pathlib import Path

from app import app
from environment import base_version, raw_version

ROOT = Path(__file__).resolve().parents[1]
NOTES = json.loads((ROOT / "backend" / "release_notes.json").read_text(encoding="utf-8"))
NUMBER = lambda version: tuple(int(part) for part in version.split("."))  # noqa: E731


def test_la_version_installee_a_sa_note_en_tete():
    """En échec ? Ajoutez la nouvelle version en tête de backend/release_notes.json."""
    assert NOTES[0]["version"] == base_version(raw_version())


def test_chaque_version_du_changelog_depuis_la_3_70_a_sa_note():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    published = dict(re.findall(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})", changelog, re.M))
    expected = {version: day for version, day in published.items() if NUMBER(version) >= (3, 70, 0)}
    assert {note["version"]: note["date"] for note in NOTES} == expected
    assert [note["version"] for note in NOTES] == sorted(expected, key=NUMBER, reverse=True)


def test_les_notes_sont_courtes_et_sans_jargon():
    for note in NOTES:
        assert note["changes"], note["version"]
        for change in note["changes"]:
            assert change["type"] in {"new", "improved", "fixed"}
            assert 10 < len(change["text"]) <= 180, change["text"]
            assert not re.search(r"`|\.py\b|\.js\b|/api/|_|\bCVE\b|faille", change["text"]), change["text"]


def test_reservees_aux_personnes_connectees():
    anonymous = app.test_client().get("/api/release-notes")
    assert anonymous.status_code in (302, 401) and b"changes" not in anonymous.data
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = "admin"
    data = client.get("/api/release-notes").get_json()
    assert data["current"] == NOTES[0]["version"] and data["versions"] == NOTES
