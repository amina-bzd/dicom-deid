"""Synthetic DICOM files full of fake identifiers (no real patient data anywhere)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid

STUDY_A = generate_uid()
SERIES_A = generate_uid()


def make_dataset(
    patient_id: str = "PID-001",
    name: str = "Doe^Jane",
    study_uid: str = STUDY_A,
    series_uid: str = SERIES_A,
    instance: int = 1,
    study_date: str = "20240315",
    modality: str = "MR",
    burned_in: bool = False,
) -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = MRImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID = MRImageStorage
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = study_uid
    ds.SeriesInstanceUID = series_uid
    ds.FrameOfReferenceUID = generate_uid(entropy_srcs=[study_uid, "frame"])
    ds.Modality = modality
    ds.InstanceNumber = instance

    ds.PatientName = name
    ds.PatientID = patient_id
    ds.PatientBirthDate = "19800101"
    ds.PatientSex = "F"
    ds.PatientAge = "044Y"
    ds.PatientAddress = "1 Calle Falsa, Sevilla"
    ds.OtherPatientIDs = "OLD-999"
    ds.InstitutionName = "Hospital General"
    ds.ReferringPhysicianName = "Smith^John"
    ds.ConsultingPhysicianName = "Garcia^Ana"  # not listed: caught by the person-name rule
    ds.OperatorsName = "Tech^Ann"
    ds.AccessionNumber = "ACC123"
    ds.StudyID = "S1"
    ds.StudyDescription = "Brain MRI for Jane Doe"
    ds.SeriesDescription = "T1 MPRAGE"
    ds.StudyDate = study_date
    ds.SeriesDate = study_date
    ds.AcquisitionDateTime = study_date + "101500.000"
    ds.StudyTime = "101500"
    if burned_in:
        ds.BurnedInAnnotation = "YES"

    ref = Dataset()
    ref.ReferencedSOPClassUID = "1.2.840.10008.3.1.2.3.1"  # a standard UID: must stay
    ref.ReferencedSOPInstanceUID = study_uid
    ds.ReferencedStudySequence = Sequence([ref])
    req = Dataset()
    req.RequestedProcedureID = "RP-77"
    ds.RequestAttributesSequence = Sequence([req])

    block = ds.private_block(0x0029, "ACME SECRET HEADER", create=True)
    block.add_new(0x10, "LO", "patient said hello")
    ds.add_new(0x60000010, "US", 4)  # overlay rows
    ds.add_new(0x60003000, "OW", b"\x00\x01" * 8)  # overlay data

    ds.Rows, ds.Columns = 4, 4
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = ds.BitsStored = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 0
    ds.PixelData = np.arange(16, dtype=np.uint16).tobytes()
    return ds


def write(ds: Dataset, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ds.save_as(path, enforce_file_format=True)
    return path


def make_study_folder(root: Path) -> Path:
    """Two patients, three images, plus a non-DICOM file. Folder names contain real-looking names."""
    src = root / "incoming"
    series_b = generate_uid()
    write(make_dataset(instance=1), src / "Doe_Jane" / "img1.dcm")
    write(make_dataset(instance=2), src / "Doe_Jane" / "img2.dcm")
    write(
        make_dataset(patient_id="PID-002", name="Roe^Richard", study_uid=generate_uid(), series_uid=series_b),
        src / "Roe_Richard" / "img1.dcm",
    )
    (src / "notes.txt").write_text("not a dicom file")
    return src
