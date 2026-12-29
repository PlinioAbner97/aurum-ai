import unittest
from adaptive_risk import proposal,validate
class Test(unittest.TestCase):
 def test_policy(self):
  with self.assertRaises(ValueError): validate(dict(mode='autonomous',min_risk=1,max_risk=5),5,10)
  with self.assertRaises(ValueError): validate(dict(mode='adaptive',min_risk=1,max_risk=11),5,10)
 def test_proposal(self):
  p=dict(mode='adaptive',min_risk=1,max_risk=6); s=dict(initial_balance=500,trades=[])
  self.assertEqual(proposal(s,5,p)['proposed_risk'],5)
  s['trades']=[dict(pnl=-30,r=-1)]
  self.assertEqual(proposal(s,5,p)['proposed_risk'],2.5)
  self.assertFalse(proposal(s,5,p)['automatic'])
if __name__=='__main__': unittest.main()
