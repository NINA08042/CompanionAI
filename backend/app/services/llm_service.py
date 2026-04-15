import os
from typing import Optional, Dict, Any, List, Tuple
from dotenv import load_dotenv
from openai import OpenAI
from ..utils.logger import log_info, log_error, log_warning

# Import the TTS service
from .tts_service import tts_service

# Load environment variables
load_dotenv()


class LLMConfigurationError(RuntimeError):
    """Raised when the text LLM is missing required configuration."""


class LLMProviderError(RuntimeError):
    """Raised when the text LLM provider returns an error."""


class LLMService:
    """LLM service built on the Volcano Ark OpenAI-compatible API."""

    DEFAULT_ARK_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
    LANGUAGE_POLICY = (
        "Language policy:\n"
        "- Reply in English by default.\n"
        "- If the user clearly writes in another language, reply in that language instead.\n"
        "- If the user's language is mixed or unclear, default to English."
    )

    def __init__(self):
        # Base system prompt
        self.base_system_prompt = (
            "You are CompanionAI, a helpful AI assistant. "
            "Provide friendly, accurate, and professional responses."
        )

        # Template used when retrieval context is available
        self.rag_system_prompt_template = """{base_prompt}

{language_policy}

You may use the following knowledge base materials when answering the user. If the materials are relevant, ground your answer in them. If they are not relevant, ignore them and answer normally.

---
{context}
---

Please follow these rules:
1. If the answer can be supported by the materials above, prioritise that information
2. Cite the source material briefly when it helps clarity
3. If the materials are not sufficient to answer the question, say so honestly"""

        # RAG service loaded lazily to avoid a circular import
        self._rag_service = None
        self.client = None
        self.api_key = ""
        self.base_url = self.DEFAULT_ARK_BASE_URL
        self.model = ""
        self.refresh_client()
    
    @property
    def rag_service(self):
        """Load the RAG service lazily."""
        if self._rag_service is None:
            from .rag_service import rag_service
            self._rag_service = rag_service
        return self._rag_service
    
    @property
    def system_prompt(self):
        """Compatibility property retained for older call sites."""
        return self.base_system_prompt

    def _compose_base_prompt(self, prompt: Optional[str] = None) -> str:
        base_prompt = (prompt or self.base_system_prompt).strip()
        if "Language policy:" in base_prompt:
            return base_prompt
        return f"{base_prompt}\n\n{self.LANGUAGE_POLICY}"

    def _build_system_prompt(self, base_prompt: Optional[str], rag_context: str = "") -> str:
        composed_prompt = self._compose_base_prompt(base_prompt)
        if not rag_context:
            return composed_prompt
        return self.rag_system_prompt_template.format(
            base_prompt=composed_prompt,
            language_policy=self.LANGUAGE_POLICY,
            context=rag_context,
        )

    def refresh_client(self) -> None:
        """Reload the Volcano Ark client configuration from environment variables."""
        self.api_key = (os.getenv('VOLC_ARK_API_KEY') or "").strip()
        self.base_url = (os.getenv('VOLC_ARK_BASE_URL') or self.DEFAULT_ARK_BASE_URL).strip()
        self.model = (
            os.getenv('VOLC_LLM_MODEL')
            or os.getenv('VOLC_RTC_LLM_MODEL')
            or 'doubao-seed-1-6-flash-250828'
        ).strip()

        if self.api_key and self.base_url:
            self.client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        else:
            self.client = None

    def get_status(self) -> Dict[str, Any]:
        self.refresh_client()
        return {
            "configured": bool(self.client and self.model),
            "provider": "volc_ark",
            "model": self.model,
            "base_url": self.base_url,
        }

    def is_configured(self) -> bool:
        return self.get_status()["configured"]

    def _ensure_client(self) -> None:
        self.refresh_client()
        if self.client and self.model:
            return
        raise LLMConfigurationError(
            "The Volcano text LLM is not configured. Set VOLC_ARK_API_KEY and confirm VOLC_ARK_BASE_URL and VOLC_RTC_LLM_MODEL/VOLC_LLM_MODEL are available."
        )

    def _call_llm_api(self, messages: List[Dict[str, str]], **kwargs) -> Dict[str, Any]:
        """Call the Volcano Ark text API and return a normalised response."""
        self._ensure_client()

        try:
            log_info(f"Calling the Volcano Ark API with model: {self.model}")
            response = self.client.chat.completions.create(
                model=kwargs.get("model", self.model),
                messages=messages,
                temperature=kwargs.get("temperature", 0.6),
                max_tokens=kwargs.get("max_tokens", 1024)
            )

            content = ""
            if response.choices and response.choices[0].message:
                content = response.choices[0].message.content or ""
            if isinstance(content, list):
                content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
            content = str(content).strip()
            if not content:
                raise LLMProviderError("The Volcano text LLM returned an empty response")

            log_info("Volcano Ark API call completed successfully")
            response_dict = {
                'choices': [{
                    'message': {
                        'content': content
                    }
                }]
            }
            return response_dict
        except LLMConfigurationError:
            raise
        except Exception as e:
            error_message = str(e)
            log_error(f"Volcano Ark API call failed: {error_message}", exc_info=True)
            raise LLMProviderError(f"The Volcano text LLM request failed: {error_message}")
    
    def generate_response(self, user_message: str, conversation_history: Optional[List[Dict[str, str]]] = None,
                          user_id: Optional[str] = None, use_rag: bool = True,
                          system_prompt: Optional[str] = None) -> str:
        """
        Generate a response for the user's message, optionally with RAG enhancement.
        
        Args:
            user_message: The latest user message.
            conversation_history: Optional conversation history.
            user_id: User id used for RAG retrieval.
            use_rag: Whether retrieval augmentation should be enabled.
        
        Returns:
            The generated response text.
        """
        base_prompt = system_prompt or self.base_system_prompt

        # Retrieve optional RAG context
        rag_context = ""
        if use_rag and user_id:
            try:
                rag_context = self.rag_service.get_augmented_context(user_id, user_message)
                if rag_context:
                    log_info(f"RAG returned relevant context for user: {user_id}")
            except Exception as e:
                log_warning(f"RAG retrieval failed; continuing without augmentation: {e}")
        
        # Build the system prompt
        system_prompt = self._build_system_prompt(base_prompt, rag_context)
        
        # Build the message list
        messages = [{"role": "system", "content": system_prompt}]
        
        # Add existing conversation history when available
        if conversation_history:
            messages.extend(conversation_history)
        
        # Append the latest user message
        messages.append({"role": "user", "content": user_message})
        
        try:
            response = self._call_llm_api(messages)
            if response.get('choices') and len(response['choices']) > 0:
                return response['choices'][0]['message']['content'].strip()
            else:
                raise LLMProviderError("The Volcano text LLM returned an unexpected response format")
        except Exception as e:
            log_error(f"LLM API call failed: {e}", exc_info=True)
            raise
            
    def stream_response(self, user_message: str, conversation_history: Optional[List[Dict[str, str]]] = None,
                        user_id: Optional[str] = None, use_rag: bool = True):
        """
        Stream a response for the user's message, optionally with RAG enhancement.

        Yields:
            str: Generated response chunks.
        """
        self._ensure_client()

        # Retrieve optional RAG context
        rag_context = ""
        if use_rag and user_id:
            try:
                rag_context = self.rag_service.get_augmented_context(user_id, user_message)
                if rag_context:
                    log_info(f"RAG returned relevant context for user: {user_id}")
            except Exception as e:
                log_warning(f"RAG retrieval failed; continuing without augmentation: {e}")

        # Build the system prompt
        system_prompt = self._build_system_prompt(self.base_system_prompt, rag_context)

        # Build the message list
        messages = [{"role": "system", "content": system_prompt}]
        if conversation_history:
            messages.extend(conversation_history)
        messages.append({"role": "user", "content": user_message})

        try:
            log_info(f"Starting a streamed Volcano Ark API call with model: {self.model}")
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.6,
                max_tokens=1024,
                stream=True
            )

            for chunk in response:
                if not chunk or not getattr(chunk, 'choices', None):
                    continue
                choice = chunk.choices[0]
                delta = getattr(choice, 'delta', None)
                if delta and getattr(delta, 'content', None):
                    yield delta.content
        except LLMConfigurationError:
            raise
        except Exception as e:
            error_message = str(e)
            log_error(f"Streamed Volcano Ark API call failed: {error_message}", exc_info=True)
            raise LLMProviderError(f"The Volcano text LLM request failed: {error_message}")

    def generate_response_with_audio(self, user_message: str, conversation_history: Optional[List[Dict[str, str]]] = None, 
                                  audio_output: Optional[str] = None, lang: str = 'zh-cn', 
                                  voice: str = 'zh_female', speed: float = 1.0) -> Tuple[str, Optional[str]]:
        """
        Generate a text response and optionally convert it to audio.
        
        Args:
            user_message: The latest user message.
            conversation_history: Optional conversation history.
            audio_output: Output audio file path. None disables audio generation.
            lang: Language code.
            voice: Voice identifier.
            speed: Playback speed.
        
        Returns:
            Tuple[str, Optional[str]]: (text response, audio file path)
        """
        text_response = self.generate_response(user_message, conversation_history)
        
        # Convert the response to speech when requested
        audio_file = None
        if audio_output:
            try:
                log_info("Converting the text response to audio")
                audio_file = tts_service.text_to_speech(
                    text=text_response,
                    output_file=audio_output,
                    lang=lang,
                    voice=voice,
                    speed=speed
                )
            except Exception as e:
                log_error(f"Text-to-speech conversion failed: {str(e)}")
                # Return the text response even if TTS fails
        
        return text_response, audio_file
    
    def format_conversation_history(self, messages: List[Dict[str, Any]]) -> List[Dict[str, str]]:
        """
        Convert stored database messages into the format required by the OpenAI-compatible API.
        
        Args:
            messages: Message records from the database.
        
        Returns:
            A list of formatted message objects.
        """
        formatted_messages = []
        for msg in messages:
            if msg.get('role') in ['user', 'assistant']:
                formatted_messages.append({
                    "role": msg['role'],
                    "content": msg.get('content', '')
                })
        return formatted_messages

# Create the global LLM service instance
llm_service = LLMService()
