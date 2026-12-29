import unittest
from adaptive_agents import review
class TestReview(unittest.TestCase):
 def test_empty(self): self.assertEqual(review({})['agents'],{})
 def test_collect(self): self.assertEqual(review({'trades':[dict(pnl=1,r=1,agents=['A'])]})['agents']['A']['action'],'COLLECT')
 def test_reduce(self):
  t=[dict(pnl=1,r=1,agents=['A'])]*50+[dict(pnl=-1,r=-1,agents=['A'])]*50
  self.assertEqual(review({'trades':t})['agents']['A']['action'],'REVIEW REDUCTION')
 def test_candidate(self):
  t=[dict(pnl=2,r=2,agents=['A']),dict(pnl=-1,r=-1,agents=['A'])]*50
  self.assertEqual(review({'trades':t})['agents']['A']['action'],'VALIDATE CANDIDATE')
if __name__=='__main__': unittest.main()
