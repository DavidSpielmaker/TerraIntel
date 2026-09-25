#!/usr/bin/env python3
"""Test OpenAI summarization."""

import os
from terraintel.summarizer import Summarizer

openai_key = "REMOVED"
if not openai_key:
    print("ERROR: OPENAI_API_KEY not found in .env")
    exit(1)

print(f"OpenAI key found: {openai_key[:10]}...")

# Sample article content
article_text = """
WASHINGTON - The House of Representatives passed a sweeping $500 billion infrastructure
bill on Tuesday with strong bipartisan support, marking a rare moment of unity in Congress.
The legislation, which includes funding for roads, bridges, public transportation, and
broadband internet expansion, passed by a vote of 312-117.

The bill comes after months of intense negotiations between Republicans and Democrats,
who struggled to find common ground on key provisions. President Biden, who has made
infrastructure a centerpiece of his domestic agenda, praised the passage as "a historic
investment in America's future" and promised to sign it immediately upon Senate approval.

The legislation allocates $110 billion for roads and bridges, $66 billion for passenger
and freight rail, and $65 billion for broadband internet expansion in rural and underserved
areas. It also includes $55 billion for water infrastructure improvements and $50 billion
for climate change resilience measures.

Labor unions celebrated the bill's passage, noting that it could create millions of
construction jobs over the next decade. "This is exactly what American workers need,"
said AFL-CIO President Liz Shuler. However, some progressive lawmakers expressed
disappointment that the final version scaled back provisions for renewable energy
and public housing.

The Senate is expected to take up the measure next week. If approved, construction
projects could begin as early as next year, with full implementation rolling out over
the following five years.
"""

print("\nTesting OpenAI Summarization (5 sentences):")
print("=" * 70)

summarizer = Summarizer(api_key=openai_key, provider='openai')

try:
    summary = summarizer.summarize(article_text, max_sentences=5)
    print(summary)
    print(f"\n✓ Success! Length: {len(summary)} characters")
except Exception as e:
    print(f"✗ Error: {e}")
