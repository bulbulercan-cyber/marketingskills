import unittest
from unittest.mock import patch
from model_review import review,check

class ModelReview(unittest.TestCase):
    def setUp(self):
        self.task={"id":"a"*64,"kind":"seo","target":"example.com","action":"inspect","evidence":[{"observed":"empty title"}],"write_authorized":False}
    def test_no_implicit_external_transfer(self):
        with self.assertRaisesRegex(ValueError,"Explicit permission"):review(self.task,"test")
    def test_missing_credential(self):
        with patch.dict("os.environ",{},clear=True):
            with self.assertRaisesRegex(ValueError,"OPENAI_API_KEY"):review(self.task,"test",True)
    def test_invalid_evidence_ref(self):
        answer={"task_id":self.task["id"],"decision":"inspect","reason":"review","evidence_indices":[1],"missing_information":[],"next_step":"check"}
        with self.assertRaises(ValueError):check(self.task,answer)
        answer["evidence_indices"]=[0]
        self.assertEqual(check(self.task,answer),answer)
        answer["write_authorized"]=True
        with self.assertRaises(ValueError):check(self.task,answer)
