import os, unittest
from memory import initial, advance
class Paper(unittest.TestCase):
 def test_cycle(self):
  os.environ['PAPER_ENABLED']='true'
  s=initial(); s['safety_paused']=False; sup=dict(decision='BUY',reason='test',setup={'sl':3595},agents=[])
  m=dict(blocked=False,calendar_status='Manually verified',fresh=True)
  advance(s,sup,3600,3600.2,1798540000,1,True,m)
  self.assertIsNotNone(s['open']); self.assertLessEqual(s['open']['risk'],25)
  tp=s['open']['tp']; advance(s,sup,tp,tp+.2,1798540015,1,True,m)
  self.assertEqual(len(s['trades']),1); self.assertGreater(s['balance'],500); self.assertIsNone(s['open'])
 def test_published_schedule(self):
  os.environ['PAPER_ENABLED']='true'; s=initial(); s['safety_paused']=False; sup=dict(decision='BUY',reason='test',setup={'sl':3595},agents=[])
  advance(s,sup,3600,3600.2,1798540000,1,True,dict(blocked=False,calendar_status='Published schedule',fresh=True))
  self.assertEqual(s['open']['calendar'],'Published schedule')
 def test_guards(self):
  os.environ['PAPER_ENABLED']='true'; sup=dict(decision='BUY',reason='test',setup={'sl':3595},agents=[])
  for fresh,m in [(False,dict(blocked=False,calendar_status='Manually verified',fresh=True)),(True,dict(blocked=False,calendar_status='Unverified',fresh=True)),(True,dict(blocked=True,calendar_status='Manually verified',fresh=True))]:
   s=initial(); s['safety_paused']=False; advance(s,sup,3600,3600.2,1798540000,1,fresh,m); self.assertIsNone(s['open'])
if __name__=='__main__': unittest.main()
