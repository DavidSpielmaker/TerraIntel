# Bug Fix: Database Session Management

## Issue
When running `terraintel fetch`, users encountered cascading errors:
```
ERROR:root:Error processing article: This session is in 'prepared' state; no further SQL can be emitted within this transaction.
```

This error repeated dozens of times, preventing proper article processing.

## Root Cause
The issue occurred in the `ArticleProcessor` when post-processing newly inserted articles (translation, entity extraction, sentiment analysis, clustering). When an exception occurred in any of these steps, the database session would commit or query, but if that failed, the session entered a "prepared" state and couldn't be used for subsequent operations.

The cascading effect happened because:
1. First article fails during translation → session gets into bad state
2. All subsequent articles fail because session is unusable
3. 50+ articles all fail with the same error

## Files Fixed
- `terraintel/processor.py`

## Changes Made

### 1. Added session.rollback() in _auto_translate_articles()
**Line 390-393:**
```python
except Exception as e:
    # Rollback on error to keep session usable
    self.session.rollback()
    logging.debug(f"Failed to auto-translate article {article.id}: {e}")
```

### 2. Added session.rollback() in _extract_entities_from_articles()
**Line 252-256:**
```python
except Exception as e:
    # Rollback on error to keep session usable
    self.session.rollback()
    import logging
    logging.debug(f"Failed to extract entities from article {article.id}: {e}")
```

### 3. Added session.rollback() in _analyze_sentiment_for_articles()
**Line 288-292:**
```python
except Exception as e:
    # Rollback on error to keep session usable
    self.session.rollback()
    import logging
    logging.debug(f"Failed to analyze sentiment for article {article.id}: {e}")
```

### 4. Added session.rollback() in _cluster_new_articles()
**Line 328-332:**
```python
except Exception as e:
    # Rollback on error to keep session usable
    self.session.rollback()
    import logging
    logging.debug(f"Failed to cluster articles: {e}")
```

### 5. Installed missing dependencies
```bash
pip install 'openai>=1.0.0' 'anthropic>=0.8.0'
```

These were listed in requirements.txt but not actually installed, causing additional errors.

## Why This Fixes It
SQLAlchemy sessions have transaction states:
- **Active**: Can execute SQL
- **Prepared**: Transaction is being committed
- **Rolled back**: Transaction failed and was rolled back

When an error occurs during a commit or query, the session can get stuck in "prepared" state. Calling `session.rollback()` resets the session to a usable state, allowing subsequent operations to proceed even if one article fails.

## Testing
After the fix:
```bash
$ terraintel fetch --country us --source gdelt
✓ Stored 250 new articles (0 duplicates skipped)
✓ Fetch complete: 250 new articles, 0 duplicates
```

No more cascading errors!

## Impact
- ✅ Articles are now processed correctly even if some fail
- ✅ One failing article doesn't break processing for all others
- ✅ Session remains usable throughout the entire batch
- ✅ Error messages are logged but don't cascade

## Prevention
This pattern should be used whenever:
1. Processing items in a loop
2. Each item has its own database transaction
3. Failures should be isolated (one failure shouldn't affect others)

## Related
- Database session management best practices
- SQLAlchemy transaction states
- Error isolation in batch processing
