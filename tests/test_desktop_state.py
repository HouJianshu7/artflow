import json
import tempfile
import unittest
from pathlib import Path
from desktop_state import DesktopState,visible_geometry

class DesktopStateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'layout.json';self.state=DesktopState(self.path)
    def test_defaults_and_exclusive_operation(self):
        self.assertEqual(self.state.language,'en');self.assertTrue(self.state.acquire('chat'));self.assertFalse(self.state.acquire('notes'));self.assertFalse(self.state.acquire('invalid'))
        self.assertFalse(self.state.release('notes'));self.assertTrue(self.state.release('chat'));self.assertTrue(self.state.acquire('notes'))
    def test_project_switch_blocked_during_other_window_operation(self):
        self.state.acquire('chat');self.assertFalse(self.state.select('notes','other'));self.assertTrue(self.state.select('chat','created-project'));self.assertEqual(self.state.project,'created-project')
    def test_restart_restores_preferences_but_never_operation_lease(self):
        self.state.select('chat','project');self.state.language='zh';self.state.windows['notes']={'geometry':[20,30,320,400],'pinned':True,'folded':True,'hidden':True,'user_hidden':True};self.state.acquire('chat');self.state.save()
        restored=DesktopState(self.path);self.assertEqual(restored.owner,'');self.assertEqual(restored.language,'zh');self.assertEqual(restored.project,'project');self.assertTrue(restored.windows['notes']['user_hidden'])
    def test_corrupt_preferences_recover(self):
        self.path.write_text('{broken');self.assertEqual(DesktopState(self.path).windows,{})
        self.path.write_text(json.dumps({'windows':{'chat':{'geometry':['x',2,3,4]},'unknown':{'geometry':[1,2,3,4]}}}));self.assertEqual(DesktopState(self.path).windows,{})
    def test_removed_monitor_moves_window_into_available_screen(self):
        self.assertEqual(visible_geometry([2500,900,400,600],[(0,0,1920,1040)]),[1520,440,400,600])
    def test_negative_monitor_and_oversized_window(self):
        self.assertEqual(visible_geometry([-1500,40,400,300],[(-1920,0,1920,1080),(0,0,1920,1080)]),[-1500,40,400,300])
        self.assertEqual(visible_geometry([0,0,4000,3000],[(0,0,800,600)]),[0,0,800,600])
    def test_state_snapshot_has_no_business_mutation_permissions(self):
        self.assertEqual(set(self.state.snapshot()),{'project','language','owner','revision'})

    def test_reference_window_lease_and_preferences(self):
        self.assertTrue(self.state.acquire('references'));self.assertFalse(self.state.acquire('chat'))
        self.state.windows['references']={'geometry':[30,40,460,600],'pinned':True,'folded':False,'hidden':True,'user_hidden':True};self.state.save()
        restored=DesktopState(self.path);self.assertEqual(restored.owner,'');self.assertEqual(restored.windows['references'],self.state.windows['references'])

if __name__=='__main__':unittest.main()
