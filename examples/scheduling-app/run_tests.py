"""Run the tests and write JUnit XML that records the commit it ran on. Standard library only."""
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True


class Recorder(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rows = []

    def stopTest(self, test):
        kind = "failure" if any(t is test for t, _ in self.failures) else \
            "error" if any(t is test for t, _ in self.errors) else \
            "skipped" if any(t is test for t, _ in self.skipped) else None
        self.rows.append((test.id(), kind))
        super().stopTest(test)


def main(out):
    root = Path(__file__).resolve().parent
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True).stdout.strip()
    # A modified tree is not the commit, so its results must not claim to be.
    dirty = [line for line in git("status", "--porcelain").splitlines() if line.split()[-1].split("/")[0] != "reports"]
    commit = git("rev-parse", "HEAD") if not dirty else ""
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
    result = unittest.TextTestRunner(resultclass=Recorder, stream=sys.stderr).run(suite)
    top = ET.Element("testsuite", name="scheduling", tests=str(result.testsRun),
                     failures=str(len(result.failures)), errors=str(len(result.errors)))
    props = ET.SubElement(top, "properties")
    if commit:
        ET.SubElement(props, "property", name="commit", value=commit)
    for test_id, kind in result.rows:
        cls, _, name = test_id.rpartition(".")
        case = ET.SubElement(top, "testcase", classname=cls, name=name)
        if kind:
            ET.SubElement(case, kind)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(top).write(out, encoding="utf-8", xml_declaration=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "reports/unit.xml"))
