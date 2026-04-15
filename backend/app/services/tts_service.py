import asyncio
import importlib.util
import os
import shutil
import subprocess
import tempfile
from typing import Optional, List, Dict

from ..utils.logger import log_info, log_error, log_warning


class TTSService:
    AVAILABLE_LANGUAGES = [
        {"code": "zh-cn", "name": "Chinese (Simplified)"},
        {"code": "en-us", "name": "English (US)"},
        {"code": "en-gb", "name": "English (UK)"},
        {"code": "ja-jp", "name": "Japanese"},
        {"code": "ko-kr", "name": "Korean"},
    ]

    AVAILABLE_VOICES = [
        {"id": "zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao", "language": "zh-cn"},
        {"id": "zh-CN-YunxiNeural", "name": "Yunxi", "language": "zh-cn"},
        {"id": "en-US-JennyNeural", "name": "Jenny", "language": "en-us"},
        {"id": "en-US-GuyNeural", "name": "Guy", "language": "en-us"},
        {"id": "en-GB-SoniaNeural", "name": "Sonia", "language": "en-gb"},
        {"id": "ja-JP-NanamiNeural", "name": "Nanami", "language": "ja-jp"},
        {"id": "ko-KR-SunHiNeural", "name": "SunHi", "language": "ko-kr"},
    ]

    def __init__(self):
        root_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'tts')
        self.model_path = os.path.join(root_dir, 'kokoro-v1.0.onnx')
        self.voices_path = os.path.join(root_dir, 'voices-v1.0.bin')
        self.kokoro_command = shutil.which('kokoro-tts')
        self.edge_tts_available = importlib.util.find_spec('edge_tts') is not None

        self.kokoro_ready = bool(
            self.kokoro_command and os.path.exists(self.model_path) and os.path.exists(self.voices_path)
        )
        if self.kokoro_ready:
            log_info(f"TTS service initialised with Kokoro CLI: {self.kokoro_command}")
        elif self.edge_tts_available:
            log_info("TTS service initialised with edge-tts fallback")
        else:
            log_warning("No supported TTS backend is installed; only configuration endpoints are available")

    def is_available(self) -> bool:
        return self.kokoro_ready or self.edge_tts_available

    def default_format(self) -> str:
        return 'wav' if self.kokoro_ready else 'mp3'

    def default_mime_type(self) -> str:
        return 'audio/wav' if self.kokoro_ready else 'audio/mpeg'

    def get_languages(self) -> List[Dict[str, str]]:
        return list(self.AVAILABLE_LANGUAGES)

    def get_voices(self, language: Optional[str] = None) -> List[Dict[str, str]]:
        if not language:
            return list(self.AVAILABLE_VOICES)
        normalized = language.lower()
        return [voice for voice in self.AVAILABLE_VOICES if voice["language"] == normalized]

    def _resolve_edge_voice(self, lang: str, voice: Optional[str]) -> str:
        if voice and any(item["id"] == voice for item in self.AVAILABLE_VOICES):
            return voice

        normalized = (lang or "zh-cn").lower()
        for candidate in self.AVAILABLE_VOICES:
            if candidate["language"] == normalized:
                return candidate["id"]
        return "zh-CN-XiaoxiaoNeural"

    def _run_edge_tts(self, text: str, output_file: str, lang: str, voice: Optional[str], speed: float) -> str:
        import edge_tts

        resolved_voice = self._resolve_edge_voice(lang, voice)
        rate = int((speed - 1.0) * 100)
        rate_str = f"{rate:+d}%"

        async def synthesize():
            communicate = edge_tts.Communicate(text=text, voice=resolved_voice, rate=rate_str)
            await communicate.save(output_file)

        asyncio.run(synthesize())
        log_info(f"edge-tts synthesis completed: {output_file}")
        return output_file

    def _run_kokoro(self, text: str, output_file: str, lang: str, voice: Optional[str], speed: float) -> str:
        chosen_voice = voice or "zh_female"
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as temp_text_file:
            temp_text_file.write(text)
            temp_text_path = temp_text_file.name

        try:
            cmd = [
                self.kokoro_command,
                temp_text_path,
                output_file,
                '--model', self.model_path,
                '--voices', self.voices_path,
                '--lang', lang,
                '--voice', chosen_voice,
                '--speed', str(speed),
            ]
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                shell=False,
            )
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or "kokoro-tts execution failed")
            log_info(f"Kokoro TTS synthesis completed: {output_file}")
            return output_file
        finally:
            if os.path.exists(temp_text_path):
                os.unlink(temp_text_path)

    def text_to_speech(
        self,
        text: str,
        output_file: Optional[str] = None,
        lang: str = 'zh-cn',
        voice: Optional[str] = None,
        speed: float = 1.0,
    ) -> str:
        if not text.strip():
            raise ValueError("Text cannot be empty")

        if output_file is None:
            suffix = '.wav' if self.kokoro_ready else '.mp3'
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
                output_file = temp.name

        try:
            if self.kokoro_ready:
                return self._run_kokoro(text=text, output_file=output_file, lang=lang, voice=voice, speed=speed)
            if self.edge_tts_available:
                return self._run_edge_tts(text=text, output_file=output_file, lang=lang, voice=voice, speed=speed)
            raise RuntimeError("No supported TTS backend is installed (kokoro-tts or edge-tts)")
        except Exception as exc:
            log_error(f"TTS conversion failed: {exc}")
            raise


tts_service = TTSService()
