"""Language detection and translation services."""

from typing import Optional, Dict
from langdetect import detect, LangDetectException
from deep_translator import GoogleTranslator


class LanguageService:
    """Handles language detection and translation."""

    # Language code mapping
    LANGUAGE_NAMES = {
        'en': 'English',
        'es': 'Spanish',
        'fr': 'French',
        'de': 'German',
        'it': 'Italian',
        'pt': 'Portuguese',
        'ru': 'Russian',
        'zh-cn': 'Chinese (Simplified)',
        'zh-tw': 'Chinese (Traditional)',
        'ja': 'Japanese',
        'ko': 'Korean',
        'ar': 'Arabic',
        'hi': 'Hindi',
        'tr': 'Turkish',
        'nl': 'Dutch',
        'pl': 'Polish',
        'sv': 'Swedish',
        'no': 'Norwegian',
        'da': 'Danish',
        'fi': 'Finnish',
        'el': 'Greek',
        'he': 'Hebrew',
        'th': 'Thai',
        'vi': 'Vietnamese',
        'id': 'Indonesian',
        'uk': 'Ukrainian',
        'cs': 'Czech',
        'ro': 'Romanian',
        'hu': 'Hungarian',
        'bg': 'Bulgarian',
    }

    def __init__(self):
        """Initialize language service."""
        pass

    def detect_language(self, text: str) -> Optional[str]:
        """
        Detect the language of given text.

        Args:
            text: Text to analyze

        Returns:
            Language code (e.g., 'en', 'es', 'fr') or None if detection fails
        """
        if not text or not text.strip():
            return None

        try:
            lang = detect(text)
            return lang
        except LangDetectException:
            return None

    # Language code mapping for Google Translator
    GOOGLE_LANG_MAP = {
        'zh': 'zh-CN',     # Chinese (default to simplified)
        'zh-cn': 'zh-CN',  # Chinese Simplified
        'zh-tw': 'zh-TW',  # Chinese Traditional
        'he': 'iw',        # Hebrew (Google uses 'iw')
    }

    def _normalize_lang_code(self, lang_code: str) -> str:
        """Convert our language codes to Google Translator format."""
        return self.GOOGLE_LANG_MAP.get(lang_code.lower(), lang_code)

    def translate_text(
        self,
        text: str,
        target_language: str,
        source_language: str = 'auto'
    ) -> Optional[str]:
        """
        Translate text to target language.

        Args:
            text: Text to translate
            target_language: Target language code
            source_language: Source language code ('auto' for auto-detection)

        Returns:
            Translated text or None if translation fails
        """
        if not text or not text.strip():
            return None

        # Don't translate if source and target are the same
        if source_language != 'auto' and source_language == target_language:
            return text

        # Normalize language codes for Google Translator
        target_lang_normalized = self._normalize_lang_code(target_language)
        source_lang_normalized = 'auto' if source_language == 'auto' else self._normalize_lang_code(source_language)

        try:
            translator = GoogleTranslator(source=source_lang_normalized, target=target_lang_normalized)

            # Handle long texts by chunking (Google Translator has a 5000 char limit)
            if len(text) > 4500:
                # Split into sentences or chunks
                chunks = self._chunk_text(text, max_length=4500)
                translated_chunks = []

                for chunk in chunks:
                    translated = translator.translate(chunk)
                    if translated:
                        translated_chunks.append(translated)

                return ' '.join(translated_chunks)
            else:
                return translator.translate(text)

        except Exception as e:
            print(f"Translation error: {e}")
            return None

    def translate_article(
        self,
        article: Dict,
        target_language: str
    ) -> Dict[str, Optional[str]]:
        """
        Translate article title, description, and content.

        Args:
            article: Article dictionary with 'title', 'description', 'content'
            target_language: Target language code

        Returns:
            Dictionary with translated fields
        """
        # Detect source language from title
        source_lang = self.detect_language(article.get('title', ''))
        if not source_lang:
            source_lang = 'auto'

        # Skip translation if already in target language
        if source_lang == target_language:
            return {
                'title_translated': article.get('title'),
                'description_translated': article.get('description'),
                'content_translated': article.get('content'),
                'source_language': source_lang
            }

        result = {
            'source_language': source_lang
        }

        # Translate title
        if article.get('title'):
            result['title_translated'] = self.translate_text(
                article['title'],
                target_language,
                source_lang
            )

        # Translate description
        if article.get('description'):
            result['description_translated'] = self.translate_text(
                article['description'],
                target_language,
                source_lang
            )

        # Translate content
        if article.get('content'):
            result['content_translated'] = self.translate_text(
                article['content'],
                target_language,
                source_lang
            )

        return result

    def _chunk_text(self, text: str, max_length: int = 4500) -> list:
        """
        Split text into chunks that don't exceed max_length.

        Args:
            text: Text to chunk
            max_length: Maximum length per chunk

        Returns:
            List of text chunks
        """
        if len(text) <= max_length:
            return [text]

        chunks = []
        sentences = text.replace('! ', '!|').replace('? ', '?|').replace('. ', '.|').split('|')

        current_chunk = ""
        for sentence in sentences:
            if len(current_chunk) + len(sentence) + 1 <= max_length:
                current_chunk += sentence + " "
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence + " "

        if current_chunk:
            chunks.append(current_chunk.strip())

        return chunks

    @staticmethod
    def get_supported_languages() -> Dict[str, str]:
        """Get dictionary of supported language codes and names."""
        return LanguageService.LANGUAGE_NAMES.copy()
