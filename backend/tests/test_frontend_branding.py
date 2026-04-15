from pathlib import Path
import unittest


ROOT_DIR = Path(__file__).resolve().parents[2]


class FrontendBrandingTestCase(unittest.TestCase):
    def read_file(self, relative_path: str) -> str:
        return (ROOT_DIR / relative_path).read_text(encoding="utf-8")

    def test_templates_use_companionai_branding(self):
        template_paths = [
            "frontend/templates/index.html",
            "frontend/templates/login.html",
            "frontend/templates/register.html",
            "frontend/templates/chat.html",
        ]

        for template_path in template_paths:
            with self.subTest(template=template_path):
                content = self.read_file(template_path)
                self.assertIn("CompanionAI", content)
                self.assertNotIn("Realtime Avatar Knowledge Assistant", content)

    def test_chat_empty_state_uses_companionai(self):
        app_js = self.read_file("frontend/static/js/app.js")
        self.assertIn("CompanionAI", app_js)
        self.assertNotIn("Realtime Avatar Knowledge Assistant", app_js)

    def test_avatar_drawer_uses_companionai_live2d_and_hides_model_wording(self):
        avatar_widget = self.read_file("frontend/live2d-widget/src/AvatarWidget.tsx")
        self.assertIn("CompanionAI Live2D", avatar_widget)
        self.assertNotIn("Live2D Realtime Avatar", avatar_widget)
        self.assertNotIn("Avatar model", avatar_widget)

    def test_frontend_does_not_surface_current_model_label(self):
        app_js = self.read_file("frontend/static/js/app.js")
        self.assertIn(
            "CompanionAI Live2D is ready for realtime voice and text responses.",
            app_js,
        )

    def test_conversation_sidebar_preview_does_not_show_datetime(self):
        app_js = self.read_file("frontend/static/js/app.js")
        self.assertIn(
            '<div class="conversation-preview">${conversation.message_count} messages</div>',
            app_js,
        )
        self.assertNotIn(
            "new Date(conversation.updated_at).toLocaleString('en-US')",
            app_js,
        )


if __name__ == "__main__":
    unittest.main()
