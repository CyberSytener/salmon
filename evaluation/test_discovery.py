"""Independent acceptance gate and shadow checks."""
import unittest

import discovery
import layout_modules as lm


def sample(n,split="check",wrong=False,negative=False):
    value = f"123456{n}/2026"
    tokens = ["Case","Number:",value,"Employment","Tribunals","Claimant","Respondent","Judge",str(n)]
    if negative:
        tokens[1] = "Other"
    text = " ".join(tokens)
    spans = []
    start = 0
    for i,word in enumerate(tokens):
        spans.append((start,start+len(word),(i/10,0,(i+1)/10,.1)))
        start += len(word)+1
    return split,"" if negative else ("9999999/2026" if wrong else value),{0:(text,spans)}


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.rows = [sample(i,"train" if i<3 else "check",negative=i>=6) for i in range(8)]
        self.allowed = {"identifier"}

    def approved(self,rows):
        return discovery.discover(rows,self.allowed)["layouts"]

    def test_frozen(self):
        layouts = self.approved(self.rows)
        self.assertEqual(len(layouts),1)
        lines = self.rows[4][2]
        self.assertFalse(discovery.unfamiliar(lines,layouts))
        self.assertTrue(discovery.unfamiliar(lines,[]))
        hits,_,skip = lm.route(lines,layouts,self.allowed,0,{"identifier":"ID"})
        self.assertEqual(len(hits),1)
        self.assertFalse(skip)
        good = discovery.review(lines,[((.2,0,.3,.1),"identifier")],layouts)
        bad = discovery.review(lines,[((.1,0,.2,.1),"identifier")],layouts)
        self.assertEqual(list(good["checked"].values()),[True])
        self.assertEqual(list(bad["checked"].values()),[False])

    def test_plural_and_secondary_label(self):
        def two(split,ref,lines):
            text = lines[0][0].replace("Number:","Numbers:")+" 9876543/2025"
            text = text.replace(" Employment", " 9876543/2025 Employment")
            import re
            return split,ref+" 9876543/2025",{0:(text,[(m.start(),m.end(),(.1,0,.2,.1))
                        for m in re.finditer(r"\S+",text)])}
        row = two(*self.rows[4])
        rows = self.rows.copy()
        rows[4] = row
        self.assertEqual(len(self.approved(rows)),1)
        rows[4] = ("check",self.rows[4][1],row[2])
        self.assertFalse(self.approved(rows))

    def test_gate(self):
        self.assertFalse(self.approved(self.rows[:-1]))
        self.assertFalse(self.approved(self.rows[:5]+self.rows[6:]))
        self.assertFalse(self.approved(self.rows[:5]+[sample(5,wrong=True)]+self.rows[6:]))
        self.assertFalse(self.approved(self.rows+[("check","",sample(8)[2])]))
        with self.assertRaises(ValueError):
            self.approved(self.rows+[("check","",self.rows[0][2])])
        with self.assertRaises(ValueError):
            self.approved(self.rows+[("check",self.rows[0][1],sample(9)[2])])


if __name__=="__main__":
    unittest.main()
