"""Check that a folder of DICOM files no longer carries direct identifiers."""

from __future__ import annotations

from pathlib import Path

import pydicom

from .batch import read_dicom
from .profile import EMPTY, REMOVE


def check_dataset(ds: pydicom.Dataset, allow_private: bool = False) -> list[str]:
    """Problems found in one dataset (empty list = passes)."""
    issues = []
    if str(ds.get("PatientIdentityRemoved", "")).upper() != "YES":
        issues.append("PatientIdentityRemoved is not YES")
    for kw in REMOVE:
        if kw in ds and ds[kw].value not in (None, ""):
            issues.append(f"{kw} is still present")
    for kw in EMPTY:
        if kw in ds and ds[kw].value not in (None, ""):
            issues.append(f"{kw} still has a value")
    for elem in ds.iterall():
        if elem.tag.is_private and not allow_private:
            issues.append("private tags are still present")
            break
    for elem in ds.iterall():
        if elem.VR == "PN" and elem.keyword != "PatientName" and elem.value not in (None, ""):
            issues.append(f"{elem.keyword or elem.tag} still holds a person name")
    if str(ds.get("BurnedInAnnotation", "")).upper() == "YES":
        issues.append("BurnedInAnnotation is YES: check the pixels by eye")
    return list(dict.fromkeys(issues))  # drop repeats, keep order


def verify_folder(path: str | Path, allow_private: bool = False) -> dict[str, list[str]]:
    """Map each DICOM file with problems to its list of problems."""
    root = Path(path)
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    problems: dict[str, list[str]] = {}
    for f in files:
        ds = read_dicom(f)
        if ds is None:
            continue
        issues = check_dataset(ds, allow_private)
        if issues:
            problems[str(f.relative_to(root) if root.is_dir() else f.name)] = issues
    return problems
