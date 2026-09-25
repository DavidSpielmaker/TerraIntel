"""Article summarization engine."""

from typing import Optional, Dict
import re


class Summarizer:
    """Generates concise summaries of articles."""

    def __init__(self, api_key: Optional[str] = None, provider: str = 'extractive'):
        """
        Initialize summarizer.

        Args:
            api_key: API key for external summarization service (OpenAI, Anthropic, etc.)
            provider: Summarization method ('extractive', 'openai', 'anthropic')
        """
        self.api_key = api_key
        self.provider = provider

    def summarize(
        self,
        text: str,
        max_sentences: int = 5,
        method: Optional[str] = None
    ) -> Optional[str]:
        """
        Generate a summary of the given text.

        Args:
            text: Text to summarize
            max_sentences: Maximum number of sentences in summary
            method: Override default summarization method

        Returns:
            Summary text or None if summarization fails
        """
        if not text or not text.strip():
            return None

        method = method or self.provider

        if method == 'extractive':
            return self._extractive_summary(text, max_sentences)
        elif method == 'openai' and self.api_key:
            return self._openai_summary(text, max_sentences)
        elif method == 'anthropic' and self.api_key:
            return self._anthropic_summary(text, max_sentences)
        else:
            # Fallback to extractive
            return self._extractive_summary(text, max_sentences)

    def _extractive_summary(self, text: str, max_sentences: int = 5) -> str:
        """
        Create summary by extracting key sentences.
        Uses simple heuristics: prioritize sentences with keywords and early position.

        Args:
            text: Text to summarize
            max_sentences: Maximum sentences to extract

        Returns:
            Extracted summary
        """
        # Limit input text length to avoid processing huge documents
        if len(text) > 5000:
            text = text[:5000]

        # Clean and split into sentences
        sentences = self._split_into_sentences(text)

        # Filter out very short or very long sentences
        sentences = [s for s in sentences if 10 < len(s) < 500]

        if not sentences:
            # Fallback: truncate text to reasonable length
            return text[:800] + '...' if len(text) > 800 else text

        if len(sentences) <= max_sentences:
            return ' '.join(sentences[:max_sentences])

        # Score sentences based on:
        # 1. Position (earlier sentences get higher scores)
        # 2. Length (prefer medium-length sentences)
        # 3. Keywords presence
        keywords = self._extract_keywords(text)

        scored_sentences = []
        for idx, sentence in enumerate(sentences):
            score = 0

            # Position score (favor first sentences)
            position_score = 1.0 / (idx + 1)
            score += position_score * 10

            # Length score (favor medium-length sentences, 10-30 words)
            word_count = len(sentence.split())
            if 10 <= word_count <= 30:
                score += 5
            elif word_count < 5:
                score -= 5

            # Keyword score
            sentence_lower = sentence.lower()
            keyword_count = sum(1 for kw in keywords if kw in sentence_lower)
            score += keyword_count * 3

            scored_sentences.append((score, sentence, idx))

        # Sort by score (descending) and select top sentences
        scored_sentences.sort(key=lambda x: x[0], reverse=True)
        top_sentences = scored_sentences[:max_sentences]

        # Sort selected sentences by original position to maintain flow
        top_sentences.sort(key=lambda x: x[2])

        return ' '.join([sent[1] for sent in top_sentences])

    def _split_into_sentences(self, text: str) -> list:
        """
        Split text into sentences.

        Args:
            text: Text to split

        Returns:
            List of sentences
        """
        # Simple sentence splitting
        text = re.sub(r'\s+', ' ', text)  # Normalize whitespace
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]

    def _extract_keywords(self, text: str, top_n: int = 10) -> list:
        """
        Extract important keywords from text.

        Args:
            text: Text to analyze
            top_n: Number of keywords to extract

        Returns:
            List of keywords
        """
        # Common words to exclude
        stop_words = {
            'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
            'of', 'with', 'by', 'from', 'as', 'is', 'was', 'are', 'been', 'be',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
            'should', 'may', 'might', 'can', 'this', 'that', 'these', 'those',
            'it', 'its', 'they', 'them', 'their', 'we', 'our', 'you', 'your',
            'he', 'him', 'his', 'she', 'her', 'said', 'says', 'about', 'into',
            'than', 'other', 'some', 'such', 'only', 'also', 'when', 'where',
            'who', 'which', 'what', 'how', 'why', 'there', 'here', 'more', 'much'
        }

        # Tokenize and clean
        words = re.findall(r'\b[a-z]+\b', text.lower())
        words = [w for w in words if w not in stop_words and len(w) > 3]

        # Count frequency
        word_freq = {}
        for word in words:
            word_freq[word] = word_freq.get(word, 0) + 1

        # Sort by frequency
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)

        return [word for word, freq in sorted_words[:top_n]]

    def _openai_summary(self, text: str, max_sentences: int = 5) -> Optional[str]:
        """
        Summarize using OpenAI API.

        Args:
            text: Text to summarize
            max_sentences: Target number of sentences

        Returns:
            Summary or None if API call fails
        """
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.api_key)

            prompt = f"""Summarize this news article in {max_sentences} complete sentences that tell the full story from beginning to end.

Structure your summary as follows:
- First sentence: Main event or development (who, what, when, where)
- Middle sentences: Key details, sequence of events, and important context
- Final sentence: Outcome, implications, or current status

Include all essential facts. This is not a teaser - tell the complete story with fewer details.

Article:
{text[:4000]}"""  # Limit text length to manage tokens

            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You are a news summarizer. Create complete, standalone summaries that tell the full story, not teasers."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=300,
                temperature=0.3
            )

            return response.choices[0].message.content.strip()

        except Exception as e:
            print(f"OpenAI summarization error: {e}")
            return None

    def _anthropic_summary(self, text: str, max_sentences: int = 5) -> Optional[str]:
        """
        Summarize using Anthropic API.

        Args:
            text: Text to summarize
            max_sentences: Target number of sentences

        Returns:
            Summary or None if API call fails
        """
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=self.api_key)

            prompt = f"""Summarize this news article in {max_sentences} complete sentences that tell the full story from beginning to end.

Structure your summary as follows:
- First sentence: Main event or development (who, what, when, where)
- Middle sentences: Key details, sequence of events, and important context
- Final sentence: Outcome, implications, or current status

Include all essential facts. This is not a teaser - tell the complete story with fewer details.

Article:
{text[:4000]}"""

            message = client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=300,
                system="You are a news summarizer. Create complete, standalone summaries that tell the full story, not teasers.",
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )

            return message.content[0].text.strip()

        except Exception as e:
            print(f"Anthropic summarization error: {e}")
            return None

    def summarize_article(
        self,
        article: Dict,
        use_translated: bool = False,
        max_sentences: int = 5
    ) -> Optional[str]:
        """
        Summarize an article using title, description, and content.

        Args:
            article: Article dictionary
            use_translated: Use translated content if available
            max_sentences: Maximum sentences in summary

        Returns:
            Summary text
        """
        # Determine which content to use
        if use_translated:
            content = article.get('content_translated') or article.get('content', '')
            description = article.get('description_translated') or article.get('description', '')
        else:
            content = article.get('content', '')
            description = article.get('description', '')

        # Combine available text
        text_parts = []
        if description:
            text_parts.append(description)
        if content:
            text_parts.append(content)

        full_text = ' '.join(text_parts)

        if not full_text.strip():
            return None

        return self.summarize(full_text, max_sentences)
