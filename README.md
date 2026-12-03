# dicom-deid

[![CI](https://github.com/amina-bzd/dicom-deid/actions/workflows/ci.yml/badge.svg)](https://github.com/amina-bzd/dicom-deid/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![License](https://img.shields.io/badge/license-MIT-green)

De-identify a folder of DICOM files in one command, before the data leaves the hospital: **stable pseudonyms, consistent UIDs, shifted dates, private tags removed, and a `verify` step** you can run in CI.

```bash
dicom-deid run incoming/ deidentified/ --salt "$PROJECT_SECRET" --mapping private/mapping.csv
dicom-deid verify deidentified/
```

## What it does to a file

Real output on the synthetic test data (no real patient data anywhere in this repo):

| Tag | Before | After |
|---|---|---|
| PatientName | `Doe^Jane` | `ANON-19E7474CBC` |
| PatientID | `PID-001` | `ANON-19E7474CBC` |
| PatientBirthDate | `19800101` | empty |
| PatientAddress, InstitutionName | `1 Calle Falsa, Sevilla`, `Hospital General` | removed |
| ReferringPhysicianName, ConsultingPhysicianName | `Smith^John`, `Garcia^Ana` | empty |
| AccessionNumber | `ACC123` | empty |
| StudyDate | `20240315` | `20230511` (shifted 309 days, same for all of this patient's files) |
| AcquisitionDateTime | `20240315101500.000` | `20230511101500.000` (time of day kept) |
| StudyDescription | `Brain MRI for Jane Doe` | removed (keep with `--keep-descriptions`) |
| StudyInstanceUID | `1.2.826.0.1.3680043.8.498.6267…` | `1.2.826.0.1.3680043.8.498.3461…` (same new UID in every file of the study) |
| SOPClassUID | `1.2.840.10008.5.1.4.1.1.4` | unchanged (standard UID) |
| Private vendor tags, overlays | present | removed |
| PatientIdentityRemoved | absent | `YES` |

Output files are named from the new identifiers only, because original folder names often contain patient names:

```text
deidentified/ANON-19E7474CBC/study-784513071738/series-538085354641/9461688341014047.dcm
```

## Install

```bash
pip install git+https://github.com/amina-bzd/dicom-deid.git
```

## Usage

```bash
# 1. See what would change, write nothing
dicom-deid run incoming/ deidentified/ --salt "$PROJECT_SECRET" --dry-run

# 2. De-identify; keep the mapping file somewhere private
dicom-deid run incoming/ deidentified/ --salt "$PROJECT_SECRET" --mapping private/mapping.csv

# 3. Check the result (exit code 1 if anything is left)
dicom-deid verify deidentified/
```

Example run:

```text
Files: 4 seen, 3 DICOM, 1 skipped (not DICOM), 3 written
Patients: 2 (ANON-19E7474CBC, ANON-236CD37330)

Changed (number of files):
  AccessionNumber            emptied  (3)
  ConsultingPhysicianName    emptied (person name)  (3)
  FrameOfReferenceUID        UID replaced  (3)
  InstitutionName            removed  (3)
  ...
Mapping written to private/mapping.csv. It re-identifies patients: never share or commit it.
```

| Option | Default | Effect |
|---|---|---|
| `--salt` / `DICOM_DEID_SALT` | random | Secret that keeps pseudonyms, UIDs and date shifts the same across runs. Use one per project and store it like a password |
| `--dates shift\|remove\|keep` | `shift` | Shift every date by 1–365 days per patient (intervals between visits are preserved), empty them, or keep them |
| `--mapping FILE` | off | Write `pseudonym → original ID, name, date shift`. Refused inside the output folder |
| `--keep-patient-characteristics` | off | Keep sex, age, size and weight (often needed for research) |
| `--keep-descriptions` | off | Keep study/series descriptions and protocol names (check them for names first) |
| `--keep-private` | off | Keep vendor private tags |
| `--keep-structure` | off | Mirror the input paths instead of renaming |
| `--prefix` | `ANON` | Pseudonym prefix |
| `--dry-run` | off | Report only |

## How it works

- **Profile:** a practical subset of the DICOM PS3.15 Annex E *Basic Application Level Confidentiality Profile* ([`profile.py`](src/dicom_deid/profile.py)): about 50 identifying tags are removed or emptied, and any other person-name (PN) field is emptied too.
- **Pseudonyms:** `ANON-` + the first 10 hex characters of an HMAC-SHA256 of the patient ID with your salt. Same patient and salt → same pseudonym, without storing a table.
- **UIDs:** every UID that is not a standard DICOM UID (`1.2.840.10008.*`) is replaced with a UID derived from the salt and the original, so studies, series and references inside sequences stay linked.
- **Dates:** one offset per patient, so the time between scans stays correct. `LongitudinalTemporalInformationModified` records what was done.
- **Nested sequences** are processed recursively; overlays and curves are removed.
- **Originals are never modified.** The tool refuses to write inside the input folder or into a non-empty folder.

## Limits: read before using on real data

- **Burned-in text is not removed.** Ultrasound, screenshots and some X-ray images can show names in the pixels. The tool flags files with `BurnedInAnnotation = YES` or a high-risk modality; check those by eye or use a pixel-scrubbing tool.
- **Free-text fields** outside the profile can still contain names. Run `--dry-run`, look at your vendors' tags, and extend `profile.py` if needed.
- **Pseudonymised data is still personal data under GDPR.** This tool reduces risk; it does not replace your institution's data-protection and ethics approval.

## Python API

```python
from dicom_deid import Options, deidentify_folder, verify_folder

report = deidentify_folder("incoming", "deidentified", Options(salt="project-secret", dates="shift"))
print(report.files_written, report.patients)
assert verify_folder("deidentified") == {}
```

## Development

```bash
pip install -e ".[dev]"
pytest            # 20 tests on synthetic DICOM files
ruff check . && ruff format --check .
```

```text
src/dicom_deid/
  profile.py   which tags are removed, emptied or pseudonymised
  core.py      de-identifies one dataset (pseudonyms, UIDs, dates, private tags)
  batch.py     folder processing, safe output paths, mapping CSV
  verify.py    checks that nothing identifying is left
  cli.py       the dicom-deid command (Typer)
tests/         synthetic DICOM builders and tests
```

## License

MIT © 2026 Amina Bouzid
