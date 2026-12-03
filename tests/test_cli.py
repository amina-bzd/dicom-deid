from typer.testing import CliRunner

from dicom_deid.cli import app

from .helpers import make_study_folder

runner = CliRunner()


def test_run_then_verify(tmp_path):
    src = make_study_folder(tmp_path)
    out, mapping = tmp_path / "out", tmp_path / "mapping.csv"
    result = runner.invoke(app, ["run", str(src), str(out), "--salt", "s3cret", "--mapping", str(mapping)])
    assert result.exit_code == 0, result.output
    assert "Changed" in result.output and "Mapping written" in result.output
    assert mapping.exists()

    ok = runner.invoke(app, ["verify", str(out)])
    assert ok.exit_code == 0 and "OK" in ok.output
    bad = runner.invoke(app, ["verify", str(src)])
    assert bad.exit_code == 1 and "failed" in bad.output


def test_dry_run_and_salt_from_environment(tmp_path):
    src = make_study_folder(tmp_path)
    result = runner.invoke(
        app, ["run", str(src), str(tmp_path / "out"), "--dry-run"], env={"DICOM_DEID_SALT": "x"}
    )
    assert result.exit_code == 0
    assert "Would change" in result.output
    assert "No salt given" not in result.output


def test_missing_salt_warns(tmp_path):
    src = make_study_folder(tmp_path)
    result = runner.invoke(app, ["run", str(src), str(tmp_path / "out")], env={"DICOM_DEID_SALT": ""})
    assert result.exit_code == 0
    assert "No salt given" in result.output


def test_bad_arguments(tmp_path):
    src = make_study_folder(tmp_path)
    assert runner.invoke(app, ["run", str(src), str(tmp_path / "o"), "--dates", "sometimes"]).exit_code == 2
    assert runner.invoke(app, ["run", str(src), str(src / "inside"), "--salt", "x"]).exit_code == 2
    assert "dicom-deid" in runner.invoke(app, ["--version"]).output
