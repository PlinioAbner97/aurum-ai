import unittest, os
from unittest.mock import patch
from memory import initial, advance
class Safety(unittest.TestCase):
 def test_default_pause(self):
  s=initial(); sup=dict(decision='BUY',reason='test',setup={'sl':3595},agents=[])
  with patch.dict(os.environ,{'PAPER_ENABLED':'true'}):
   advance(s,sup,3600,3600.2,1798540000,1,True,dict(blocked=False,calendar_status='Manually verified',fresh=True))
  self.assertIsNone(s['open'])
