"""Extract DICOM examination date ranges by proptosis cohort and overall."""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
import gc
import logging
import os
from pathlib import Path
import re
import sys
from typing import Sequence

import pydicom
from pydicom.errors import InvalidDicomError

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional fallback if dotenv absent
    load_dotenv = None


_PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)

DATE_TAG_PRIORITY: tuple[str, ...] = ("StudyDate", "AcquisitionDate", "SeriesDate")
DEFAULT_COHORTS: tuple[str, ...] = ("Proptosis Negative", "Proptosis Positive")
_LEGACY_COHORT_DIRS = {"Proptosis Negative": "Healthy", "Proptosis Positive": "Diseased"}
DEFAULT_MIN_PLAUSIBLE_YEAR: int = 1990
COHORT_SUMMARY_FILENAME: str = "cohort_date_ranges.csv"
CASE_DATES_FILENAME: str = "case_dates.csv"

COHORT_SUMMARY_COLUMNS: tuple[str, ...] = (
    "Cohort",
    "Start Date",
    "End Date",
    "Total Cases",
    "Valid Date Cases",
    "Missing Date Cases",
    "Multi-Date Cases",
    "Suspicious Date Cases",
)
CASE_DATES_COLUMNS: tuple[str, ...] = (
    "Group",
    "Case",
    "Status",
    "Start Date",
    "End Date",
    "All Dates",
    "Date Source",
    "DICOM Files Found",
    "Readable DICOM Files",
    "Suspicious Date",
    "Notes",
)

_DICOM_DATE_RE = re.compile(r"^\d{8}$")


class CaseStatus(str, Enum):
    """Extraction outcome classification for a patient case directory."""

    VALID = "valid"
    MULTI_DATE = "multi_date"
    MISSING_DATE = "missing_date"
    EMPTY = "empty"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class CaseDateRecord:
    """Extracted DICOM date metadata and audit status for one patient directory."""

    group: str
    case: str
    status: CaseStatus
    start_date: date | None
    end_date: date | None
    all_dates: tuple[date, ...]
    date_source: str
    dicom_files_found: int
    readable_dicom_files: int
    suspicious_date: bool
    notes: str


@dataclass(frozen=True)
class CohortDateSummary:
    """Aggregated date span and completeness counts for a cohort or combined All."""

    cohort: str
    start_date: date | None
    end_date: date | None
    total_cases: int
    valid_date_cases: int
    missing_date_cases: int
    multi_date_cases: int
    suspicious_date_cases: int


@dataclass(frozen=True)
class ExtractionReport:
    """Top-level result container across configured cohorts and patient cases."""

    root_path: Path
    cohort_summaries: list[CohortDateSummary]
    case_records: list[CaseDateRecord]
    missing_cohort_dirs: list[str]


