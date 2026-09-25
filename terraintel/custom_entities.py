"""Custom entity tracking system - user-defined search phrases."""

import json
from datetime import datetime
from typing import List, Dict, Optional
from sqlalchemy.orm import Session

from .database import DatabaseManager


class CustomEntity:
    """Represents a user-defined entity to track."""

    def __init__(self, db_path='terraintel.db'):
        self.db = DatabaseManager(db_path)

    def create_entity(self, name: str, search_phrases: List[str],
                     category: str = 'Custom', description: str = '') -> dict:
        """
        Create a new custom entity to track.

        Args:
            name: Display name for the entity
            search_phrases: List of phrases to search for (e.g., ["Donald Trump", "Trump", "DJT"])
            category: Category/type (e.g., "Person", "Organization", "Topic", "Custom")
            description: Optional description

        Returns:
            Dictionary with entity details
        """
        entity = {
            'id': self._generate_id(),
            'name': name,
            'search_phrases': search_phrases,
            'category': category,
            'description': description,
            'created_at': datetime.utcnow().isoformat(),
            'enabled': True
        }

        entities = self._load_entities()
        entities.append(entity)
        self._save_entities(entities)

        return entity

    def list_entities(self, enabled_only: bool = False) -> List[dict]:
        """Get all custom entities."""
        entities = self._load_entities()
        if enabled_only:
            entities = [e for e in entities if e.get('enabled', True)]
        return entities

    def get_entity(self, entity_id: str) -> Optional[dict]:
        """Get a specific entity by ID."""
        entities = self._load_entities()
        for entity in entities:
            if entity['id'] == entity_id:
                return entity
        return None

    def update_entity(self, entity_id: str, **kwargs) -> bool:
        """Update an entity's properties."""
        entities = self._load_entities()
        for entity in entities:
            if entity['id'] == entity_id:
                entity.update(kwargs)
                self._save_entities(entities)
                return True
        return False

    def delete_entity(self, entity_id: str) -> bool:
        """Delete a custom entity."""
        entities = self._load_entities()
        entities = [e for e in entities if e['id'] != entity_id]
        self._save_entities(entities)
        return True

    def toggle_entity(self, entity_id: str) -> bool:
        """Enable/disable an entity."""
        entities = self._load_entities()
        for entity in entities:
            if entity['id'] == entity_id:
                entity['enabled'] = not entity.get('enabled', True)
                self._save_entities(entities)
                return entity['enabled']
        return False

    def _load_entities(self) -> List[dict]:
        """Load entities from database or config file."""
        # For now, use a simple JSON file
        # TODO: Move to database table
        import os
        config_file = 'custom_entities.json'

        if os.path.exists(config_file):
            try:
                with open(config_file, 'r') as f:
                    return json.load(f)
            except:
                return []
        return []

    def _save_entities(self, entities: List[dict]):
        """Save entities to config file."""
        with open('custom_entities.json', 'w') as f:
            json.dump(entities, f, indent=2)

    def _generate_id(self) -> str:
        """Generate a unique ID for an entity."""
        import uuid
        return str(uuid.uuid4())[:8]
