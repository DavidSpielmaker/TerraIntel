"""Setup script for TerraIntel."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="terraintel",
    version="0.1.0",
    author="TerraIntel",
    description="Global local news intelligence platform",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(),
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.8",
    install_requires=[
        "requests>=2.31.0",
        "click>=8.1.7",
        "rich>=13.7.0",
        "sqlalchemy>=2.0.23",
        "langdetect>=1.0.9",
        "deep-translator>=1.11.4",
        "python-dateutil>=2.8.2",
        "python-dotenv>=1.0.0",
        "newsapi-python>=0.2.7",
        # Entity tracking (Phase 1.1)
        "spacy>=3.7.0",
        "fuzzywuzzy>=0.18.0",
        "python-Levenshtein>=0.20.0",
        # Sentiment analysis (Phase 1.2)
        "vaderSentiment>=3.3.2",
        "textblob>=0.17.0",
        # Additional dependencies
        "geopy>=2.3.0",
        "newspaper4k>=0.9.0",
        "readability-lxml>=0.8.1",
        "lxml>=4.9.0",
        "nltk>=3.8.0",
        "tqdm>=4.65.0",
        # Web dashboard (Phase 2.3)
        "flask>=3.0.0",
    ],
    entry_points={
        "console_scripts": [
            "terraintel=terraintel.cli:cli",
        ],
    },
)
