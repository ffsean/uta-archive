import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / 'site/admin/index.html').read_text(encoding='utf-8')
JS = (ROOT / 'site/admin/assets/admin.js').read_text(encoding='utf-8')
CSS = (ROOT / 'site/admin/assets/admin.css').read_text(encoding='utf-8')
WORKFLOW = (ROOT / '.github/workflows/review-pending.yml').read_text(encoding='utf-8')


class AdminReviewUITests(unittest.TestCase):
    def test_pending_review_panel_exists(self):
        self.assertIn('id="pending-list"', HTML)
        self.assertIn('id="pending-count"', HTML)
        self.assertIn('id="refresh-pending"', HTML)

    def test_review_workflow_dispatched(self):
        self.assertIn("const reviewWorkflow = 'review-pending.yml'", JS)
        self.assertIn("await dispatch(reviewWorkflow", JS)

    def test_pending_data_is_read_from_public_jsonl(self):
        self.assertIn('data/pending/publish-pending.jsonl', JS)
        self.assertIn("cache: 'no-store'", JS)

    def test_rendering_uses_text_content(self):
        self.assertIn('raw.textContent =', JS)
        self.assertIn('heading.textContent =', JS)
        self.assertNotIn('innerHTML =', JS)

    def test_approve_and_reject_controls_exist(self):
        self.assertIn('確認並加入歌曲庫', JS)
        self.assertIn('駁回', JS)
        self.assertIn('review_id: id, decision', JS)

    def test_review_workflow_uses_actor_allowlist_and_shared_lock(self):
        self.assertIn('UTA_ALLOWED_ACTORS', WORKFLOW)
        self.assertIn('GITHUB_ACTOR', WORKFLOW)
        self.assertIn('group: uta-archive-data-writer', WORKFLOW)
        self.assertIn('contents: write', WORKFLOW)

    def test_review_workflow_has_dispatch_fields(self):
        for field in ('review_id:', 'decision:', 'title:', 'artist:'):
            self.assertIn(field, WORKFLOW)

    def test_mobile_review_layout(self):
        self.assertIn('.pending-fields{grid-template-columns:1fr}', CSS)

    def test_review_runs_are_monitored(self):
        self.assertIn('id="review-runs"', HTML)
        self.assertIn("loadWorkflowRuns(reviewWorkflow, 'review-runs'", JS)


    def test_alias_checkbox_is_offered_for_approval(self):
        js = (Path(__file__).parents[1] / 'site/admin/assets/admin.js').read_text(encoding='utf-8')
        self.assertIn('將原始辨識歌名加入 Alias', js)
        self.assertIn('add_to_alias', js)

if __name__ == '__main__':
    unittest.main()
