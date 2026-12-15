import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "site/admin/index.html").read_text(encoding="utf-8")
JS = (ROOT / "site/admin/assets/admin.js").read_text(encoding="utf-8")
CSS = (ROOT / "site/admin/assets/admin.css").read_text(encoding="utf-8")

class AdminMonitorTests(unittest.TestCase):
    def test_both_workflow_panels_exist(self):
        self.assertIn('id="pipeline-runs"', HTML)
        self.assertIn('id="runs"', HTML)

    def test_pipeline_and_admin_runs_are_both_loaded(self):
        self.assertIn("loadWorkflowRuns(pipelineWorkflow, 'pipeline-runs'", JS)
        self.assertIn("loadWorkflowRuns(workflow, 'runs'", JS)

    def test_run_links_open_safely(self):
        self.assertIn("link.href = run.html_url", JS)
        self.assertIn("link.rel = 'noopener noreferrer'", JS)
        self.assertIn("link.target = '_blank'", JS)

    def test_statuses_are_human_readable(self):
        for label in ('排隊中', '執行中', '成功', '失敗', '已取消'):
            self.assertIn(label, JS)

    def test_no_html_injection_for_run_titles(self):
        self.assertIn("title.textContent = run.display_title || run.name", JS)
        self.assertNotIn('innerHTML = run.', JS)

    def test_refresh_updates_both_panels(self):
        self.assertIn("await loadRuns()", JS)
        self.assertIn("Promise.all([", JS)

    def test_status_styles_exist(self):
        for cls in ('.pill.running', '.pill.failed', '.pill.succeeded'):
            self.assertIn(cls, CSS)

if __name__ == '__main__':
    unittest.main()