def parse_dicom_date(raw_value: object) -> date | None:
    """Parse a raw DICOM DA value (YYYYMMDD) into a validated calendar date."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not _DICOM_DATE_RE.match(text):
        return None
    try:
        return datetime.strptime(text, "%Y%m%d").date()
    except ValueError:
        return None


def is_suspicious_date(
    value: date,
    min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR,
    reference_today: date | None = None,
) -> bool:
    """Return True if a valid calendar date falls outside plausible clinical bounds."""
    today = reference_today if reference_today is not None else date.today()
    lower_bound = date(min_plausible_year, 1, 1)
    return value < lower_bound or value > today


def discover_dicom_files(case_dir: Path) -> list[Path]:
    """Recursively discover all .dcm files (case-insensitive) inside a case directory."""
    return sorted(
        path
        for path in case_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".dcm"
    )


def _select_winning_dates(
    dates_by_tag: dict[str, set[date]],
) -> tuple[str, tuple[date, ...]]:
    """Select sorted distinct dates from the highest-priority populated DICOM tag."""
    for tag in DATE_TAG_PRIORITY:
        tag_dates = dates_by_tag.get(tag)
        if tag_dates:
            return tag, tuple(sorted(tag_dates))
    return "", ()


def extract_case_dates(
    group: str,
    case_dir: Path,
    min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR,
    reference_today: date | None = None,
) -> CaseDateRecord:
    """Extract clinical examination date(s) for a single patient case directory."""
    dcm_files = discover_dicom_files(case_dir)
    total_files = len(dcm_files)
    if total_files == 0:
        logger.warning("Empty patient directory (no .dcm files): %s", case_dir)
        return CaseDateRecord(
            group=group,
            case=case_dir.name,
            status=CaseStatus.EMPTY,
            start_date=None,
            end_date=None,
            all_dates=(),
            date_source="",
            dicom_files_found=0,
            readable_dicom_files=0,
            suspicious_date=False,
            notes="No .dcm files found",
        )

    dates_by_tag: dict[str, set[date]] = {tag: set() for tag in DATE_TAG_PRIORITY}
    readable_count = 0
    unreadable_count = 0
    specific_tags = list(DATE_TAG_PRIORITY)

    for dcm_path in dcm_files:
        dataset = None
        try:
            dataset = pydicom.dcmread(
                dcm_path,
                stop_before_pixels=True,
                specific_tags=specific_tags,
            )
            readable_count += 1
            for tag in DATE_TAG_PRIORITY:
                parsed = parse_dicom_date(dataset.get(tag, None))
                if parsed is not None:
                    dates_by_tag[tag].add(parsed)
        except (InvalidDicomError, OSError, Exception) as exc:
            unreadable_count += 1
            logger.warning("Failed to read DICOM file %s: %s", dcm_path, exc)
        finally:
            if dataset is not None:
                del dataset

    gc.collect()

    notes_parts: list[str] = []
    if unreadable_count > 0:
        notes_parts.append(f"{unreadable_count} unreadable DICOM file(s)")

    if readable_count == 0:
        logger.warning("All %d DICOM file(s) unreadable in case %s", total_files, case_dir)
        return CaseDateRecord(
            group=group,
            case=case_dir.name,
            status=CaseStatus.UNREADABLE,
            start_date=None,
            end_date=None,
            all_dates=(),
            date_source="",
            dicom_files_found=total_files,
            readable_dicom_files=0,
            suspicious_date=False,
            notes="; ".join(notes_parts),
        )

    date_source, winning_dates = _select_winning_dates(dates_by_tag)
    if not winning_dates:
        notes_parts.append("No valid StudyDate/AcquisitionDate/SeriesDate found")
        logger.warning("Missing valid examination date in case %s", case_dir)
        return CaseDateRecord(
            group=group,
            case=case_dir.name,
            status=CaseStatus.MISSING_DATE,
            start_date=None,
            end_date=None,
            all_dates=(),
            date_source="",
            dicom_files_found=total_files,
            readable_dicom_files=readable_count,
            suspicious_date=False,
            notes="; ".join(notes_parts),
        )

    is_multi_date = len(winning_dates) >= 2
    status = CaseStatus.MULTI_DATE if is_multi_date else CaseStatus.VALID
    if is_multi_date:
        notes_parts.append(f"Multiple dates found ({len(winning_dates)})")
        logger.warning(
            "Multiple dates in %s (%s): %s",
            case_dir.name,
            date_source,
            ", ".join(d.isoformat() for d in winning_dates),
        )

    suspicious_dates = [
        d
        for d in winning_dates
        if is_suspicious_date(
            d,
            min_plausible_year=min_plausible_year,
            reference_today=reference_today,
        )
    ]
    suspicious_flag = bool(suspicious_dates)
    if suspicious_flag:
        formatted = ", ".join(d.isoformat() for d in suspicious_dates)
        notes_parts.append(f"Suspicious date(s): {formatted}")
        logger.warning("Suspicious date(s) in case %s: %s", case_dir.name, formatted)

    return CaseDateRecord(
        group=group,
        case=case_dir.name,
        status=status,
        start_date=winning_dates[0],
        end_date=winning_dates[-1],
        all_dates=winning_dates,
        date_source=date_source,
        dicom_files_found=total_files,
        readable_dicom_files=readable_count,
        suspicious_date=suspicious_flag,
        notes="; ".join(notes_parts),
    )


def summarize_cohort(
    cohort: str,
    records: Sequence[CaseDateRecord],
) -> CohortDateSummary:
    """Aggregate case-level records into a cohort date-range summary."""
    valid_records = [
        record
        for record in records
        if record.status in (CaseStatus.VALID, CaseStatus.MULTI_DATE)
    ]
    start_dates = [
        record.start_date for record in valid_records if record.start_date is not None
    ]
    end_dates = [
        record.end_date for record in valid_records if record.end_date is not None
    ]

    total_cases = len(records)
    valid_count = len(valid_records)
    missing_count = total_cases - valid_count
    multi_count = sum(
        1 for record in valid_records if record.status == CaseStatus.MULTI_DATE
    )
    suspicious_count = sum(1 for record in valid_records if record.suspicious_date)

    return CohortDateSummary(
        cohort=cohort,
        start_date=min(start_dates) if start_dates else None,
        end_date=max(end_dates) if end_dates else None,
        total_cases=total_cases,
        valid_date_cases=valid_count,
        missing_date_cases=missing_count,
        multi_date_cases=multi_count,
        suspicious_date_cases=suspicious_count,
    )


def extract_cohort_date_ranges(
    root_path: Path,
    cohorts: Sequence[str] = DEFAULT_COHORTS,
    min_plausible_year: int = DEFAULT_MIN_PLAUSIBLE_YEAR,
    reference_today: date | None = None,
) -> ExtractionReport:
    """Scan configured cohort directories and compute per-cohort and All ranges."""
    root = Path(root_path)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(
            f"Dataset root directory does not exist or is not a directory: {root}"
        )

    cohort_summaries: list[CohortDateSummary] = []
    all_records: list[CaseDateRecord] = []
    missing_cohort_dirs: list[str] = []

    for cohort_name in cohorts:
        cohort_dir = root / cohort_name
        if not cohort_dir.is_dir() and cohort_name in _LEGACY_COHORT_DIRS:
            legacy_dir = root / _LEGACY_COHORT_DIRS[cohort_name]
            if legacy_dir.is_dir():
                cohort_dir = legacy_dir
        if not cohort_dir.is_dir():
            logger.warning("Cohort directory not found: %s", cohort_dir)
            missing_cohort_dirs.append(cohort_name)
            cohort_summaries.append(summarize_cohort(cohort_name, []))
            continue

        case_dirs = sorted(
            (entry for entry in cohort_dir.iterdir() if entry.is_dir()),
            key=lambda path: path.name,
        )
        cohort_records: list[CaseDateRecord] = []
        for case_dir in case_dirs:
            try:
                record = extract_case_dates(
                    group=cohort_name,
                    case_dir=case_dir,
                    min_plausible_year=min_plausible_year,
                    reference_today=reference_today,
                )
            except Exception as exc:  # pragma: no cover - defensive guard
                logger.warning("Unexpected error scanning %s: %s", case_dir, exc)
                record = CaseDateRecord(
                    group=cohort_name,
                    case=case_dir.name,
                    status=CaseStatus.UNREADABLE,
                    start_date=None,
                    end_date=None,
                    all_dates=(),
                    date_source="",
                    dicom_files_found=0,
                    readable_dicom_files=0,
                    suspicious_date=False,
                    notes=f"Case scan error: {exc}",
                )
            cohort_records.append(record)

        cohort_summaries.append(summarize_cohort(cohort_name, cohort_records))
        all_records.extend(cohort_records)

    cohort_summaries.append(summarize_cohort("All", all_records))
    return ExtractionReport(
        root_path=root,
        cohort_summaries=cohort_summaries,
        case_records=all_records,
        missing_cohort_dirs=missing_cohort_dirs,
    )


def _format_iso_date(value: date | None, empty_label: str = "") -> str:
    """Format an optional date as ISO YYYY-MM-DD or return the fallback label."""
    return value.isoformat() if value is not None else empty_label


def format_console_summary(
    report: ExtractionReport,
    summary_csv_path: Path | None = None,
    cases_csv_path: Path | None = None,
) -> str:
    """Render an aligned console summary table and diagnostic anomaly overview."""
    cohort_width = max(
        [len("Cohort"), *(len(summary.cohort) for summary in report.cohort_summaries)]
    )
    header = (
        f"{'Cohort':<{cohort_width}} | {'Start Date':<10} | {'End Date':<10} | "
        f"{'Total Cases':>11} | {'Valid Dates':>11} | {'Missing Dates':>13} | "
        f"{'Multi-Date':>10} | {'Suspicious':>10}"
    )
    divider = (
        f"{'-' * cohort_width}-|-{'-' * 10}-|-{'-' * 10}-|-"
        f"{'-' * 11}-|-{'-' * 11}-|-{'-' * 13}-|-{'-' * 10}-|-{'-' * 10}"
    )
    border = "=" * len(header)

    lines = [
        f"Cohort Date Range Summary (Root: {report.root_path})",
        border,
        header,
        divider,
    ]
    for summary in report.cohort_summaries:
        lines.append(
            f"{summary.cohort:<{cohort_width}} | "
            f"{_format_iso_date(summary.start_date, 'N/A'):<10} | "
            f"{_format_iso_date(summary.end_date, 'N/A'):<10} | "
            f"{summary.total_cases:>11} | "
            f"{summary.valid_date_cases:>11} | "
            f"{summary.missing_date_cases:>13} | "
            f"{summary.multi_date_cases:>10} | "
            f"{summary.suspicious_date_cases:>10}"
        )
    lines.append(border)

    if summary_csv_path is not None:
        lines.append(f"Cohort summary CSV : {summary_csv_path}")
    if cases_csv_path is not None:
        lines.append(f"Per-case audit CSV : {cases_csv_path}")

    if report.missing_cohort_dirs:
        missing_str = ", ".join(report.missing_cohort_dirs)
        lines.append(f"WARNING: Missing cohort directories: {missing_str}")

    status_counts = {
        status: sum(1 for rec in report.case_records if rec.status == status)
        for status in (
            CaseStatus.MISSING_DATE,
            CaseStatus.EMPTY,
            CaseStatus.UNREADABLE,
            CaseStatus.MULTI_DATE,
        )
    }
    suspicious_count = sum(1 for rec in report.case_records if rec.suspicious_date)

    if any(status_counts.values()) or suspicious_count > 0:
        audit_ref = str(cases_csv_path) if cases_csv_path else CASE_DATES_FILENAME
        lines.append("Anomaly Diagnostics:")
        if status_counts[CaseStatus.MISSING_DATE]:
            lines.append(
                f"  - Cases missing valid DICOM date: "
                f"{status_counts[CaseStatus.MISSING_DATE]}"
            )
        if status_counts[CaseStatus.EMPTY]:
            lines.append(
                f"  - Empty patient directories: {status_counts[CaseStatus.EMPTY]}"
            )
        if status_counts[CaseStatus.UNREADABLE]:
            lines.append(
                f"  - Unreadable patient directories: "
                f"{status_counts[CaseStatus.UNREADABLE]}"
            )
        if status_counts[CaseStatus.MULTI_DATE]:
            lines.append(
                f"  - Multi-date patient directories: "
                f"{status_counts[CaseStatus.MULTI_DATE]}"
            )
        if suspicious_count:
            lines.append(
                f"  - Cases with suspicious dates: {suspicious_count}"
            )
        lines.append(f"  See {audit_ref} for per-case details.")

    return "\n".join(lines)


def write_cohort_summary_csv(
    summaries: Sequence[CohortDateSummary],
    output_path: Path,
) -> Path:
    """Write aggregate cohort date-range rows (no patient identifiers) to CSV."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COHORT_SUMMARY_COLUMNS)
        writer.writeheader()
        for summary in summaries:
            writer.writerow(
                {
                    "Cohort": summary.cohort,
                    "Start Date": _format_iso_date(summary.start_date),
                    "End Date": _format_iso_date(summary.end_date),
                    "Total Cases": summary.total_cases,
                    "Valid Date Cases": summary.valid_date_cases,
                    "Missing Date Cases": summary.missing_date_cases,
                    "Multi-Date Cases": summary.multi_date_cases,
                    "Suspicious Date Cases": summary.suspicious_date_cases,
                }
            )
    return destination


