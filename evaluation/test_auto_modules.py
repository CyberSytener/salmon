"""Exercise learning boundaries and model fallback on a mixed document."""
import unittest
from unittest.mock import patch

from auto_module_bench import document_modules, server


def line(text):
    split = text.index(" ")
    return text, [(0,split,(0,0,.4,.2)),(split+1,len(text),(.5,0,1,.2))]


class LearnedFields(unittest.TestCase):
    def setUp(self):
        self.lines = {1:line("Sak: AA-101")}
        self.box = (.49,0,1,.22)
        self.kinds = server.TEXT_CATEGORIES
        self.field = document_modules.learn(self.lines,self.box,"identifier",self.kinds)["field"]
        self.modules = document_modules.compile_modules([self.field],self.kinds)

    def test_reject_misplaced_masks(self):
        for box in ((0,0,1,1),(0,.7,.2,.9),(0,0,.4,.2)):
            with self.assertRaises(ValueError):
                document_modules.learn(self.lines,box,"identifier",self.kinds)
        with self.assertRaises(ValueError):
            document_modules.learn({**self.lines,2:line("Key: 345")},self.box,"identifier",self.kinds)

    def test_full_coverage(self):
        with patch.object(server,"ask_model",return_value=[]) as model:
            found, status = server.scan_page(0,{1:line("Sak: BB-555")},True,modules=self.modules)
            self.assertEqual(status,"modules")
            self.assertEqual([r["text"] for r in found],["BB-555"])
            model.assert_not_called()
            server.scan_page(0,{**self.lines,2:line("Other: ABC")},True,modules=self.modules)
            model.assert_called_once_with({2:"Other: ABC"})

    def test_fallback(self):
        for sample in ("Sak: BB-55","Sak: BB-555 data","Sak2: BB-555","Sak: BB-5555"):
            with patch.object(server,"ask_model",return_value=[]) as model:
                server.scan_page(0,{1:line(sample)},True,modules=self.modules)
                model.assert_called_once()
        with patch.object(server,"ask_model",return_value=[]) as model:
            server.scan_page(0,self.lines,True,{"name"},modules=self.modules)
            model.assert_called_once()

    def test_legacy(self):
        fields = [dict(self.field,mode="code")]
        modules = document_modules.compile_modules(fields,self.kinds)
        with patch.object(server,"ask_model",return_value=[]) as model:
            found,_ = server.scan_page(0,self.lines,True,modules=modules)
            model.assert_called_once()
            self.assertEqual(found[0]["text"],"AA-101")


if __name__=="__main__":
    unittest.main()
