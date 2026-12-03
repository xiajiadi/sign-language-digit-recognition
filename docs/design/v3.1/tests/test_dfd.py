from pathlib import Path
from collections import Counter
import json
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DFD = json.loads((ROOT/"schemas"/"dfd.json").read_text())


class DfdTests(unittest.TestCase):
    def test_context_to_level0_boundary_balanced(self):
        entities = set(DFD["entities"])
        boundary = Counter((a if a in entities else "0", b if b in entities else "0", label)
                           for a,b,label in DFD["level0"] if a in entities or b in entities)
        expected = Counter((a,b,x) for a,b,label in DFD["context"]
                           for x in DFD["bundles"].get(label,[label]))
        self.assertEqual(boundary, expected)

    def test_process3_edge_balance(self):
        parent = Counter((a,b,c) for a,b,c in DFD["level0"] if "3" in (a,b))
        subs = {"3.1","3.2","3.3"}
        children = Counter(("3" if a in subs else a, "3" if b in subs else b, c)
                           for a,b,c in DFD["process3"] if (a in subs) != (b in subs))
        self.assertEqual(parent, children)

    def test_no_direct_external_store_or_blackhole(self):
        non_process = set(DFD["entities"]) | set(DFD["stores"])
        edges = DFD["level0"]
        self.assertTrue(all(a not in non_process or b not in non_process for a,b,_ in edges))
        for process in {"1","2","3","4"}:
            self.assertTrue(any(b==process for _,b,_ in edges))
            self.assertTrue(any(a==process for a,_,_ in edges))

    def test_printable_figures_agree_on_boundary_labels(self):
        for name, key in (("2-2","context"), ("2-3","level0"), ("2-4","process3")):
            rendered_text = " ".join(e.text or "" for e in ET.parse(ROOT/"figures"/f"{name}.svg").iter()
                                     if e.tag.endswith("}text"))
            for _,_,label in DFD[key]:
                if name!="2-4" or "帧上下文" not in label or label=="帧上下文及预处理异常":
                    self.assertIn(label, rendered_text)
