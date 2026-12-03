"""De-identify one pydicom Dataset in place."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset
from pydicom.multival import MultiValue
from pydicom.uid import generate_uid

from . import __version__
from .profile import (
    BURNED_IN_RISK_MODALITIES,
    CURVE_GROUPS,
    EMPTY,
    OVERLAY_GROUPS,
    removal_list,
)

STANDARD_UID_ROOT = "1.2.840.10008."  # SOP classes, transfer syntaxes: never patient-specific
DATE_POLICIES = ("shift", "remove", "keep")


@dataclass
class Options:
    """Settings for a de-identification run.

    ``salt`` is a secret that makes pseudonyms, UIDs and date shifts stable:
    the same salt always maps the same patient to the same pseudonym.
    """

    salt: str
    prefix: str = "ANON"
    dates: str = "shift"
    keep_private: bool = False
    keep_patient_characteristics: bool = False
    keep_descriptions: bool = False

    def __post_init__(self) -> None:
        if self.dates not in DATE_POLICIES:
            raise ValueError(f"dates must be one of {DATE_POLICIES}, got {self.dates!r}")
        if not self.salt:
            raise ValueError("salt must not be empty")


@dataclass
class PatientRecord:
    pseudonym: str
    original_id: str
    original_name: str
    date_shift_days: int
    files: int = 0


@dataclass
class Result:
    """What happened to one dataset."""

    patient: PatientRecord
    changes: list[tuple[str, str]] = field(default_factory=list)  # (keyword, action)
    warnings: list[str] = field(default_factory=list)


def _digest(salt: str, text: str) -> bytes:
    return hmac.new(salt.encode(), text.encode(), hashlib.sha256).digest()


def shift_date(value: str, days: int) -> str:
    """Shift a DICOM date (YYYYMMDD) back by ``days``. Unparseable values become empty."""
    value = str(value).strip()
    if not value:
        return ""
    try:
        d = datetime.strptime(value[:8], "%Y%m%d") - timedelta(days=days)
    except ValueError:
        return ""
    return d.strftime("%Y%m%d") + value[8:]  # DT values keep their time part


class Deidentifier:
    """Applies the profile to datasets, keeping pseudonyms and UIDs consistent across files."""

    def __init__(self, options: Options):
        self.options = options
        self.patients: dict[str, PatientRecord] = {}
        self._uids: dict[str, str] = {}
        self._remove = set(removal_list(options.keep_patient_characteristics, options.keep_descriptions))

    # -- stable replacements -------------------------------------------------

    def pseudonym(self, patient_key: str) -> str:
        return f"{self.options.prefix}-{_digest(self.options.salt, 'id:' + patient_key).hex()[:10].upper()}"

    def date_shift_days(self, patient_key: str) -> int:
        """Between 1 and 365 days, fixed per patient so intervals between visits are preserved."""
        return int.from_bytes(_digest(self.options.salt, "date:" + patient_key)[:4], "big") % 365 + 1

    def new_uid(self, uid: str) -> str:
        if uid not in self._uids:
            self._uids[uid] = generate_uid(entropy_srcs=[self.options.salt, uid])
        return self._uids[uid]

    @staticmethod
    def patient_key(ds: Dataset) -> str:
        pid = str(ds.get("PatientID", "") or "").strip()
        if pid:
            return pid
        name = str(ds.get("PatientName", "") or "").strip()
        birth = str(ds.get("PatientBirthDate", "") or "").strip()
        return f"{name}|{birth}" if (name or birth) else "UNKNOWN"

    def _record(self, ds: Dataset) -> PatientRecord:
        key = self.patient_key(ds)
        if key not in self.patients:
            self.patients[key] = PatientRecord(
                pseudonym=self.pseudonym(key),
                original_id=str(ds.get("PatientID", "") or ""),
                original_name=str(ds.get("PatientName", "") or ""),
                date_shift_days=self.date_shift_days(key),
            )
        return self.patients[key]

    # -- the main step -------------------------------------------------------

    def deidentify(self, ds: Dataset) -> Result:
        """De-identify ``ds`` in place and return what changed."""
        record = self._record(ds)
        record.files += 1
        result = Result(patient=record)
        opts = self.options

        modality = str(ds.get("Modality", "") or "")
        if str(ds.get("BurnedInAnnotation", "")).upper() == "YES":
            result.warnings.append("BurnedInAnnotation is YES: pixels may show identifiers")
        elif modality in BURNED_IN_RISK_MODALITIES:
            result.warnings.append(f"Modality {modality} often has text burned into the pixels: check them")

        if not opts.keep_private:
            n_private = sum(1 for _ in _iter_private(ds))
            if n_private:
                ds.remove_private_tags()
                result.changes.append(("private tags", f"removed ({n_private})"))

        for tag in [t for t in ds.keys() if t.group in OVERLAY_GROUPS or t.group in CURVE_GROUPS]:
            del ds[tag]
            result.changes.append(("overlay/curve", "removed"))

        ds.walk(self._callback(record, result))

        if getattr(ds, "file_meta", None) is not None and "SOPInstanceUID" in ds:
            ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID

        ds.PatientIdentityRemoved = "YES"
        ds.DeidentificationMethod = (
            f"dicom-deid {__version__}; PS3.15 Basic Profile subset; dates: {opts.dates}"
        )
        if opts.dates == "shift":
            ds.LongitudinalTemporalInformationModified = "MODIFIED"
        elif opts.dates == "remove":
            ds.LongitudinalTemporalInformationModified = "REMOVED"
        return result

    def _callback(self, record: PatientRecord, result: Result) -> Callable[[Dataset, DataElement], None]:
        opts = self.options

        def visit(dataset: Dataset, elem: DataElement) -> None:
            kw = elem.keyword
            if kw in self._remove:
                del dataset[elem.tag]
                result.changes.append((kw, "removed"))
            elif kw in EMPTY:
                if elem.value not in (None, ""):
                    elem.value = ""
                    result.changes.append((kw, "emptied"))
            elif kw == "PatientName":
                elem.value = record.pseudonym
                result.changes.append((kw, "pseudonym"))
            elif kw == "PatientID":
                original = str(elem.value or "").strip()
                elem.value = (
                    record.pseudonym if original in ("", record.original_id) else self.pseudonym(original)
                )
                result.changes.append((kw, "pseudonym"))
            elif elem.VR == "PN":
                if elem.value not in (None, ""):
                    elem.value = ""
                    result.changes.append((kw or str(elem.tag), "emptied (person name)"))
            elif elem.VR in ("DA", "DT") and opts.dates != "keep":
                if elem.value in (None, ""):
                    return
                if opts.dates == "remove":
                    elem.value = ""
                    result.changes.append((kw, "emptied (date)"))
                else:
                    elem.value = _map_values(elem.value, lambda v: shift_date(v, record.date_shift_days))
                    result.changes.append((kw, f"shifted -{record.date_shift_days} days"))
            elif elem.VR == "UI" and elem.value:
                new = _map_values(
                    elem.value,
                    lambda v: v if str(v).startswith(STANDARD_UID_ROOT) else self.new_uid(str(v)),
                )
                if new != elem.value:
                    elem.value = new
                    result.changes.append((kw, "UID replaced"))

        return visit


def _map_values(value, fn):
    if isinstance(value, (list, MultiValue)):
        return [fn(v) for v in value]
    return fn(value)


def _iter_private(ds: Dataset):
    for elem in ds.iterall():
        if elem.tag.is_private:
            yield elem
