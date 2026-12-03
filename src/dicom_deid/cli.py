"""Command line: ``dicom-deid run`` and ``dicom-deid verify``."""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from .batch import Report, deidentify_folder
from .core import DATE_POLICIES, Options
from .verify import verify_folder

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="De-identify DICOM folders with stable pseudonyms, consistent UIDs and shifted dates.",
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"dicom-deid {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    """De-identify DICOM folders."""


def _print_report(report: Report, limit: int = 15) -> None:
    verb = "Would change" if report.dry_run else "Changed"
    typer.echo(
        f"Files: {report.files_seen} seen, {report.files_seen - len(report.skipped)} DICOM, "
        f"{len(report.skipped)} skipped (not DICOM), {report.files_written} written"
    )
    typer.echo(f"Patients: {len(report.patients)} ({', '.join(sorted(report.patients)[:5])}"
               f"{', ...' if len(report.patients) > 5 else ''})")  # fmt: skip
    if report.changes:
        typer.echo(f"\n{verb} (number of files):")
        width = max(len(k) for k, _ in report.changes)
        for (kw, action), n in sorted(report.changes.items(), key=lambda x: (-x[1], x[0]))[:limit]:
            typer.echo(f"  {kw.ljust(width)}  {action}  ({n})")
        if len(report.changes) > limit:
            typer.echo(f"  ... and {len(report.changes) - limit} more")
    if report.warnings:
        typer.secho(f"\nCheck the pixels of {len(report.warnings)} file(s):", fg=typer.colors.YELLOW)
        for path, warns in list(report.warnings.items())[:limit]:
            typer.echo(f"  {path}: {'; '.join(warns)}")


@app.command()
def run(
    input_dir: Annotated[Path, typer.Argument(help="Folder with the original DICOM files (never modified).")],
    output_dir: Annotated[Path, typer.Argument(help="Empty or new folder for the de-identified files.")],
    salt: Annotated[
        str | None,
        typer.Option(
            envvar="DICOM_DEID_SALT",
            help="Secret that keeps pseudonyms, UIDs and date shifts stable between runs.",
        ),
    ] = None,
    dates: Annotated[str, typer.Option(help=f"What to do with dates: {', '.join(DATE_POLICIES)}.")] = "shift",
    prefix: Annotated[str, typer.Option(help="Pseudonym prefix, e.g. ANON-3F9C2A71B0.")] = "ANON",
    mapping: Annotated[
        Path | None,
        typer.Option(help="Write a pseudonym -> real identity CSV here (keep it private!)."),
    ] = None,
    keep_private: Annotated[bool, typer.Option(help="Keep vendor private tags.")] = False,
    keep_patient_characteristics: Annotated[
        bool, typer.Option(help="Keep sex, age, size and weight.")
    ] = False,
    keep_descriptions: Annotated[
        bool, typer.Option(help="Keep study/series descriptions and protocol names.")
    ] = False,
    keep_structure: Annotated[
        bool, typer.Option(help="Mirror input file paths (they may contain names!).")
    ] = False,
    dry_run: Annotated[bool, typer.Option(help="Show what would change; write nothing.")] = False,
) -> None:
    """De-identify every DICOM file in INPUT_DIR into OUTPUT_DIR."""
    if dates not in DATE_POLICIES:
        raise typer.BadParameter(f"choose one of {', '.join(DATE_POLICIES)}", param_hint="--dates")
    if not salt:
        salt = secrets.token_hex(16)
        typer.secho(
            "No salt given: pseudonyms, UIDs and date shifts will differ on the next run. "
            "Pass --salt or set DICOM_DEID_SALT to keep them stable.",
            fg=typer.colors.YELLOW,
        )
    options = Options(
        salt=salt,
        prefix=prefix,
        dates=dates,
        keep_private=keep_private,
        keep_patient_characteristics=keep_patient_characteristics,
        keep_descriptions=keep_descriptions,
    )
    try:
        report = deidentify_folder(input_dir, output_dir, options, dry_run, keep_structure, mapping)
    except (ValueError, FileExistsError, NotADirectoryError) as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc
    _print_report(report)
    if mapping and not dry_run:
        typer.secho(
            f"\nMapping written to {mapping}. It re-identifies patients: never share or commit it.",
            fg=typer.colors.YELLOW,
        )


@app.command()
def verify(
    path: Annotated[Path, typer.Argument(help="De-identified file or folder to check.")],
    allow_private: Annotated[bool, typer.Option(help="Do not flag private tags.")] = False,
) -> None:
    """Check that no direct identifiers are left. Exit code 1 if any file fails."""
    problems = verify_folder(path, allow_private)
    if not problems:
        typer.secho("OK: no direct identifiers found.", fg=typer.colors.GREEN)
        return
    typer.secho(f"{len(problems)} file(s) failed:", fg=typer.colors.RED)
    for f, issues in list(problems.items())[:30]:
        typer.echo(f"  {f}: {'; '.join(issues)}")
    raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
