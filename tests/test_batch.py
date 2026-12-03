import csv
import hashlib

import pytest

from dicom_deid import Options, deidentify_folder, verify_folder

from .helpers import make_study_folder

OPTS = Options(salt="batch-salt")


def digest_tree(folder):
    return {p.name + str(p.stat().st_size): hashlib.md5(p.read_bytes()).hexdigest() for p in folder.rglob("*")
            if p.is_file()}  # fmt: skip


def test_folder_run_end_to_end(tmp_path):
    src = make_study_folder(tmp_path)
    before = digest_tree(src)
    out, mapping = tmp_path / "out", tmp_path / "private" / "mapping.csv"

    report = deidentify_folder(src, out, OPTS, mapping_path=mapping)

    assert report.files_seen == 4 and report.files_written == 3
    assert report.skipped == ["notes.txt"]
    assert len(report.patients) == 2
    assert digest_tree(src) == before  # originals untouched
    written = [p for p in out.rglob("*.dcm")]
    assert len(written) == 3
    assert not any("Doe" in str(p) or "Roe" in str(p) for p in written)  # no names in paths
    assert verify_folder(out) == {}
    assert len(verify_folder(src)) == 3  # the originals fail, as they should

    with mapping.open() as f:
        rows = list(csv.DictReader(f))
    assert {r["original_patient_id"] for r in rows} == {"PID-001", "PID-002"}
    assert all(r["pseudonym"].startswith("ANON-") for r in rows)


def test_dry_run_writes_nothing(tmp_path):
    src = make_study_folder(tmp_path)
    out = tmp_path / "out"
    report = deidentify_folder(src, out, OPTS, dry_run=True, mapping_path=tmp_path / "m.csv")
    assert report.files_written == 0
    assert not out.exists()
    assert not (tmp_path / "m.csv").exists()
    assert report.changes[("PatientName", "pseudonym")] == 3


def test_keep_structure_mirrors_paths(tmp_path):
    src = make_study_folder(tmp_path)
    out = tmp_path / "out"
    deidentify_folder(src, out, OPTS, keep_structure=True)
    assert (out / "Doe_Jane" / "img1.dcm").exists()


def test_safety_checks(tmp_path):
    src = make_study_folder(tmp_path)
    with pytest.raises(ValueError, match="inside"):
        deidentify_folder(src, src / "out", OPTS)
    with pytest.raises(ValueError, match="mapping"):
        deidentify_folder(src, tmp_path / "out", OPTS, mapping_path=tmp_path / "out" / "map.csv")
    busy = tmp_path / "busy"
    busy.mkdir()
    (busy / "old.txt").write_text("x")
    with pytest.raises(FileExistsError):
        deidentify_folder(src, busy, OPTS)
