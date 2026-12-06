"""Preserve traceability identifiers and relative anchors; not feature acceptance."""
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parents[1]
WORK={f"W{i:03d}" for i in range(1,56)}
FOLLOW={f"F{i:03d}" for i in range(1,16)}
GATES={f"G{i:02d}" for i in range(1,15)}


def read(name):
    return (ROOT/name).read_text(encoding="utf-8")


class EvidenceInventoryTests(unittest.TestCase):
    def test_original_checklist_ids_preserved(self):
        items=re.findall(r"^- \[[ x]\] (W\d{3}\.\d)\b",read("INDEPENDENT_BACKLOG.md"),re.M)
        expected={f"{w}.{i}" for w in WORK for i in range(1,5)}
        self.assertEqual(Counter(items),Counter(expected))

    def test_traceability_and_evidence_rows_unique(self):
        for name,ids in (("FEATURE_TRACEABILITY.md",WORK),("WORK_PACKAGE_EVIDENCE.md",WORK),
                         ("FOLLOW_UP_BACKLOG.md",FOLLOW),("FOLLOW_UP_EVIDENCE.md",FOLLOW)):
            with self.subTest(document=name):
                rows=re.findall(r"^\| ([WF]\d{3}) \|",read(name),re.M)
                self.assertEqual(Counter(rows),Counter(ids))

    def test_primary_acceptance_groups_cover_original_ids_once(self):
        groups=re.findall(r"^\| (A\d{2}) \| [^|]+ \| ([^|]+) \| (\d+) \|",read("ACCEPTANCE_GROUPS.md"),re.M)
        self.assertEqual(Counter(g[0] for g in groups),Counter(f"A{i:02d}" for i in range(1,12)))
        ids=[]
        for group,packages,total in groups:
            members=re.findall(r"W\d{3}",packages)
            self.assertEqual(int(total),4*len(members),group)
            ids.extend(members)
        self.assertEqual(Counter(ids),Counter(WORK))

    def test_relative_evidence_links_exist(self):
        for name in ("FEATURE_TRACEABILITY.md","WORK_PACKAGE_EVIDENCE.md","FOLLOW_UP_EVIDENCE.md"):
            for link in re.findall(r"\]\(([^)]+)\)",read(name)):
                if link.startswith("https://"):
                    continue
                with self.subTest(document=name,link=link):
                    path=(ROOT/link).resolve()
                    self.assertTrue(path.is_relative_to(ROOT))
                    self.assertTrue(path.is_file())

    def test_current_offline_workflow_queue_preserved(self):
        queue=read("NEXT_ENGINEERING_QUEUE.md")
        rows=re.findall(r"^\| (R\d{3}) \| P[012] \| ([^|]+) \|",queue,re.M)
        self.assertEqual(Counter(identifier for identifier,_ in rows),
                         Counter(f"R{i:03d}" for i in range(1,14)))
        for identifier,scope in rows:
            linked=re.findall(r"W\d{3}",scope)
            self.assertTrue(linked,identifier)
            self.assertTrue(set(linked)<=WORK,identifier)
        self.assertIn("D006 remains open",read("FEATURE_TRACEABILITY.md"))
        self.assertIn("does not authorize local machine access or live operations",queue)

    def test_release_boundaries_preserved(self):
        release=read("RELEASE_ACCEPTANCE.md")
        self.assertEqual(Counter(re.findall(r"^\| (G\d{2}) [^|\n]+ \|",release,re.M)),Counter(GATES))
        # Guard the explicit development-only decision, not future eligibility.
        self.assertIn("**Decision: NOT RELEASE READY.**",release)
        self.assertIn("original 379-entry",release)
        deferred=read("DEFERRED.md")
        for i in range(1,33):
            self.assertRegex(deferred,rf"\bD{i:03d}\b")
        self.assertIn("D006",read("FEATURE_TRACEABILITY.md"))
