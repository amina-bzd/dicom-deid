"""What happens to each tag.

A practical subset of the DICOM PS3.15 Annex E *Basic Application Level
Confidentiality Profile*. Actions:

- ``X``: remove the element
- ``Z``: keep the element but empty its value
- ``P``: replace with the patient's pseudonym (PatientName, PatientID)
- dates (VR DA / DT) follow the chosen date policy
- UIDs (VR UI) that are not standard DICOM UIDs are replaced consistently
"""

from __future__ import annotations

# Identifiers replaced by a stable pseudonym.
PSEUDONYM = ("PatientName", "PatientID")

# Elements emptied but kept, because some viewers expect them to exist.
EMPTY = (
    "AccessionNumber",
    "StudyID",
    "ReferringPhysicianName",
    "PatientBirthDate",
)

# Patient characteristics: removed by default, kept with --keep-patient-characteristics.
PATIENT_CHARACTERISTICS = ("PatientSex", "PatientAge", "PatientSize", "PatientWeight")

# Free-text descriptions: removed by default, kept with --keep-descriptions.
DESCRIPTIONS = ("StudyDescription", "SeriesDescription", "ProtocolName", "ImageComments")

# Elements removed outright.
REMOVE = (
    "OtherPatientIDs",
    "OtherPatientIDsSequence",
    "OtherPatientNames",
    "PatientBirthName",
    "PatientBirthTime",
    "PatientMotherBirthName",
    "PatientAddress",
    "PatientTelephoneNumbers",
    "PatientComments",
    "PatientInsurancePlanCodeSequence",
    "PatientInstitutionResidence",
    "CountryOfResidence",
    "RegionOfResidence",
    "EthnicGroup",
    "Occupation",
    "MilitaryRank",
    "BranchOfService",
    "MedicalRecordLocator",
    "MedicalAlerts",
    "Allergies",
    "SmokingStatus",
    "PregnancyStatus",
    "AdditionalPatientHistory",
    "ResponsiblePerson",
    "ResponsibleOrganization",
    "CurrentPatientLocation",
    "ReferencedPatientSequence",
    "InstitutionName",
    "InstitutionAddress",
    "InstitutionalDepartmentName",
    "ReferringPhysicianAddress",
    "ReferringPhysicianTelephoneNumbers",
    "PhysiciansOfRecord",
    "PerformingPhysicianName",
    "NameOfPhysiciansReadingStudy",
    "OperatorsName",
    "RequestingPhysician",
    "ScheduledPerformingPhysicianName",
    "RequestAttributesSequence",
    "StationName",
    "DeviceSerialNumber",
    "PerformedProcedureStepID",
    "PerformedProcedureStepDescription",
    "RequestedProcedureID",
    "StudyComments",
)

# Overlays (group 60xx) and curves (group 50xx) can carry burned-in text.
OVERLAY_GROUPS = range(0x6000, 0x6100)
CURVE_GROUPS = range(0x5000, 0x5100)

# Modalities whose pixels often contain burned-in names or dates.
BURNED_IN_RISK_MODALITIES = {"US", "SC", "OT", "XC", "ES", "DX", "CR"}


def removal_list(keep_patient_characteristics: bool, keep_descriptions: bool) -> tuple[str, ...]:
    """Keywords removed for a given set of options."""
    out = list(REMOVE)
    if not keep_patient_characteristics:
        out += PATIENT_CHARACTERISTICS
    if not keep_descriptions:
        out += DESCRIPTIONS
    return tuple(out)
