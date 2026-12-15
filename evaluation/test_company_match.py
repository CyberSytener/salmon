import unittest
from registry_match import score
from lookup_history import lookup
from company_match import Index, features, hybrid, rules, needs_model


class Matching(unittest.TestCase):
    def setUp(self):
        self.db = {str(i):dict(name=n,form="AS",city="Oslo",zip="0123",street="Gate 5")
                   for i,n in enumerate(("Nord AS","Nord Holding AS","Nordic AS","Sør AS","East AS","West AS"))}

    def test_missing(self):
        self.assertEqual(features({"name":"Nord"},{}), "-")
        self.assertEqual(features({"name":"Nord ASA"},self.db["0"]), "X")
        self.assertEqual(features(self.db["0"],self.db["1"]), "SZCF")

    def test_shared_office(self):
        opts,_ = Index(self.db).search(dict(self.db["0"],name="Zzzzzzzzz AS"))
        self.assertFalse(rules(opts)[1])
        self.assertFalse(hybrid(opts,1))

    def test_exclusion(self):
        opts,top = Index(self.db).search(self.db["0"],"0")
        self.assertNotIn("0",[c[2] for c in opts+top])

    def test_exact(self):
        opts,_ = Index(self.db).search(self.db["0"])
        self.assertEqual(rules(opts),(1,True))
        self.assertEqual(hybrid(opts,4),1)

    def test_conflict(self):
        opts,_ = Index(self.db).search(dict(self.db["0"],name="Nord ASA"))
        self.assertEqual(hybrid(opts,1),0)

    def test_skip_is_equivalent_for_every_model_answer(self):
        for name in ("Nord AS","Zzzzzzzzz AS","Nord Hld AS","Nordik AS"):
            opts,_ = Index(self.db).search(dict(self.db["0"],name=name))
            predictions = {hybrid(opts,i) for i in range(6)}
            self.assertEqual(needs_model(opts), len(predictions)>1)

    def test_historical_lookup_date_and_ambiguity(self):
        records = {"nord as":[dict(key="one",start="2002-01-01",end="2008-01-01"),
                              dict(key="two",start="2012-01-01",end=None)]}
        self.assertEqual(lookup(records,"Nord AS"),["one","two"])
        self.assertEqual(lookup(records,"Nord AS","2007-01-01"),["one"])
        self.assertEqual(lookup(records,"Nord AS","2008-01-01"),[])

    def test_scoring(self):
        a = dict(gold=0,group="variant",llm=1)
        b = dict(gold=0,group="absent",llm=0)
        stats = score([a,b],"llm")
        self.assertEqual((stats["fp"],stats["fn"],stats["tn"]),(1,1,1))


if __name__=="__main__":
    unittest.main()
