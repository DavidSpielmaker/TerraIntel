"""Enhanced topic detection with NLP, contextual analysis, and AI fallback."""

import re
from typing import List, Set, Dict, Tuple, Optional
from collections import defaultdict
import os


class EnhancedTopicDetector:
    """
    Enhanced topic detection using:
    1. Multi-phrase keyword matching (contextual)
    2. Named entity recognition patterns
    3. TF-IDF-like relevance scoring
    4. Topic co-occurrence rules
    5. Optional OpenAI fallback for complex cases
    """

    # Multi-word phrases for better context (higher weight)
    TOPIC_PHRASES = {
        'politics': [
            'political campaign', 'election results', 'voting rights', 'political party',
            'legislative session', 'executive order', 'diplomatic relations', 'foreign policy',
            'peace talks', 'white house', 'state department', 'capitol hill', 'biden administration',
            'trump administration', 'presidential race', 'midterm elections', 'political protest',
            'government shutdown', 'congressional hearing', 'senate floor', 'house vote',
            'political rally', 'campaign trail', 'town hall', 'voter turnout', 'electoral college'
        ],
        'defense': [
            'military operation', 'defense budget', 'armed forces', 'joint chiefs',
            'military base', 'troop deployment', 'defense secretary', 'military aid',
            'fighter jets', 'aircraft carrier', 'naval forces', 'air force', 'marines',
            'military exercise', 'drone strike', 'missile defense', 'nuclear weapons',
            'war zone', 'combat zone', 'military personnel', 'veterans affairs'
        ],
        'security': [
            'cyber attack', 'data breach', 'security breach', 'national security',
            'homeland security', 'terrorist attack', 'security threat', 'intelligence agencies',
            'cyber security', 'ransomware attack', 'hacking incident', 'security forces',
            'counter terrorism', 'border security', 'threat assessment', 'security alert',
            'armed conflict', 'security council', 'peacekeeping forces', 'ukraine war',
            'russia ukraine', 'ukraine russia', 'russian invasion', 'israel hamas',
            'gaza conflict', 'middle east conflict', 'taiwan strait', 'south china sea'
        ],
        'energy': [
            'oil prices', 'gas prices', 'energy crisis', 'power outage', 'renewable energy',
            'solar energy', 'wind power', 'nuclear power', 'energy sector', 'crude oil',
            'natural gas', 'power plant', 'energy market', 'fuel costs', 'electricity grid',
            'energy policy', 'opec meeting', 'pipeline project', 'energy independence'
        ],
        'economics': [
            'stock market', 'interest rates', 'economic growth', 'gdp growth', 'inflation rate',
            'unemployment rate', 'economic policy', 'fiscal policy', 'monetary policy',
            'federal reserve', 'central bank', 'financial markets', 'economic crisis',
            'trade war', 'trade deal', 'economic outlook', 'market crash', 'recession fears',
            'job market', 'housing market', 'wall street', 'economic recovery'
        ],
        'business': [
            'tech giant', 'fortune 500', 'stock price', 'quarterly earnings', 'merger deal',
            'corporate merger', 'business deal', 'company profits', 'market share',
            'business strategy', 'startup funding', 'venture capital', 'ipo launch',
            'business growth', 'corporate layoffs', 'company restructuring'
        ],
        'technology': [
            'artificial intelligence', 'machine learning', 'tech industry', 'silicon valley',
            'tech company', 'software update', 'tech giants', 'cyber security', 'data privacy',
            'tech sector', 'ai technology', 'quantum computing', 'cloud computing',
            'tech innovation', 'digital transformation', 'tech startup'
        ],
        'health': [
            'public health', 'health crisis', 'medical breakthrough', 'clinical trial',
            'health care', 'pandemic response', 'vaccine rollout', 'health officials',
            'medical research', 'health system', 'emergency room', 'mental health',
            'health insurance', 'drug approval', 'medical treatment'
        ],
        'environment': [
            'climate change', 'global warming', 'environmental crisis', 'climate crisis',
            'climate policy', 'carbon emissions', 'renewable energy', 'environmental protection',
            'climate action', 'sea level', 'extreme weather', 'natural disaster',
            'environmental damage', 'climate summit', 'paris agreement'
        ],
        'science': [
            'scientific research', 'space mission', 'scientific breakthrough', 'research study',
            'space exploration', 'nasa mission', 'scientific discovery', 'clinical trial',
            'research findings', 'space station', 'scientific study'
        ],
        'law': [
            'supreme court', 'court ruling', 'legal case', 'court decision', 'trial verdict',
            'legal battle', 'lawsuit filed', 'court hearing', 'legal challenge',
            'federal court', 'appeals court', 'legal ruling', 'court order'
        ],
        'crime': [
            'police investigation', 'crime scene', 'murder case', 'drug trafficking',
            'organized crime', 'criminal investigation', 'arrest made', 'gang violence',
            'armed robbery', 'shooting incident', 'criminal charges', 'police chase',
            'drug bust', 'crime rate', 'law enforcement'
        ]
    }

    # Single keywords (from original detector - kept for compatibility)
    TOPIC_KEYWORDS = {
        'politics': {
            'government', 'parliament', 'congress', 'senate', 'election', 'vote', 'voting',
            'politician', 'politics', 'political', 'president', 'minister', 'democracy',
            'republican', 'democrat', 'conservative', 'liberal', 'legislation', 'campaign',
            'ballot', 'referendum', 'diplomacy', 'treaty', 'sanctions', 'embassy', 'regime',
            'administration', 'cabinet', 'governor', 'mayor', 'senator', 'impeachment',
            'biden', 'trump', 'obama', 'harris', 'pelosi', 'mcconnell', 'schumer'
        },
        'defense': {
            'military', 'army', 'navy', 'air force', 'marines', 'troops', 'soldiers',
            'defense', 'pentagon', 'nato', 'warfare', 'combat', 'weapon', 'missile',
            'nuclear', 'tank', 'artillery', 'veterans', 'deployment', 'commander'
        },
        'security': {
            'security', 'terrorism', 'terrorist', 'attack', 'threat', 'cybersecurity',
            'hacking', 'breach', 'surveillance', 'intelligence', 'cia', 'fbi',
            'extremist', 'bomb', 'explosion', 'shooting', 'hostage', 'raid',
            'war', 'conflict', 'ukraine', 'russia', 'putin', 'zelensky', 'kyiv',
            'invasion', 'gaza', 'hamas', 'israel', 'ceasefire', 'casualties'
        },
        'energy': {
            'energy', 'oil', 'gas', 'petroleum', 'coal', 'renewable', 'solar', 'wind',
            'nuclear energy', 'power plant', 'pipeline', 'electricity', 'opec'
        },
        'economics': {
            'economy', 'gdp', 'inflation', 'recession', 'market', 'stock', 'bond',
            'trade', 'finance', 'bank', 'federal reserve', 'interest rate', 'unemployment',
            'tariff', 'tax', 'debt', 'credit'
        },
        'business': {
            'business', 'company', 'corporation', 'ceo', 'startup', 'merger',
            'acquisition', 'revenue', 'profit', 'shareholder', 'industry'
        },
        'technology': {
            'technology', 'tech', 'software', 'hardware', 'ai', 'internet', 'app',
            'smartphone', 'blockchain', 'cryptocurrency', 'quantum', 'silicon valley'
        },
        'health': {
            'health', 'medical', 'hospital', 'doctor', 'disease', 'virus', 'pandemic',
            'vaccine', 'treatment', 'drug', 'cancer', 'mental health'
        },
        'environment': {
            'environment', 'climate', 'global warming', 'emissions', 'pollution',
            'conservation', 'endangered', 'wildfire', 'flood', 'drought'
        },
        'science': {
            'science', 'research', 'study', 'nasa', 'space', 'discovery', 'experiment'
        },
        'law': {
            'court', 'judge', 'trial', 'lawsuit', 'verdict', 'justice', 'lawyer',
            'supreme court', 'litigation', 'ruling'
        },
        'crime': {
            'crime', 'arrest', 'murder', 'theft', 'robbery', 'police', 'investigation',
            'drugs', 'gang', 'victim', 'suspect'
        }
    }

    # Topic exclusion rules
    EXCLUSION_RULES = {
        ('crime', 'health'),  # Crime articles mentioning hospitals aren't health news
        ('sports', 'health'),  # Sports injuries aren't health news
        ('entertainment', 'politics')  # Celebrity political commentary is entertainment
    }

    # Topic priority rules (when multiple topics detected, prioritize certain combinations)
    PRIORITY_RULES = {
        'security': ['defense', 'crime'],  # Security threats trump defense/crime
        'politics': ['law', 'economics'],  # Political law/economics is primarily politics
    }

    def __init__(
        self,
        min_score: float = 0.12,
        max_topics: int = 3,
        use_ai_fallback: bool = False,
        openai_key: Optional[str] = None
    ):
        """
        Initialize enhanced topic detector.

        Args:
            min_score: Minimum relevance score (0-1) for topic assignment
            max_topics: Maximum topics per article
            use_ai_fallback: Use OpenAI for ambiguous cases
            openai_key: OpenAI API key for fallback
        """
        self.min_score = min_score
        self.max_topics = max_topics
        self.use_ai_fallback = use_ai_fallback
        self.openai_key = openai_key or os.getenv('OPENAI_API_KEY')

        # Pre-compile patterns
        self._keyword_patterns = {}
        self._phrase_patterns = {}

        # Compile single keyword patterns
        for topic, keywords in self.TOPIC_KEYWORDS.items():
            patterns = [re.compile(r'\b' + re.escape(kw) + r'\b', re.IGNORECASE)
                       for kw in keywords]
            self._keyword_patterns[topic] = patterns

        # Compile phrase patterns (higher weight)
        for topic, phrases in self.TOPIC_PHRASES.items():
            patterns = [re.compile(re.escape(phrase), re.IGNORECASE)
                       for phrase in phrases]
            self._phrase_patterns[topic] = patterns

    def detect_topics(
        self,
        title: str = '',
        description: str = '',
        content: str = ''
    ) -> List[str]:
        """
        Detect topics using enhanced multi-strategy approach.

        Args:
            title: Article title
            description: Article description
            content: Full article content

        Returns:
            List of detected topics, ordered by relevance
        """
        # Strategy 1: Phrase-based detection (most reliable)
        phrase_scores = self._detect_by_phrases(title, description, content)

        # Strategy 2: Keyword-based detection
        keyword_scores = self._detect_by_keywords(title, description, content)

        # Combine scores (phrases weighted 2x)
        combined_scores = defaultdict(float)
        for topic, score in phrase_scores.items():
            combined_scores[topic] += score * 2.0

        for topic, score in keyword_scores.items():
            combined_scores[topic] += score

        # Normalize
        if combined_scores:
            max_score = max(combined_scores.values())
            if max_score > 0:
                for topic in combined_scores:
                    combined_scores[topic] /= max_score

        # Filter by minimum score
        relevant_topics = [
            (topic, score) for topic, score in combined_scores.items()
            if score >= self.min_score
        ]
        relevant_topics.sort(key=lambda x: x[1], reverse=True)

        # Get top topics
        detected = [topic for topic, score in relevant_topics[:self.max_topics]]

        # Apply exclusion rules
        detected = self._apply_exclusion_rules(detected)

        # Apply priority rules
        detected = self._apply_priority_rules(detected, combined_scores)

        # Fallback to AI if no topics detected and AI is enabled
        if not detected and self.use_ai_fallback and self.openai_key:
            detected = self._ai_fallback(title, description, content[:500])

        return detected

    def _detect_by_phrases(self, title: str, description: str, content: str) -> Dict[str, float]:
        """Detect topics using multi-word phrases."""
        scores = defaultdict(float)

        # Truncate content to avoid over-weighting
        content_sample = content[:2000] if content else ''

        text_segments = {
            'title': (title or '', 5),      # Phrases in title = very relevant
            'description': (description or '', 3),
            'content': (content_sample, 1)
        }

        for topic, patterns in self._phrase_patterns.items():
            total_matches = 0
            total_weight = 0

            for segment_name, (text, weight) in text_segments.items():
                if not text:
                    continue

                matches = sum(1 for pattern in patterns if pattern.search(text))
                total_matches += matches * weight
                total_weight += weight

            if total_weight > 0 and total_matches > 0:
                scores[topic] = total_matches / (total_weight * 0.5)  # Normalize

        return dict(scores)

    def _detect_by_keywords(self, title: str, description: str, content: str) -> Dict[str, float]:
        """Detect topics using single keywords."""
        scores = defaultdict(float)

        # Sample content to avoid over-weighting
        content_sample = content[:1000] if content else ''

        text_segments = {
            'title': (title or '', 3),
            'description': (description or '', 2),
            'content': (content_sample, 1)
        }

        for topic, patterns in self._keyword_patterns.items():
            total_matches = 0
            total_weight = 0

            for segment_name, (text, weight) in text_segments.items():
                if not text:
                    continue

                matches = sum(1 for pattern in patterns if pattern.search(text))
                total_matches += matches * weight
                total_weight += weight

            if total_weight > 0 and total_matches > 0:
                scores[topic] = total_matches / (total_weight * 2)  # Normalize

        return dict(scores)

    def _apply_exclusion_rules(self, topics: List[str]) -> List[str]:
        """Apply topic exclusion rules."""
        result = topics.copy()

        for topic1, topic2 in self.EXCLUSION_RULES:
            if topic1 in result and topic2 in result:
                # Remove the second topic
                result = [t for t in result if t != topic2]

        return result

    def _apply_priority_rules(self, topics: List[str], scores: Dict[str, float]) -> List[str]:
        """Apply topic priority rules."""
        if not topics:
            return topics

        result = topics.copy()

        for priority_topic, subordinate_topics in self.PRIORITY_RULES.items():
            if priority_topic in result:
                # Check if priority topic has high enough score
                if scores.get(priority_topic, 0) > 0.3:
                    # Remove subordinate topics
                    result = [t for t in result if t not in subordinate_topics or t == priority_topic]

        return result

    def _ai_fallback(self, title: str, description: str, content_sample: str) -> List[str]:
        """Use OpenAI to detect topics for ambiguous articles."""
        try:
            import openai
            openai.api_key = self.openai_key

            available_topics = list(self.TOPIC_KEYWORDS.keys())

            prompt = f"""Analyze this news article and identify the most relevant topics (max 3).

Available topics: {', '.join(available_topics)}

Title: {title}
Description: {description}
Content: {content_sample}

Return ONLY a comma-separated list of topics from the available topics list.
Example: politics, security, defense"""

            response = openai.ChatCompletion.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=50,
                temperature=0.3
            )

            result = response.choices[0].message.content.strip().lower()
            detected = [t.strip() for t in result.split(',') if t.strip() in available_topics]
            return detected[:self.max_topics]

        except Exception:
            return []

    def get_primary_topic(self, title: str = '', description: str = '', content: str = '') -> str:
        """Get the primary topic for an article."""
        topics = self.detect_topics(title, description, content)
        return topics[0] if topics else 'general'

    @classmethod
    def get_available_topics(cls) -> List[str]:
        """Get list of all available topics."""
        return sorted(cls.TOPIC_KEYWORDS.keys())
