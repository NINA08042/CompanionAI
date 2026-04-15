import os
import re
import unittest
from unittest.mock import patch

from app.routes.chat_routes import SimpleResponseGenerator
from app.services.avatar_profiles import get_avatar_profile
from app.services.llm_service import LLMService
from app.services.volc_rtc import _get_settings, _parse_system_messages


CJK_RE = re.compile(r'[\u4e00-\u9fff]')


class PromptLanguageTestCase(unittest.TestCase):
    def test_llm_service_uses_english_prompt_with_language_policy(self):
        service = LLMService()
        captured = {}

        def fake_call(messages, **kwargs):
            captured["messages"] = messages
            return {"choices": [{"message": {"content": "Hello"}}]}

        with patch.object(service, "_call_llm_api", side_effect=fake_call):
            response = service.generate_response("Hello there", use_rag=False)

        self.assertEqual(response, "Hello")
        system_prompt = captured["messages"][0]["content"]
        self.assertIn("Reply in English by default", system_prompt)
        self.assertIn("reply in that language instead", system_prompt)
        self.assertNotRegex(system_prompt, CJK_RE)

    def test_llm_service_rag_prompt_is_english_and_grounded(self):
        service = LLMService()
        service._rag_service = type(
            "FakeRagService",
            (),
            {"get_augmented_context": staticmethod(lambda user_id, message: "Document chunk A")},
        )()
        captured = {}

        def fake_call(messages, **kwargs):
            captured["messages"] = messages
            return {"choices": [{"message": {"content": "Grounded answer"}}]}

        with patch.object(service, "_call_llm_api", side_effect=fake_call):
            response = service.generate_response("Summarise this", user_id="user-1", use_rag=True)

        self.assertEqual(response, "Grounded answer")
        system_prompt = captured["messages"][0]["content"]
        self.assertIn("knowledge base materials", system_prompt)
        self.assertIn("Document chunk A", system_prompt)
        self.assertIn("Reply in English by default", system_prompt)
        self.assertNotRegex(system_prompt, CJK_RE)

    def test_hiyori_profile_prompt_is_english(self):
        prompt = get_avatar_profile("hiyori")["system_prompt"]
        self.assertIn("You are Hiyori", prompt)
        self.assertNotRegex(prompt, CJK_RE)

    def test_volc_rtc_defaults_are_english_without_env_overrides(self):
        with patch.dict(os.environ, {"VOLC_RTC_SYSTEM_MESSAGES": "", "VOLC_RTC_WELCOME_MESSAGE": ""}, clear=False):
            system_messages = _parse_system_messages()
            settings = _get_settings()

        self.assertTrue(system_messages)
        self.assertTrue(all(not CJK_RE.search(message) for message in system_messages))
        self.assertEqual(settings.welcome_message, "Hello, I'm your AI assistant. How can I help you today?")

    def test_simple_response_generator_matches_english_and_chinese(self):
        english_response = SimpleResponseGenerator.generate_response("hello")
        chinese_response = SimpleResponseGenerator.generate_response("你好")

        self.assertIn("Hello", english_response)
        self.assertRegex(chinese_response, CJK_RE)


if __name__ == "__main__":
    unittest.main()
