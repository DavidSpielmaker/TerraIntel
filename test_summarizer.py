#!/usr/bin/env python3
"""Test the summarizer with sample text."""

from terraintel.summarizer import Summarizer

# Sample news article text
sample_text = """
The House of Representatives passed a major infrastructure bill today with bipartisan support.
The legislation includes $500 billion in funding for roads, bridges, and public transportation.
Republicans and Democrats worked together to craft the compromise after months of negotiations.
President Biden praised the bill as a historic investment in America's future.
The Senate is expected to vote on the measure next week.
Infrastructure advocates celebrated the passage as a long-awaited step forward.
The bill also includes provisions for broadband internet expansion in rural areas.
Construction projects could begin as early as next year if the Senate approves.
Labor unions expressed support for the job creation aspects of the legislation.
Some progressive lawmakers wanted more spending but ultimately voted yes.
"""

print("Testing Extractive Summarizer")
print("=" * 60)

summarizer = Summarizer(provider='extractive')

print("\n5-sentence summary:")
print("-" * 60)
summary = summarizer.summarize(sample_text, max_sentences=5)
print(summary)
print(f"\nLength: {len(summary)} characters")
print(f"Sentences: {summary.count('.')}")

print("\n\n3-sentence summary:")
print("-" * 60)
summary = summarizer.summarize(sample_text, max_sentences=3)
print(summary)
print(f"\nLength: {len(summary)} characters")
print(f"Sentences: {summary.count('.')}")
