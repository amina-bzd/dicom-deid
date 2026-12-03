from datetime import datetime

import pytest
from pydicom.uid import UID

from dicom_deid import Deidentifier, Options, check_dataset, shift_date

from .helpers import make_dataset


def deid(**kw):
    return Deidentifier(Options(salt="test-salt", **kw))


def test_direct_identifiers_are_gone():
    ds = make_dataset()
    d = deid()
    d.deidentify(ds)
    pseudonym = d.pseudonym("PID-001")
    assert str(ds.PatientName) == pseudonym and ds.PatientID == pseudonym
    assert pseudonym.startswith("ANON-")
    for kw in ("PatientAddress", "OtherPatientIDs", "InstitutionName", "OperatorsName", "StudyDescription",
               "PatientSex", "PatientAge", "RequestAttributesSequence"):  # fmt: skip
        assert kw not in ds, kw
    for kw in ("ReferringPhysicianName", "AccessionNumber", "StudyID", "PatientBirthDate"):
        assert ds[kw].value in ("", None), kw
    assert ds.ConsultingPhysicianName in ("", None)  # generic person-name rule
    assert ds.PatientIdentityRemoved == "YES"
    assert "dicom-deid" in ds.DeidentificationMethod
    assert check_dataset(ds) == []


def test_options_keep_what_research_needs():
    ds = make_dataset()
    deid(keep_patient_characteristics=True, keep_descriptions=True).deidentify(ds)
    assert ds.PatientSex == "F" and ds.PatientAge == "044Y"
    assert ds.SeriesDescription == "T1 MPRAGE"


def test_pseudonyms_are_stable_per_salt_and_patient():
    a, b = deid(), deid()
    assert a.pseudonym("PID-001") == b.pseudonym("PID-001")
    assert a.pseudonym("PID-001") != a.pseudonym("PID-002")
    other_salt = Deidentifier(Options(salt="another-salt"))
    assert other_salt.pseudonym("PID-001") != a.pseudonym("PID-001")


def test_uids_are_replaced_consistently():
    d = deid()
    one, two = make_dataset(instance=1), make_dataset(instance=2)
    old_study = one.StudyInstanceUID
    d.deidentify(one)
    d.deidentify(two)
    assert one.StudyInstanceUID != old_study
    assert one.StudyInstanceUID == two.StudyInstanceUID  # same study stays one study
    assert one.SeriesInstanceUID == two.SeriesInstanceUID
    assert one.SOPInstanceUID != two.SOPInstanceUID
    assert one.ReferencedStudySequence[0].ReferencedSOPInstanceUID == one.StudyInstanceUID
    assert one.ReferencedStudySequence[0].ReferencedSOPClassUID == "1.2.840.10008.3.1.2.3.1"
    assert one.file_meta.MediaStorageSOPInstanceUID == one.SOPInstanceUID
    assert UID(one.StudyInstanceUID).is_valid


def test_date_shift_keeps_intervals_and_times():
    d = deid()
    first, second = make_dataset(study_date="20240315"), make_dataset(study_date="20240401")
    d.deidentify(first)
    d.deidentify(second)
    days = d.date_shift_days("PID-001")
    assert 1 <= days <= 365
    gap = datetime.strptime(second.StudyDate, "%Y%m%d") - datetime.strptime(first.StudyDate, "%Y%m%d")
    assert gap.days == 17  # 15 March -> 1 April, unchanged by the shift
    assert first.StudyDate != "20240315"
    assert first.AcquisitionDateTime.endswith("101500.000")
    assert first.LongitudinalTemporalInformationModified == "MODIFIED"


@pytest.mark.parametrize(("policy", "expected"), [("remove", ""), ("keep", "20240315")])
def test_other_date_policies(policy, expected):
    ds = make_dataset()
    deid(dates=policy).deidentify(ds)
    assert (ds.StudyDate or "") == expected


def test_private_tags_and_overlays():
    ds = make_dataset()
    deid().deidentify(ds)
    assert not any(e.tag.is_private for e in ds.iterall())
    assert not any(t.group == 0x6000 for t in ds.keys())
    kept = make_dataset()
    deid(keep_private=True).deidentify(kept)
    assert any(e.tag.is_private for e in kept.iterall())


def test_pixels_are_untouched():
    ds = make_dataset()
    before = ds.PixelData
    deid().deidentify(ds)
    assert ds.PixelData == before


def test_burned_in_risk_is_reported():
    assert deid().deidentify(make_dataset(burned_in=True)).warnings
    assert deid().deidentify(make_dataset(modality="US")).warnings
    assert not deid().deidentify(make_dataset()).warnings


def test_shift_date_edge_cases():
    assert shift_date("20240301", 1) == "20240229"  # leap year
    assert shift_date("", 10) == ""
    assert shift_date("not-a-date", 10) == ""


def test_invalid_options():
    with pytest.raises(ValueError):
        Options(salt="x", dates="sometimes")
    with pytest.raises(ValueError):
        Options(salt="")
