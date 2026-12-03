"""De-identify a whole folder and report what happened."""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pydicom
from pydicom.errors import InvalidDicomError

from .core import Deidentifier, Options


@dataclass
class Report:
    files_seen: int = 0
    files_written: int = 0
    skipped: list[str] = field(default_factory=list)
    warnings: dict[str, list[str]] = field(default_factory=dict)  # relative path -> warnings
    changes: Counter = field(default_factory=Counter)  # (keyword, action) -> number of files
    patients: dict[str, int] = field(default_factory=dict)  # pseudonym -> files
    dry_run: bool = False


def read_dicom(path: Path) -> pydicom.Dataset | None:
    """Read a DICOM file, or return None if it is not one."""
    try:
        return pydicom.dcmread(path)
    except InvalidDicomError:
        pass
    except Exception:  # noqa: BLE001 - unreadable file: treat as not DICOM
        return None
    try:  # files written without the 128-byte preamble
        ds = pydicom.dcmread(path, force=True)
    except Exception:  # noqa: BLE001
        return None
    return ds if "SOPClassUID" in ds else None


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def output_path(ds: pydicom.Dataset, out_dir: Path, rel: Path, keep_structure: bool) -> Path:
    """Where a de-identified file goes. By default the path is built from new identifiers only,
    because original file and folder names often contain patient names."""
    if keep_structure:
        return out_dir / rel
    study = str(ds.get("StudyInstanceUID", "unknown"))[-12:]
    series = str(ds.get("SeriesInstanceUID", "unknown"))[-12:]
    sop = str(ds.get("SOPInstanceUID", rel.stem))[-16:]
    return (
        out_dir / str(ds.get("PatientID", "UNKNOWN")) / f"study-{study}" / f"series-{series}" / f"{sop}.dcm"
    )


def deidentify_folder(
    input_dir: str | Path,
    output_dir: str | Path,
    options: Options,
    dry_run: bool = False,
    keep_structure: bool = False,
    mapping_path: str | Path | None = None,
) -> Report:
    """De-identify every DICOM file under ``input_dir`` into ``output_dir``.

    Originals are never modified. With ``dry_run`` nothing is written; the report
    says what would change.
    """
    in_dir, out_dir = Path(input_dir).resolve(), Path(output_dir).resolve()
    if not in_dir.is_dir():
        raise NotADirectoryError(in_dir)
    if out_dir == in_dir or _inside(out_dir, in_dir):
        raise ValueError("The output folder must not be the input folder or inside it.")
    if mapping_path is not None and _inside(Path(mapping_path).resolve(), out_dir):
        raise ValueError(
            "The mapping file links pseudonyms to real identities: keep it outside the output folder."
        )
    if not dry_run and out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Output folder is not empty: {out_dir}")

    deid = Deidentifier(options)
    report = Report(dry_run=dry_run)
    for path in sorted(p for p in in_dir.rglob("*") if p.is_file()):
        report.files_seen += 1
        rel = path.relative_to(in_dir)
        ds = read_dicom(path)
        if ds is None:
            report.skipped.append(str(rel))
            continue
        result = deid.deidentify(ds)
        for key in set(result.changes):
            report.changes[key] += 1
        if result.warnings:
            report.warnings[str(rel)] = result.warnings
        if not dry_run:
            target = output_path(ds, out_dir, rel, keep_structure)
            target.parent.mkdir(parents=True, exist_ok=True)
            ds.save_as(target, enforce_file_format=True)
            report.files_written += 1

    report.patients = {rec.pseudonym: rec.files for rec in deid.patients.values()}
    if mapping_path is not None and not dry_run:
        write_mapping(deid, Path(mapping_path))
    return report


def write_mapping(deid: Deidentifier, path: Path) -> None:
    """Pseudonym -> original identity table. Treat this file as patient data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["pseudonym", "original_patient_id", "original_patient_name", "date_shift_days", "files"]
        )
        for rec in sorted(deid.patients.values(), key=lambda r: r.pseudonym):
            writer.writerow(
                [rec.pseudonym, rec.original_id, rec.original_name, rec.date_shift_days, rec.files]
            )
