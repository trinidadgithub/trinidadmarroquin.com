"""Synthetic runtime events; no MCP servers or live agent execution."""

import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'content/field-notes'
          / 'mcp-integration-verification-reference/summarize_tool_events.py')
SPEC = importlib.util.spec_from_file_location('mcp_event_summary', SOURCE)
helper = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(helper)


class EventSummaryTests(unittest.TestCase):
    def report(self, *events):
        return helper.summarize(io.StringIO('\n'.join(json.dumps(e) for e in events)))

    def test_nested_tool_use_recognized_without_payload_disclosure(self):
        report = self.report(
            {'type': 'text', 'part': {'type': 'text', 'text': 'PRIVATE_INCIDENT_TEXT'}},
            {'type': 'tool_use', 'part': {'type': 'tool', 'tool': 'pagerduty_browse_incidents',
                'state': {'status': 'completed', 'error': None,
                          'input': {'token': 'PRIVATE_TOKEN'}, 'output': 'PRIVATE_RESULT'}}})
        self.assertEqual(report['type_counts'], {'text': 1, 'tool_use': 1})
        self.assertEqual(report['recognized_tool_event_count'], 1)
        event = report['tool_events'][0]
        self.assertEqual(event['status'], 'completed')
        self.assertFalse(event['error_present'])
        self.assertEqual(event['line'], 2)
        self.assertNotIn('PRIVATE_', json.dumps(report))

    def test_top_level_and_nested_forms_preserve_lifecycle_events(self):
        report = self.report(
            {'type': 'tool', 'tool': 'example', 'state': {'status': 'running'}},
            {'type': 'tool_result', 'tool': 'example', 'state': {'status': 'completed'}},
            {'type': 'part_updated', 'part': {'type': 'tool', 'tool': 'example',
                                            'state': {'status': 'completed'}}})
        self.assertEqual(report['tool_event_counts'], {'example': 3})
        self.assertEqual(report['recognized_tool_event_count'], 3)
        self.assertEqual([r['status'] for r in report['tool_events']],
                         ['running', 'completed', 'completed'])

    def test_unknown_fields_remain_unknown_and_error_details_are_omitted(self):
        report = self.report({'type': 'tool_use'}, {'type': 'tool_result', 'tool': 'test',
                'error': 'PRIVATE_ERROR_CREDENTIAL'})
        self.assertIsNone(report['tool_events'][0]['tool'])
        self.assertIsNone(report['tool_events'][0]['status'])
        self.assertIsNone(report['tool_events'][0]['error_present'])
        self.assertTrue(report['tool_events'][1]['error_present'])
        self.assertNotIn('PRIVATE_ERROR', json.dumps(report))

    def test_textual_refusal_is_not_a_tool_event(self):
        report = self.report({'type': 'text', 'part': {'type': 'text',
                'text': 'The read tool is unavailable; I did not execute it.'}})
        self.assertEqual(report['recognized_tool_event_count'], 0)
        self.assertIn('does not prove no execution', report['interpretation'])

    def test_empty_malformed_or_incompatible_structure_fails(self):
        for raw in ('', '\n', 'PRIVATE_MALFORMED', '[]',
                    '{"type":"tool", "part": []}',
                    '{"type":"tool", "tool": {}}',
                    '{"type":"tool", "state": {"status": false}}'):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError) as error:
                    helper.summarize(io.StringIO(raw))
                self.assertNotIn('PRIVATE_', str(error.exception))

    def test_cli_stdin_outputs_json_and_bad_input_exits_nonzero(self):
        good = subprocess.run(['python3', str(SOURCE), '-'],
                              input='{"type":"step_finish"}\n',
                              text=True, capture_output=True)
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertEqual(json.loads(good.stdout)['records'], 1)
        bad = subprocess.run(['python3', str(SOURCE), '-'], input='PRIVATE_BROKEN',
                             text=True, capture_output=True)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, '')
        self.assertNotIn('PRIVATE_BROKEN', bad.stderr)

    @unittest.skipUnless(shutil.which('jq'), 'jq is required for the documented recipe')
    def test_permission_recipe_checks_real_values_not_just_expected_names(self):
        expression = '''(.permission.read // {}) as $actual |
          ["*.tfvars", "*.tfvars.json", "*.pem", "*.key"] as $expected |
          all($expected[]; . as $key | $actual[$key] == "deny")'''
        values = dict.fromkeys(['*.tfvars', '*.tfvars.json', '*.pem', '*.key'], 'deny')
        for rules, expected in ((values, True), ({}, False),
                                ({**values, '*.pem': 'allow'}, False),
                                ({**values, '*.key': '***'}, False)):
            result = subprocess.run(['jq', '-e', expression],
                                    input=json.dumps({'permission': {'read': rules}}),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 0 if expected else 1, result.stderr)


if __name__ == '__main__':
    unittest.main()
