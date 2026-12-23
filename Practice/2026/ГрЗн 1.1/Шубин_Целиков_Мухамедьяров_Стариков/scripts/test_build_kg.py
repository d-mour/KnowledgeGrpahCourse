"""Интеграционная проверка сборки на копии игровых таблиц.

Запуск: python -X utf8 scripts/test_build_kg.py
Исходные данные и итоговые файлы проекта не перезаписываются.
"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rdflib import Graph
from rdflib.compare import isomorphic

ROOT = Path(__file__).resolve().parent.parent


class BuildKgTest(unittest.TestCase):
    def test_boolean_case_preserves_graph(self):
        """Регистр флагов не меняет отбор служебных объектов, чудес, проектов и слотов."""
        cache = (ROOT / ".cache").resolve()
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="build-kg-test-", dir=cache) as directory:
            work = Path(directory).resolve()
            self.assertTrue(work.is_relative_to(cache))
            (work / "scripts").mkdir()
            (work / "ontology").mkdir()
            shutil.copy2(ROOT / "scripts/build_kg.py", work / "scripts/build_kg.py")
            shutil.copy2(ROOT / "ontology/civ6-schema.ttl", work / "ontology/civ6-schema.ttl")
            shutil.copytree(ROOT / "data/civ6-base", work / "data/civ6-base")
            pattern = re.compile(r'(\b(?:InternalOnly|IsWonder|SpaceRace|AllowsAnyPolicy)\s*=\s*")true(")')
            changed = 0
            for name in ("Districts.xml", "Buildings.xml", "Projects.xml", "Policies.xml"):
                path = work / "data/civ6-base" / name
                text, count = pattern.subn(r'\1True\2', path.read_text(encoding="utf-8"))
                changed += count
                path.write_text(text, encoding="utf-8")
            self.assertGreater(changed, 0)
            subprocess.run([sys.executable, "-X", "utf8", str(work / "scripts/build_kg.py")],
                           check=True, capture_output=True, text=True, encoding="utf-8")
            for name, syntax in (("civ6-data.ttl", "turtle"), ("civ6.owl", "xml")):
                with self.subTest(file=name):
                    expected = Graph().parse(ROOT / "ontology" / name, format=syntax)
                    actual = Graph().parse(work / "ontology" / name, format=syntax)
                    self.assertTrue(isomorphic(expected, actual),
                                    f"Регистр XML-флагов изменил граф {name}")


if __name__ == "__main__":
    unittest.main()