def write_case_dates_csv(
    records: Sequence[CaseDateRecord],
    output_path: Path,
) -> Path:
    """Write per-case extracted DICOM dates and audit diagnostics to CSV."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CASE_DATES_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "Group": record.group,
                    "Case": record.case,
                    "Status": record.status.value,
                    "Start Date": _format_iso_date(record.start_date),
                    "End Date": _format_iso_date(record.end_date),
                    "All Dates": "; ".join(d.isoformat() for d in record.all_dates),
                    "Date Source": record.date_source,
                    "DICOM Files Found": record.dicom_files_found,
                    "Readable DICOM Files": record.readable_dicom_files,
                    "Suspicious Date": str(record.suspicious_date),
                    "Notes": record.notes,
                }
            )
    return destination


def configure_logging() -> None:
    """Configure centralized rotating logging in CLI runs with safe fallback."""
    src_dir = str(_PROJECT_ROOT / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    try:
        from logs.loggging_format import set_logging_format

        set_logging_format()
    except Exception:  # pragma: no cover - defensive logging fallback
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s",
        )


def build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for cohort date-range extraction."""
    parser = argparse.ArgumentParser(
        description=(
            "Extract start-to-end DICOM examination dates for Proptosis Negative, "
            "Proptosis Positive, and All cohorts."
        )
    )
    parser.add_argument(
        "--root-path",
        type=Path,
        default=None,
        help="Dataset root containing the cohort directories (defaults to ROOT_PATH)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Output directory for cohort_date_ranges.csv and case_dates.csv "
            "(defaults to RESULTS_PATH or 'results')"
        ),
    )
    parser.add_argument(
        "--cohorts",
        nargs="+",
        default=list(DEFAULT_COHORTS),
        help='Cohort subdirectory names to scan (default: "Proptosis Negative" "Proptosis Positive")',
    )
    parser.add_argument(
        "--min-plausible-year",
        type=int,
        default=DEFAULT_MIN_PLAUSIBLE_YEAR,
        help="Lower-bound year below which dates trigger suspicious warnings (default: 1990)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for cohort date-range extraction."""
    configure_logging()
    if load_dotenv is not None:
        load_dotenv(_PROJECT_ROOT / ".env", override=False)

    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.min_plausible_year < 1:
        print(
            "Error: --min-plausible-year must be a positive integer.",
            file=sys.stderr,
        )
        return 2

    env_root = os.getenv("ROOT_PATH", "").strip()
    resolved_root = args.root_path if args.root_path is not None else (
        Path(env_root) if env_root else None
    )
    if resolved_root is None:
        print(
            "Error: Dataset root path not specified. Pass --root-path or set ROOT_PATH.",
            file=sys.stderr,
        )
        return 2

    if not resolved_root.exists() or not resolved_root.is_dir():
        print(
            f"Error: Dataset root directory not found or invalid: {resolved_root}",
            file=sys.stderr,
        )
        return 1

    env_output = os.getenv("RESULTS_PATH", "").strip()
    resolved_output = args.output_dir if args.output_dir is not None else (
        Path(env_output) if env_output else Path("results")
    )

    # Deliberately ignore START_CASE, END_CASE, and CASE_FILTERS so all cohorts run.
    report = extract_cohort_date_ranges(
        root_path=resolved_root,
        cohorts=tuple(args.cohorts),
        min_plausible_year=args.min_plausible_year,
    )

    summary_csv_path = resolved_output / COHORT_SUMMARY_FILENAME
    cases_csv_path = resolved_output / CASE_DATES_FILENAME
    try:
        resolved_output.mkdir(parents=True, exist_ok=True)
        write_cohort_summary_csv(report.cohort_summaries, summary_csv_path)
        write_case_dates_csv(report.case_records, cases_csv_path)
    except OSError as exc:
        print(
            f"Error: Unable to write output CSV files to {resolved_output}: {exc}",
            file=sys.stderr,
        )
        return 1

    print(
        format_console_summary(
            report,
            summary_csv_path=summary_csv_path,
            cases_csv_path=cases_csv_path,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
