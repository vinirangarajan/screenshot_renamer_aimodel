"""Unit tests for text cleaning, field extraction, name building, and undo log."""

import tempfile
import unittest
from pathlib import Path

from src.extract import extract_date, extract_fields
from src.export_nano import export_nano_model, predict_nano
from src.namer import build_name
from src.text_clean import clean_text
from src.undo import record_and_rename, undo_last_batch


class TestTextClean(unittest.TestCase):
    def test_preserves_2d_3d_and_strips_numbers(self):
        out = clean_text("Mirzapur (A) Hindi, 2D 2026-09-13 DOLBY 3D!")
        self.assertIn("twod", out)
        self.assertIn("threed", out)
        self.assertNotIn("2026", out)


class TestExtract(unittest.TestCase):
    def test_glued_dates(self):
        self.assertEqual(extract_date("Depanre*13.1520-Sep-2c26"), "2026-09-20")
        self.assertEqual(extract_date("MARCH28,2026 AVERY"), "2026-03-28")
        self.assertEqual(extract_date("18/02/2023 INR240.00"), "2023-02-18")
        self.assertEqual(extract_date("1Feb2011 Opening"), "2011-02-01")

    def test_file_fallback_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "nodate.png"
            f.write_bytes(b"png")
            d = extract_date("no date here at all", file_path=f)
            self.assertRegex(d, r"^\d{4}-\d{2}-\d{2}$")

    def test_movie_ticket_utility_chatapp(self):
        mf = extract_fields("movie", "Toxic: A Fairy Tale for Grown-ups (Hindi) - Hindi (A) Wed,26Aug/11:30AM")
        self.assertEqual(mf["movie_name"], "Toxic")
        self.assertRegex(mf["date"], r"^\d{4}-08-26$")

        tf = extract_fields("ticket", "IRCTC JALANDHARCITY(JUC) SABARMATIBO(5BIB) 20-Sep-2c26")
        self.assertEqual(tf["mode"], "train")
        self.assertEqual(tf["route"], "JALANDHAR-SABARMATI")
        self.assertEqual(tf["date"], "2026-09-20")

        uf = extract_fields("utility", "JioFiber Recharge successful 2026-09-05")
        self.assertEqual(uf["provider"], "jio")
        self.assertEqual(uf["date"], "2026-09-05")

        cf = extract_fields("chatapp", "9:41 AM Avery MARCH28,2026 Senda chat")
        self.assertEqual(cf["app"], "snapchat")
        self.assertEqual(cf["date"], "2026-03-28")


class TestNamerAndUndo(unittest.TestCase):
    def test_build_name_and_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            n1 = build_name("movie", {"movie_name": "Toxic: Part 1?", "date": "2026-08-26"}, ".PNG", target_dir=d)
            self.assertEqual(n1, "movie_toxic-part-1_2026-08-26.png")
            (d / n1).write_bytes(b"x")
            n2 = build_name("movie", {"movie_name": "Toxic: Part 1?", "date": "2026-08-26"}, ".PNG", target_dir=d)
            self.assertEqual(n2, "movie_toxic-part-1_2026-08-26_2.png")

    def test_record_rename_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            log_path = d / "undo.json"
            src = d / "Screenshot_1.png"
            dst = d / "utility_jio_2026-09-05.png"
            src.write_bytes(b"data")

            record_and_rename(src, dst, batch_id="b1", log_path=log_path)
            self.assertFalse(src.exists())
            self.assertTrue(dst.exists())
            self.assertTrue(log_path.exists())

            res = undo_last_batch(log_path=log_path)
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0][2], "restored")
            self.assertTrue(src.exists())
            self.assertFalse(dst.exists())


class TestNanoModel(unittest.TestCase):
    def test_export_and_inference_size_and_predictions(self):
        csv_path = Path("ocr_text_v2.csv")
        if not csv_path.exists():
            self.skipTest("ocr_text_v2.csv not present")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nano_model.json"
            data = export_nano_model(csv_path, output_path=out, max_features=4000)
            self.assertLess(out.stat().st_size, 300 * 1024)
            label, conf, auto = predict_nano(
                "Electronic Reservation Slip (ERS) IRCTC Boarding From JALANDHARCITY(JUC) To SABARMATIBO(SBIB) "
                "Departure 13:15 20-Sep-2026 Arrival 14:05 21-Sep-2026 PNR Train No. Name Class Sleeper (SL) Quota",
                data,
            )
            self.assertEqual(label, "ticket")
            self.assertTrue(auto)
            self.assertGreater(conf, 0.7)


if __name__ == "__main__":
    unittest.main()

