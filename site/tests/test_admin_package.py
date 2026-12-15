import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / 'site/admin/index.html').read_text(encoding='utf-8')
JS = (ROOT / 'site/admin/assets/admin.js').read_text(encoding='utf-8')
CSS = (ROOT / 'site/admin/assets/admin.css').read_text(encoding='utf-8')
WORKFLOW = (ROOT / '.github/workflows/admin-config.yml').read_text(encoding='utf-8')
PIPELINE = (ROOT / '.github/workflows/uta-archive-pipeline.yml').read_text(encoding='utf-8')


class AdminPageTests(unittest.TestCase):
    def test_admin_page_exists_and_loads_assets(self):
        self.assertIn('assets/admin.css', HTML)
        self.assertIn('assets/admin.js', HTML)
        self.assertIn('掃描來源管理', HTML)

    def test_connection_fields_present(self):
        for field in ('owner', 'repo', 'branch', 'pat'):
            self.assertIn(f'id="{field}"', HTML)

    def test_channel_editor_controls_present(self):
        for field in ('channel-rows', 'add-channel', 'save-channels', 'run-pipeline', 'runs'):
            self.assertIn(f'id="{field}"', HTML)

    def test_token_is_not_persisted(self):
        self.assertNotIn('localStorage', JS)
        self.assertNotIn('sessionStorage', JS)
        self.assertNotIn('document.cookie', JS)
        self.assertIn("let token = ''", JS)
        self.assertIn("token = ''", JS)

    def test_channel_and_playlist_url_parsing(self):
        self.assertIn("url.pathname.split('/')", JS)
        self.assertIn("url.searchParams.get('list')", JS)
        self.assertIn("/^UC[A-Za-z0-9_-]{20,}$/", JS)
        self.assertIn("/^PL[A-Za-z0-9_-]{20,}$/", JS)

    def test_dispatch_uses_workflow_dispatch_api(self):
        self.assertIn('/actions/workflows/${file}/dispatches', JS)
        self.assertIn('channels_json', JS)

    def test_status_reads_recent_runs(self):
        self.assertIn('/actions/workflows/${file}/runs?per_page=6', JS)

    def test_user_confirmation_before_saving_and_running(self):
        self.assertGreaterEqual(JS.count('confirm('), 2)

    def test_no_token_in_html_or_example_config(self):
        self.assertNotRegex(HTML, re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}'))

    def test_css_mobile_layout(self):
        self.assertIn('@media(max-width:650px)', CSS)


class WorkflowTests(unittest.TestCase):
    def test_admin_workflow_has_dispatch_inputs(self):
        self.assertIn('workflow_dispatch:', WORKFLOW)
        self.assertIn('admin_action:', WORKFLOW)
        self.assertIn('channels_json:', WORKFLOW)

    def test_admin_workflow_checks_actor_allowlist(self):
        self.assertIn('UTA_ALLOWED_ACTORS', WORKFLOW)
        self.assertIn('GITHUB_ACTOR', WORKFLOW)

    def test_admin_workflow_uses_contents_write(self):
        self.assertRegex(WORKFLOW, r'permissions:\s+contents:\s+write')

    def test_shared_writer_concurrency(self):
        self.assertIn('group: uta-archive-data-writer', WORKFLOW)
        self.assertIn('group: uta-archive-data-writer', PIPELINE)
        self.assertIn('cancel-in-progress: false', WORKFLOW)

    def test_workflow_validates_and_commits_only_channels_config(self):
        self.assertIn('json.loads(raw)', WORKFLOW)
        self.assertIn('data/config/channels.json', WORKFLOW)
        self.assertIn('git add data/config/channels.json', WORKFLOW)
        self.assertIn('git push origin HEAD:', WORKFLOW)

    def test_example_channels_schema(self):
        sample = json.loads((ROOT / 'data/config/channels.example.json').read_text(encoding='utf-8'))
        self.assertIsInstance(sample['channels'], list)
        for row in sample['channels']:
            self.assertEqual(sum(k in row for k in ('channel_id', 'playlist_id')), 1)


if __name__ == '__main__':
    unittest.main()
