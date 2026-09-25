"""Entity extraction using NLP for tracking people, organizations, and locations."""

import spacy
from typing import List, Dict, Optional, Tuple
from collections import Counter
import re
from fuzzywuzzy import fuzz


class EntityExtractor:
    """Extract and classify named entities from article text using spaCy."""

    # Entity types we care about
    TRACKED_ENTITY_TYPES = {
        'PERSON',      # People, including fictional
        'ORG',         # Companies, agencies, institutions
        'GPE',         # Countries, cities, states
        'PRODUCT',     # Objects, vehicles, foods, etc.
        'EVENT',       # Named hurricanes, battles, wars, sports events
        'LAW',         # Named documents made into laws
        'NORP',        # Nationalities or religious or political groups
        'FAC',         # Buildings, airports, highways, bridges
        'WORK_OF_ART'  # Titles of books, songs, etc.
    }

    # Common non-entities to filter out
    STOPLIST = {
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
        'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august',
        'september', 'october', 'november', 'december',
        'today', 'yesterday', 'tomorrow', 'tonight', 'now', 'here', 'there',
        'this', 'that', 'these', 'those', 'one', 'two', 'three', 'first', 'second',
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of',
        'with', 'from', 'by', 'about', 'as', 'into', 'through', 'during', 'before',
        'after', 'above', 'below', 'up', 'down', 'out', 'off', 'over', 'under'
    }

    def __init__(self, model_name: str = 'en_core_web_sm'):
        """
        Initialize entity extractor with spaCy model.

        Args:
            model_name: Name of spaCy model to load
        """
        self.nlp = spacy.load(model_name)
        # Disable unnecessary pipeline components for speed (keep only NER and dependencies)
        pipes_to_disable = []
        for pipe in ['parser', 'lemmatizer', 'tagger', 'tok2vec', 'attribute_ruler', 'senter']:
            if pipe in self.nlp.pipe_names and pipe != 'ner':
                pipes_to_disable.append(pipe)

        if pipes_to_disable:
            self.nlp.disable_pipes(pipes_to_disable)

    def extract_entities(
        self,
        text: str,
        min_length: int = 2,
        min_confidence: float = 0.0
    ) -> List[Dict]:
        """
        Extract named entities from text.

        Args:
            text: Input text to extract entities from
            min_length: Minimum entity name length
            min_confidence: Minimum confidence score (not used with spaCy, for compatibility)

        Returns:
            List of entity dictionaries with name, type, count, context
        """
        if not text or len(text.strip()) < 10:
            return []

        # Process text with spaCy
        doc = self.nlp(text)

        # Extract entities
        entities = []
        entity_counts = Counter()

        for ent in doc.ents:
            # Filter by entity type
            if ent.label_ not in self.TRACKED_ENTITY_TYPES:
                continue

            # Clean entity text
            entity_text = ent.text.strip()

            # Filter out short entities
            if len(entity_text) < min_length:
                continue

            # Filter out stoplist words
            if entity_text.lower() in self.STOPLIST:
                continue

            # Filter out pure numbers or dates
            if entity_text.replace(',', '').replace('.', '').isdigit():
                continue

            # Normalize entity name
            normalized_name = self._normalize_entity_name(entity_text)

            # Count occurrences
            entity_counts[normalized_name] += 1

            # Extract context (surrounding text)
            context = self._extract_context(doc, ent)

            entities.append({
                'name': normalized_name,
                'original_name': entity_text,
                'type': ent.label_,
                'context': context,
                'start_char': ent.start_char,
                'end_char': ent.end_char
            })

        # Deduplicate and aggregate entities
        aggregated = self._aggregate_entities(entities, entity_counts)

        return aggregated

    def extract_from_article(
        self,
        title: str,
        description: Optional[str] = None,
        content: Optional[str] = None
    ) -> Dict[str, any]:
        """
        Extract entities from article components with prominence scoring.

        Args:
            title: Article title (highest prominence)
            description: Article description/summary (medium prominence)
            content: Full article content (lower prominence)

        Returns:
            Dictionary with entities and prominence scores
        """
        all_entities = []
        prominence_scores = {}

        # Extract from title (highest prominence)
        if title:
            title_entities = self.extract_entities(title)
            for entity in title_entities:
                entity['source'] = 'title'
                prominence_scores[entity['name']] = max(
                    prominence_scores.get(entity['name'], 0),
                    1.0
                )
            all_entities.extend(title_entities)

        # Extract from description (medium prominence)
        if description:
            desc_entities = self.extract_entities(description)
            for entity in desc_entities:
                entity['source'] = 'description'
                prominence_scores[entity['name']] = max(
                    prominence_scores.get(entity['name'], 0),
                    0.7
                )
            all_entities.extend(desc_entities)

        # Extract from content (lower prominence)
        if content:
            # Limit content processing to avoid performance issues
            content_sample = content[:5000] if len(content) > 5000 else content
            content_entities = self.extract_entities(content_sample)
            for entity in content_entities:
                entity['source'] = 'content'
                prominence_scores[entity['name']] = max(
                    prominence_scores.get(entity['name'], 0),
                    0.5
                )
            all_entities.extend(content_entities)

        # Aggregate by entity name
        entity_dict = {}
        for entity in all_entities:
            name = entity['name']
            if name not in entity_dict:
                entity_dict[name] = {
                    'name': name,
                    'type': entity['type'],
                    'count': entity['count'],
                    'prominence': prominence_scores.get(name, 0.5),
                    'contexts': [entity['context']],
                    'sources': [entity['source']]
                }
            else:
                entity_dict[name]['count'] += entity['count']
                if entity['context'] not in entity_dict[name]['contexts']:
                    entity_dict[name]['contexts'].append(entity['context'])
                if entity['source'] not in entity_dict[name]['sources']:
                    entity_dict[name]['sources'].append(entity['source'])

        return {
            'entities': list(entity_dict.values()),
            'entity_count': len(entity_dict),
            'total_mentions': sum(e['count'] for e in entity_dict.values())
        }

    def _normalize_entity_name(self, name: str) -> str:
        """
        Normalize entity name for consistent matching.

        Args:
            name: Original entity name

        Returns:
            Normalized entity name
        """
        # Remove extra whitespace
        normalized = ' '.join(name.split())

        # Remove common prefixes/suffixes
        prefixes = ['the ', 'mr. ', 'mrs. ', 'ms. ', 'dr. ', 'mr ', 'mrs ', 'ms ', 'dr ']
        for prefix in prefixes:
            if normalized.lower().startswith(prefix):
                normalized = normalized[len(prefix):]

        # Title case for consistency
        normalized = normalized.title()

        return normalized

    def _extract_context(self, doc, entity, context_words: int = 5) -> str:
        """
        Extract surrounding context for an entity mention.

        Args:
            doc: spaCy Doc object
            entity: spaCy entity span
            context_words: Number of words before/after to include

        Returns:
            Context string
        """
        # Get tokens before and after
        start_idx = max(0, entity.start - context_words)
        end_idx = min(len(doc), entity.end + context_words)

        context_tokens = [token.text for token in doc[start_idx:end_idx]]
        context = ' '.join(context_tokens)

        # Limit context length
        if len(context) > 200:
            context = context[:200] + '...'

        return context

    def _aggregate_entities(
        self,
        entities: List[Dict],
        entity_counts: Counter
    ) -> List[Dict]:
        """
        Aggregate duplicate entities and add counts.

        Args:
            entities: List of extracted entities
            entity_counts: Counter of entity occurrences

        Returns:
            List of unique entities with counts
        """
        # Group by normalized name
        entity_map = {}

        for entity in entities:
            name = entity['name']

            if name not in entity_map:
                entity_map[name] = {
                    'name': name,
                    'type': entity['type'],
                    'count': entity_counts[name],
                    'context': entity['context']
                }

        return list(entity_map.values())

    def find_similar_entities(
        self,
        entity_name: str,
        entity_list: List[str],
        threshold: int = 85
    ) -> List[Tuple[str, int]]:
        """
        Find similar entity names using fuzzy matching.

        Useful for entity disambiguation (e.g., "USA" vs "United States").

        Args:
            entity_name: Entity name to match
            entity_list: List of existing entity names
            threshold: Minimum similarity score (0-100)

        Returns:
            List of (entity_name, score) tuples
        """
        matches = []

        for existing_entity in entity_list:
            # Use token set ratio for better matching
            score = fuzz.token_set_ratio(
                entity_name.lower(),
                existing_entity.lower()
            )

            if score >= threshold:
                matches.append((existing_entity, score))

        # Sort by score descending
        matches.sort(key=lambda x: x[1], reverse=True)

        return matches

    def merge_entity_variants(
        self,
        entities: List[Dict],
        similarity_threshold: int = 85
    ) -> Dict[str, List[str]]:
        """
        Identify entity name variants that should be merged.

        Args:
            entities: List of entity dictionaries
            similarity_threshold: Fuzzy matching threshold

        Returns:
            Dictionary mapping canonical names to variant names
        """
        entity_names = [e['name'] for e in entities]
        merged = {}
        processed = set()

        for i, entity_name in enumerate(entity_names):
            if entity_name in processed:
                continue

            # Find similar entities
            similar = self.find_similar_entities(
                entity_name,
                entity_names[i+1:],
                threshold=similarity_threshold
            )

            if similar:
                # Use longest name as canonical
                all_names = [entity_name] + [s[0] for s in similar]
                canonical = max(all_names, key=len)

                merged[canonical] = [n for n in all_names if n != canonical]
                processed.update(all_names)

        return merged
