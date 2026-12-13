import ast
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from rubberlab.domain.errors import RubberlabError
from rubberlab.store import sqlite_store

ROOT = Path(__file__).resolve().parents[2]


class TestScienceRegistryAndMigration0006(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "science.db"
        sqlite_store.init_db(self.db)

    def test_migration_0006_applied_and_tables_exist(self):
        con = sqlite3.connect(str(self.db))
        try:
            migs = {r[0] for r in con.execute("SELECT filename FROM schema_migration").fetchall()}
            self.assertIn("0006_material_properties_and_science.sql", migs)
            tables = {
                r[0]
                for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            }
            for expected in (
                "chemical_reference",
                "literature_citation",
                "grade_chemical_link",
                "incoming_inspection",
                "compatibility_assessment",
            ):
                self.assertIn(expected, tables)
        finally:
            con.close()

    def test_seed_scientific_references_populates_16_cids_and_23_dois_idempotently(self):
        first = sqlite_store.seed_scientific_references(self.db)
        self.assertEqual(first["pubchem_count"], 16)
        self.assertEqual(first["openalex_count"], 23)

        # Idempotent second call
        second = sqlite_store.seed_scientific_references(self.db)
        self.assertEqual(second["pubchem_count"], 16)
        self.assertEqual(second["openalex_count"], 23)

        substances = sqlite_store.list_chemical_references(self.db)
        self.assertEqual(len(substances["substances"]), 16)
        cids = {s["pubchem_cid"] for s in substances["substances"]}
        self.assertEqual(len(cids), 16)
        self.assertIn(7570, cids)  # 4,4'-MDI
        self.assertIn(962, cids)   # Water
        self.assertIn(280, cids)   # CO2
        for s in substances["substances"]:
            self.assertEqual(s["epistemic_tag"], "CALCULATED")
            self.assertTrue(s["pubchem_url"].startswith("https://pubchem.ncbi.nlm.nih.gov/compound/"))

        citations = sqlite_store.list_literature_citations(self.db)
        self.assertEqual(len(citations["citations"]), 23)
        dois = {c["doi"] for c in citations["citations"]}
        self.assertEqual(len(dois), 23)
        for c in citations["citations"]:
            self.assertEqual(c["spec_tier"], 4)
            self.assertTrue(c["doi"].startswith("https://doi.org/"))

    def test_compatibility_rejects_tpu_on_reactive_pu_route(self):
        from rubberlab.science.compatibility import evaluate_compatibility

        with self.assertRaises(RubberlabError) as ctx:
            evaluate_compatibility(
                families=["EPDM", "TPU"],
                binder_system_type="PU_2K_NCO_OH",
                process_route="PU_REACTIVE",
            )
        self.assertEqual(ctx.exception.code, "WRONG_PROCESS_ROUTE")

        with self.assertRaises(RubberlabError) as ctx2:
            evaluate_compatibility(
                families=["EPDM", "TPU"],
                binder_system_type="TPU_THERMOPLASTIC",
                process_route="PU_REACTIVE",
            )
        self.assertEqual(ctx2.exception.code, "WRONG_PROCESS_ROUTE")

    def test_compatibility_blocks_catalyst_recommendation(self):
        from rubberlab.science.compatibility import evaluate_compatibility

        with self.assertRaises(RubberlabError) as ctx:
            evaluate_compatibility(
                families=["EPDM", "PU_BINDER"],
                binder_system_type="PU_2K_NCO_OH",
                recommend_catalyst=True,
            )
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CATALYST_RECOMMENDATION")

        with self.assertRaises(RubberlabError) as ctx2:
            evaluate_compatibility(
                families=["EPDM", "PU_BINDER"],
                binder_system_type="PU_1K_MOISTURE",
                optimize_catalyst=True,
            )
        self.assertEqual(ctx2.exception.code, "FORBIDDEN_CATALYST_RECOMMENDATION")

    def test_compatibility_flags_high_moisture_co2_blister_and_ghs_and_missing_sds(self):
        from rubberlab.science.compatibility import evaluate_compatibility

        res = evaluate_compatibility(
            families=["EPDM", "SBR", "PU_BINDER"],
            binder_system_type="PU_2K_NCO_OH",
            moisture_pct=Decimal("1.2"),
            has_sds=False,
        )
        self.assertEqual(res["verdict"], "HAZARD_BLOCKED")
        codes = {h["code"] for h in res["hazards"]}
        self.assertIn("CRITICAL_BLISTER_RISK", codes)
        self.assertIn("MISSING_SDS_WARNING", codes)
        self.assertIn("GHS_ISOCYANATE_SENSITIZER", codes)
        self.assertTrue(len(res["pubchem_references"]) >= 1)
        self.assertTrue(len(res["citation_references"]) >= 1)

    def test_measured_property_requires_valid_source_document(self):
        tds_file = self.dir / "tds.pdf"
        tds_file.write_bytes(b"tds content")
        sqlite_store.add_document(
            self.db, "DOC-TDS-1", "TDS", "SupplierA", "EPDM TDS", "1.0", tds_file
        )
        sqlite_store.add_grade(self.db, "G-EPDM-1", "EPDM", "SupplierA", "EP-100", "DOC-TDS-1")

        # Missing source_document_id must fail
        with self.assertRaises(RubberlabError) as ctx:
            sqlite_store.add_material_property(
                db_path=self.db,
                property_value_id="PROP-1",
                grade_id="G-EPDM-1",
                lot_id=None,
                property_name="true_density_kg_m3",
                value_text="1150",
                unit="kg/m3",
                source_type="MEASURED",
                source_document_id="",
            )
        self.assertIn(ctx.exception.code, ("INVALID_ARGUMENTS", "UNKNOWN_DOCUMENT", "MISSING_SOURCE_DOCUMENT"))

        # Unknown source_document_id must fail
        with self.assertRaises(RubberlabError) as ctx2:
            sqlite_store.add_material_property(
                db_path=self.db,
                property_value_id="PROP-2",
                grade_id="G-EPDM-1",
                lot_id=None,
                property_name="true_density_kg_m3",
                value_text="1150",
                unit="kg/m3",
                source_type="MEASURED",
                source_document_id="NONEXISTENT-DOC",
            )
        self.assertEqual(ctx2.exception.code, "UNKNOWN_DOCUMENT")

        # Valid source_document_id succeeds
        created = sqlite_store.add_material_property(
            db_path=self.db,
            property_value_id="PROP-3",
            grade_id="G-EPDM-1",
            lot_id=None,
            property_name="true_density_kg_m3",
            value_text="1150",
            unit="kg/m3",
            source_type="MEASURED",
            source_document_id="DOC-TDS-1",
            test_method="ISO 1183",
        )
        self.assertEqual(created["property_value_id"], "PROP-3")
        self.assertEqual(created["source_type"], "MEASURED")

    def test_incoming_inspection_insert_only_immutability(self):
        tds_file = self.dir / "tds2.pdf"
        tds_file.write_bytes(b"tds2")
        sqlite_store.add_document(self.db, "D-2", "TDS", "SupB", "SBR TDS", "A", tds_file)
        sqlite_store.add_grade(self.db, "G-2", "SBR", "SupB", "SBR-20", "D-2")
        sqlite_store.add_lot(self.db, "L-2", "G-2", "LOT-2026-01")

        insp = sqlite_store.add_incoming_inspection(
            db_path=self.db,
            inspection_id="INSP-1",
            lot_id="L-2",
            moisture_pct="0.35",
            bulk_density_kg_m3="480",
            true_density_kg_m3="1180",
            psd={"d10_mm": "1.0", "d50_mm": "2.2", "d90_mm": "3.8"},
            test_method="Karl Fischer / ISO 3310",
            inspector="Lab Tech",
            disposition="PASS",
        )
        self.assertEqual(insp["inspection_id"], "INSP-1")

        # DB triggers must forbid UPDATE and DELETE on incoming_inspection
        con = sqlite3.connect(str(self.db))
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("UPDATE incoming_inspection SET moisture_pct = '0.0' WHERE inspection_id = 'INSP-1'")
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM incoming_inspection WHERE inspection_id = 'INSP-1'")
        finally:
            con.close()

    def test_domain_and_store_have_zero_float_or_numpy_scipy_imports(self):
        forbidden_imports = {"numpy", "scipy", "pandas", "rubberlab.engines"}
        for subdir in ("rubberlab/domain", "rubberlab/store"):
            for py_file in (ROOT / subdir).glob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            self.assertNotIn(top, forbidden_imports, f"Forbidden import {alias.name} in {py_file}")
                            self.assertNotIn(alias.name, forbidden_imports, f"Forbidden import {alias.name} in {py_file}")
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        top = node.module.split(".")[0]
                        self.assertNotIn(top, forbidden_imports, f"Forbidden from-import {node.module} in {py_file}")
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotEqual(node.func.id, "float", f"float() call forbidden in {py_file}")


if __name__ == "__main__":
    unittest.main()
