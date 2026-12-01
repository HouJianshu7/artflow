import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from providers import CodexPlanner


class ProviderTests(unittest.TestCase):
    def response(self,args,**kw):
        self.assertIn('--ignore-user-config',args)
        self.assertIn('--ephemeral',args)
        self.assertEqual(args[args.index('--sandbox')+1],'read-only')
        self.assertIn('shell_tool',args)
        self.assertIn('plugins',args)
        self.assertNotIn('secret-input',str(args))
        self.assertIn('secret-input',kw['input'])
        self.assertNotIn('shell',kw)
        Path(args[args.index('--output-last-message')+1]).write_text('{"ok":true}',encoding='utf-8')
        return SimpleNamespace(returncode=0,stdout=json.dumps({'type':'turn.completed','usage':{'input_tokens':2,'output_tokens':3}}))

    @patch('providers.codex_binary',return_value='official-codex')
    def test_official_cli_structured_output(self,_):
        with patch('providers.subprocess.run',side_effect=self.response):
            result,usage=CodexPlanner().generate('parse','secret-input',{'type':'object'})
        self.assertEqual(result,{'ok':True})
        self.assertEqual(usage['output_tokens'],3)

    @patch('providers.codex_binary',return_value='official-codex')
    def test_failure_has_no_raw_provider_details(self,_):
        with patch('providers.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='secret')):
            with self.assertRaises(RuntimeError) as exc:
                CodexPlanner().generate('parse','text',{})
        self.assertNotIn('secret',str(exc.exception))

    @patch('providers.codex_binary',return_value='official-codex')
    def test_unexpected_tool_result_rejected(self,_):
        def response(args,**kw):
            r=self.response(args,**kw)
            r.stdout=json.dumps({'type':'item.completed','item':{'type':'command_execution'}})
            return r
        with patch('providers.subprocess.run',side_effect=response):
            with self.assertRaises(RuntimeError):
                CodexPlanner().generate('parse','secret-input',{})

    @patch('providers.codex_binary',return_value='official-codex')
    def test_account_search_requires_completed_search_event(self,_):
        with patch('providers.subprocess.run',side_effect=self.response):
            with self.assertRaisesRegex(RuntimeError,'No web search'):
                CodexPlanner().generate('search','secret-input',{},public_search=True)

    @patch('providers.codex_binary',return_value='official-codex')
    def test_only_search_mode_enables_runtime_and_retains_tool_restrictions(self,_):
        def response(args,**kw):
            for feature in ('shell_tool','unified_exec','apps','plugins','browser_use','computer_use','view_image'):
                self.assertEqual(args[args.index(feature)-1],'--disable')
            self.assertEqual(args[args.index('code_mode_host')-1],'--enable')
            self.assertIn('web_search="live"',args)
            r=self.response(args,**kw)
            r.stdout+='\n'+json.dumps({'type':'item.completed','item':{'type':'web_search','action':{'type':'search'}}})
            return r
        with patch('providers.subprocess.run',side_effect=response):
            _,usage=CodexPlanner().generate('search','secret-input',{},public_search=True)
        self.assertEqual(usage['web_search_events'],1)

    @patch('providers.codex_binary',return_value='official-codex')
    def test_account_search_still_rejects_command_execution(self,_):
        def response(args,**kw):
            r=self.response(args,**kw)
            r.stdout+='\n'+json.dumps({'type':'item.completed','item':{'type':'command_execution'}})
            return r
        with patch('providers.subprocess.run',side_effect=response):
            with self.assertRaisesRegex(RuntimeError,'Unexpected tool'):
                CodexPlanner().generate('search','secret-input',{},public_search=True)
