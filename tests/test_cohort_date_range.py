"""Unit and integration tests for scripts/extract_cohort_date_ranges.py."""

from __future__ import annotations

import contextlib
import csv
from datetime import date, timedelta
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

from scripts.extract_cohort_date_ranges import (
    CASE_DATES_COLUMNS,
    CASE_DATES_FILENAME,
    COHORT_SUMMARY_COLUMNS,
    COHORT_SUMMARY_FILENAME,
    CaseStatus,
    extract_case_dates,
    extract_cohort_date_ranges,
    format_console_summary,
    is_suspicious_date,
    main,
    parse_dicom_date,
)


def write_synthetic_dicom(
    path: Path,
    *,
    study_date: str | None = None,
    acquisition_date: str | None = None,
    series_date: str | None = None,
    content_date: str | None = None,
) -> Path:
    """Write a minimal valid DICOM file with configurable header date tags."""
    path.parent.mkdir(parents=True, exist_ok=True)

    file_meta = FileMetaDataset()
    file_meta.MediaStorageSOPClassUID = CTImageStorage
    file_meta.MediaStorageSOPInstanceUID = generate_uid()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian

    dataset = FileDataset(
        str(path),
        {},
        file_meta=file_meta,
        preamble=b"\0" * 128,
    )
    dataset.PatientName = "ANON^TEST"
    dataset.SOPClassUID = CTImageStorage
    dataset.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID

    tag_map = (
        ((0x0008, 0x0020), study_date),
        ((0x0008, 0x0021), series_date),
        ((0x0008, 0x0022), acquisition_date),
        ((0x0008, 0x0023), content_date),
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for tag, value in tag_map:
            if value is not None:
                dataset.add_new(tag, "DA", value)
        dataset.save_as(str(path), enforce_file_format=True)

    return path


class TestCohortDateRangeExtraction(unittest.TestCase):
    """Test suite for cohort DICOM date-range extraction."""

    def test_parse_dicom_date_valid_and_invalid(self) -> None:
        self.assertEqual(parse_dicom_date("20220315"), date(2022, 3, 15))
        self.assertEqual(parse_dicom_date(" 20200229 "), date(2020, 2, 29))

        for bad in (
            None,
            "",
            "   ",
            "00000000",
            "20230230",
            "20210229",
            "2022-03-15",
            "notadate",
            "2022031",
            "202203151",
        ):
            with self.subTest(raw=bad):
                self.assertIsNone(parse_dicom_date(bad))

    def test_is_suspicious_date_bounds(self) -> None:
        today = date(2026, 12, 1)
        self.assertTrue(is_suspicious_date(date(1989, 12, 31), 1990, today))
        self.assertFalse(is_suspicious_date(date(1990, 1, 1), 1990, today))
        self.assertFalse(is_suspicious_date(today, 1990, today))
        self.assertTrue(
            is_suspicious_date(today + timedelta(days=1), 1990, today)
        )
        self.assertFalse(is_suspicious_date(date(1985, 5, 1), 1980, today))

    def test_tag_precedence_and_exclude_content_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            case_study = root / "P_STUDY"
            write_synthetic_dicom(
                case_study / "a.dcm",
                study_date="20220110",
                acquisition_date="20220111",
                series_date="20220112",
                content_date="20250101",
            )
            rec_study = extract_case_dates("Healthy", case_study)
            self.assertEqual(rec_study.status, CaseStatus.VALID)
            self.assertEqual(rec_study.date_source, "StudyDate")
            self.assertEqual(rec_study.all_dates, (date(2022, 1, 10),))

            case_acq = root / "P_ACQ"
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                write_synthetic_dicom(
                    case_acq / "a.dcm",
                    study_date="00000000",
                    acquisition_date="20210520",
                    series_date="20210521",
                    content_date="20250101",
                )
                rec_acq = extract_case_dates("Healthy", case_acq)
            self.assertEqual(rec_acq.status, CaseStatus.VALID)
            self.assertEqual(rec_acq.date_source, "AcquisitionDate")
            self.assertEqual(rec_acq.all_dates, (date(2021, 5, 20),))

            case_series = root / "P_SERIES"
            write_synthetic_dicom(
                case_series / "a.dcm",
                series_date="20201102",
                content_date="20250101",
            )
            rec_series = extract_case_dates("Healthy", case_series)
            self.assertEqual(rec_series.status, CaseStatus.VALID)
            self.assertEqual(rec_series.date_source, "SeriesDate")
            self.assertEqual(rec_series.all_dates, (date(2020, 11, 2),))

            case_content_only = root / "P_CONTENT_ONLY"
            content_dcm = write_synthetic_dicom(
                case_content_only / "a.dcm",
                content_date="20240601",
            )
            os.utime(content_dcm, (1700000000, 1700000000))
            rec_content = extract_case_dates("Healthy", case_content_only)
            self.assertEqual(rec_content.status, CaseStatus.MISSING_DATE)
            self.assertEqual(rec_content.date_source, "")
            self.assertEqual(rec_content.all_dates, ())
            self.assertIsNone(rec_content.start_date)
            self.assertIsNone(rec_content.end_date)

    def test_recursive_discovery_and_ignored_non_dicom_and_extra_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # Nested arbitrary filenames + uppercase .DCM + stray files
            p1 = root / "Proptosis Negative" / "CASE_NESTED"
            write_synthetic_dicom(
                p1 / "series_a" / "nested" / "slice_alpha.DCM",
                study_date="20210301",
            )
            (p1 / "notes.txt").write_text("not dicom", encoding="utf-8")
            (p1 / ".DS_Store").write_bytes(b"\x00\x01")

            (p1.parent / "stray_readme.csv").write_text("x", encoding="utf-8")

            p2 = root / "Proptosis Positive" / "CASE_DIS"
            write_synthetic_dicom(p2 / "img_0007.dcm", study_date="20191215")

            # Extra non-cohort folder should be ignored by default
            write_synthetic_dicom(
                root / "Archive" / "EXTRA_CASE" / "1.dcm",
                study_date="20100101",
            )

            report = extract_cohort_date_ranges(root)
            summaries = {s.cohort: s for s in report.cohort_summaries}
            self.assertEqual(list(summaries), ["Proptosis Negative", "Proptosis Positive", "All"])
            self.assertEqual(summaries["Proptosis Negative"].total_cases, 1)
            self.assertEqual(summaries["Proptosis Negative"].start_date, date(2021, 3, 1))
            self.assertEqual(summaries["Proptosis Positive"].total_cases, 1)
            self.assertEqual(summaries["Proptosis Positive"].start_date, date(2019, 12, 15))
            self.assertEqual(summaries["All"].total_cases, 2)
            self.assertEqual(summaries["All"].start_date, date(2019, 12, 15))
            self.assertEqual(summaries["All"].end_date, date(2021, 3, 1))

    def test_all_five_case_statuses_mixed_corrupt_multi_date_and_suspicious(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref_today = date(2026, 12, 1)

            # 1. Valid
            write_synthetic_dicom(
                root / "Healthy" / "H_VALID" / "1.dcm",
                study_date="20220410",
            )

            # 2. Multi-date (should contribute both 2018-01-05 and 2024-09-20)
            write_synthetic_dicom(
                root / "Healthy" / "H_MULTI" / "s1.dcm",
                study_date="20240920",
            )
            write_synthetic_dicom(
                root / "Healthy" / "H_MULTI" / "s2.dcm",
                study_date="20180105",
            )

            # 3. Empty directory
            (root / "Healthy" / "H_EMPTY").mkdir(parents=True)

            # 4. Completely unreadable directory
            bad_dir = root / "Diseased" / "D_UNREADABLE"
            bad_dir.mkdir(parents=True)
            (bad_dir / "corrupt.dcm").write_bytes(b"NOT_A_DICOM_FILE")

            # 5. Mixed corrupt + valid slice
            mixed_dir = root / "Diseased" / "D_MIXED"
            mixed_dir.mkdir(parents=True)
            (mixed_dir / "00_corrupt.dcm").write_bytes(b"BROKEN")
            write_synthetic_dicom(
                mixed_dir / "01_good.dcm",
                study_date="20210707",
            )

            # 6. Missing / malformed calendar date
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                write_synthetic_dicom(
                    root / "Diseased" / "D_MISSING_DATE" / "1.dcm",
                    study_date="20230230",
                    acquisition_date="notadate",
                )

                # 7. Suspicious pre-1990 date
                write_synthetic_dicom(
                    root / "Diseased" / "D_SUSPICIOUS" / "1.dcm",
                    study_date="19000101",
                )

                report = extract_cohort_date_ranges(
                    root,
                    min_plausible_year=1990,
                    reference_today=ref_today,
                )

            records = {(r.group, r.case): r for r in report.case_records}
            negative = "Proptosis Negative"
            positive = "Proptosis Positive"
            self.assertEqual(records[(negative, "H_VALID")].status, CaseStatus.VALID)
            self.assertEqual(
                records[(negative, "H_MULTI")].status, CaseStatus.MULTI_DATE
            )
            self.assertEqual(
                records[(negative, "H_MULTI")].all_dates,
                (date(2018, 1, 5), date(2024, 9, 20)),
            )
            self.assertEqual(records[(negative, "H_EMPTY")].status, CaseStatus.EMPTY)
            self.assertEqual(
                records[(positive, "D_UNREADABLE")].status, CaseStatus.UNREADABLE
            )
            self.assertEqual(records[(positive, "D_MIXED")].status, CaseStatus.VALID)
            self.assertEqual(records[(positive, "D_MIXED")].dicom_files_found, 2)
            self.assertEqual(records[(positive, "D_MIXED")].readable_dicom_files, 1)
            self.assertIn("1 unreadable DICOM", records[(positive, "D_MIXED")].notes)
            self.assertEqual(
                records[(positive, "D_MISSING_DATE")].status,
                CaseStatus.MISSING_DATE,
            )
            susp_rec = records[(positive, "D_SUSPICIOUS")]
            self.assertEqual(susp_rec.status, CaseStatus.VALID)
            self.assertTrue(susp_rec.suspicious_date)
            self.assertIn("1900-01-01", susp_rec.notes)

            summaries = {s.cohort: s for s in report.cohort_summaries}
            healthy = summaries[negative]
            diseased = summaries[positive]
            all_sum = summaries["All"]

            self.assertEqual(healthy.total_cases, 3)
            self.assertEqual(healthy.valid_date_cases, 2)
            self.assertEqual(healthy.missing_date_cases, 1)
            self.assertEqual(healthy.multi_date_cases, 1)
            self.assertEqual(healthy.start_date, date(2018, 1, 5))
            self.assertEqual(healthy.end_date, date(2024, 9, 20))

            self.assertEqual(diseased.total_cases, 4)
            self.assertEqual(diseased.valid_date_cases, 2)
            self.assertEqual(diseased.missing_date_cases, 2)
            self.assertEqual(diseased.suspicious_date_cases, 1)
            self.assertEqual(diseased.start_date, date(1900, 1, 1))
            self.assertEqual(diseased.end_date, date(2021, 7, 7))

            self.assertEqual(
                all_sum.total_cases, healthy.total_cases + diseased.total_cases
            )
            self.assertEqual(
                all_sum.valid_date_cases,
                healthy.valid_date_cases + diseased.valid_date_cases,
            )
            self.assertEqual(
                all_sum.missing_date_cases,
                healthy.missing_date_cases + diseased.missing_date_cases,
            )
            self.assertEqual(all_sum.start_date, date(1900, 1, 1))
            self.assertEqual(all_sum.end_date, date(2024, 9, 20))

    def test_edge_cases_single_case_missing_cohort_and_zero_valid_dates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Only Healthy exists with a single case; Diseased is missing
            write_synthetic_dicom(
                root / "Healthy" / "ONLY_ONE" / "1.dcm",
                study_date="20230615",
            )
            report = extract_cohort_date_ranges(root)
            self.assertEqual(report.missing_cohort_dirs, ["Proptosis Positive"])

            summaries = {s.cohort: s for s in report.cohort_summaries}
            self.assertEqual(summaries["Proptosis Negative"].start_date, date(2023, 6, 15))
            self.assertEqual(summaries["Proptosis Negative"].end_date, date(2023, 6, 15))
            self.assertIsNone(summaries["Proptosis Positive"].start_date)
            self.assertIsNone(summaries["Proptosis Positive"].end_date)
            self.assertEqual(summaries["All"].start_date, date(2023, 6, 15))
            self.assertEqual(summaries["All"].end_date, date(2023, 6, 15))

            summary_text = format_console_summary(report)
            self.assertIn("N/A", summary_text)
            self.assertIn("Missing cohort directories: Proptosis Positive", summary_text)

        # Zero valid dates across all cohorts
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Healthy" / "EMPTY_H").mkdir(parents=True)
            (root / "Diseased" / "EMPTY_D").mkdir(parents=True)
            report = extract_cohort_date_ranges(root)
            summaries = {s.cohort: s for s in report.cohort_summaries}
            for cohort_name in ("Proptosis Negative", "Proptosis Positive", "All"):
                self.assertIsNone(summaries[cohort_name].start_date)
                self.assertIsNone(summaries[cohort_name].end_date)
                self.assertEqual(summaries[cohort_name].valid_date_cases, 0)

    def test_cli_explicit_paths_csv_contracts_and_error_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_root = tmp_path / "data"
            out_dir = tmp_path / "out"

            write_synthetic_dicom(
                data_root / "Proptosis Negative" / "PATIENT_A" / "1.dcm",
                study_date="20200114",
            )
            write_synthetic_dicom(
                data_root / "Proptosis Positive" / "PATIENT_B" / "1.dcm",
                acquisition_date="20240210",
            )
            (data_root / "Proptosis Negative" / "PATIENT_EMPTY").mkdir(parents=True)

            stdout_buf = io.StringIO()
            with (
                patch("scripts.extract_cohort_date_ranges.configure_logging"),
                patch("scripts.extract_cohort_date_ranges.load_dotenv", None),
                contextlib.redirect_stdout(stdout_buf),
            ):
                exit_code = main(
                    [
                        "--root-path",
                        str(data_root),
                        "--output-dir",
                        str(out_dir),
                    ]
                )

            self.assertEqual(exit_code, 0)
            console_out = stdout_buf.getvalue()
            self.assertIn("Proptosis Negative", console_out)
            self.assertIn("Proptosis Positive", console_out)
            self.assertIn("All", console_out)
            self.assertIn("2020-01-14", console_out)
            self.assertIn("2024-02-10", console_out)

            summary_csv = out_dir / COHORT_SUMMARY_FILENAME
            cases_csv = out_dir / CASE_DATES_FILENAME
            self.assertTrue(summary_csv.is_file())
            self.assertTrue(cases_csv.is_file())

            with summary_csv.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(tuple(reader.fieldnames or ()), COHORT_SUMMARY_COLUMNS)
                summary_rows = list(reader)

            self.assertEqual(
                [r["Cohort"] for r in summary_rows],
                ["Proptosis Negative", "Proptosis Positive", "All"],
            )
            self.assertEqual(summary_rows[0]["Start Date"], "2020-01-14")
            self.assertEqual(summary_rows[0]["Total Cases"], "2")
            self.assertEqual(summary_rows[0]["Missing Date Cases"], "1")
            self.assertEqual(summary_rows[2]["Start Date"], "2020-01-14")
            self.assertEqual(summary_rows[2]["End Date"], "2024-02-10")
            # Aggregate summary CSV must contain zero patient identifiers
            summary_raw = summary_csv.read_text(encoding="utf-8")
            self.assertNotIn("PATIENT_A", summary_raw)
            self.assertNotIn("PATIENT_B", summary_raw)

            with cases_csv.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(tuple(reader.fieldnames or ()), CASE_DATES_COLUMNS)
                case_rows = list(reader)

            self.assertEqual(len(case_rows), 3)
            self.assertEqual(
                [(r["Group"], r["Case"]) for r in case_rows],
                [
                    ("Proptosis Negative", "PATIENT_A"),
                    ("Proptosis Negative", "PATIENT_EMPTY"),
                    ("Proptosis Positive", "PATIENT_B"),
                ],
            )
            self.assertEqual(case_rows[0]["Date Source"], "StudyDate")
            self.assertEqual(case_rows[1]["Status"], "empty")
            self.assertEqual(case_rows[2]["Date Source"], "AcquisitionDate")

            # Missing root directory returns non-zero (1)
            stderr_buf = io.StringIO()
            with (
                patch("scripts.extract_cohort_date_ranges.configure_logging"),
                patch("scripts.extract_cohort_date_ranges.load_dotenv", None),
                contextlib.redirect_stderr(stderr_buf),
            ):
                missing_exit = main(["--root-path", str(tmp_path / "does_not_exist")])
            self.assertEqual(missing_exit, 1)

            # Missing ROOT_PATH & no --root-path returns non-zero (2)
            stderr_buf = io.StringIO()
            with (
                patch("scripts.extract_cohort_date_ranges.configure_logging"),
                patch("scripts.extract_cohort_date_ranges.load_dotenv", None),
                patch.dict(os.environ, {}, clear=True),
                contextlib.redirect_stderr(stderr_buf),
            ):
                unset_exit = main([])
            self.assertEqual(unset_exit, 2)

    def test_cli_env_fallbacks_and_ignores_pipeline_resume_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_root = tmp_path / "data"
            out_dir = tmp_path / "env_out"

            write_synthetic_dicom(
                data_root / "Healthy" / "CASE_01" / "1.dcm",
                study_date="20200301",
            )
            write_synthetic_dicom(
                data_root / "Healthy" / "CASE_02" / "1.dcm",
                study_date="20231111",
            )
            write_synthetic_dicom(
                data_root / "Diseased" / "CASE_03" / "1.dcm",
                study_date="20210819",
            )

            env_overrides = {
                "ROOT_PATH": str(data_root),
                "RESULTS_PATH": str(out_dir),
                "START_CASE": "CASE_02",
                "END_CASE": "CASE_02",
                "CASE_FILTERS": "CASE_02",
            }
            stdout_buf = io.StringIO()
            with (
                patch("scripts.extract_cohort_date_ranges.configure_logging"),
                patch("scripts.extract_cohort_date_ranges.load_dotenv", None),
                patch.dict(os.environ, env_overrides, clear=True),
                contextlib.redirect_stdout(stdout_buf),
            ):
                exit_code = main([])

            self.assertEqual(exit_code, 0)
            with (out_dir / COHORT_SUMMARY_FILENAME).open(
                encoding="utf-8", newline=""
            ) as handle:
                rows = {r["Cohort"]: r for r in csv.DictReader(handle)}

            self.assertEqual(rows["Proptosis Negative"]["Total Cases"], "2")
            self.assertEqual(rows["Proptosis Negative"]["Start Date"], "2020-03-01")
            self.assertEqual(rows["Proptosis Negative"]["End Date"], "2023-11-11")
            self.assertEqual(rows["Proptosis Positive"]["Total Cases"], "1")
            self.assertEqual(rows["All"]["Total Cases"], "3")


if __name__ == "__main__":
    unittest.main()
