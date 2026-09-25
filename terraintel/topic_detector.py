"""Topic detection for articles based on content analysis."""

import re
from typing import List, Set, Dict
from collections import defaultdict


class TopicDetector:
    """Detects topics in articles using keyword-based analysis."""

    # Comprehensive keyword sets for each topic
    TOPIC_KEYWORDS = {
        'politics': {
            'government', 'parliament', 'congress', 'senate', 'election', 'vote', 'voting',
            'politician', 'politics', 'political', 'president', 'prime minister', 'minister',
            'democracy', 'republican', 'democrat', 'conservative', 'liberal', 'party',
            'legislation', 'law', 'policy', 'campaign', 'ballot', 'referendum', 'diplomacy',
            'diplomatic', 'treaty', 'sanctions', 'embassy', 'ambassador', 'regime',
            'administration', 'cabinet', 'governor', 'mayor', 'senator', 'representative',
            'legislative', 'executive', 'judicial', 'constitution', 'amendment', 'veto',
            'impeachment', 'corruption', 'lobby', 'lobbyist', 'caucus', 'bipartisan',
            'constituency', 'voter', 'electoral', 'poll', 'polling', 'coalition',
            # International politics & diplomacy
            'peace talks', 'peace deal', 'negotiation', 'mediator', 'ceasefire agreement',
            'diplomatic relations', 'foreign minister', 'state department', 'bilateral talks'
        },

        'defense': {
            'military', 'army', 'navy', 'air force', 'marines', 'troops', 'soldiers',
            'defense', 'defence', 'pentagon', 'nato', 'warfare', 'combat', 'battle',
            'weapon', 'weapons', 'missile', 'nuclear', 'aircraft carrier', 'fighter jet',
            'submarine', 'tank', 'artillery', 'ammunition', 'armament', 'veterans',
            'deployment', 'operation', 'strategic', 'tactical', 'commander', 'general',
            'admiral', 'colonel', 'sergeant', 'battalion', 'regiment', 'brigade',
            'peacekeeping', 'coalition', 'invasion', 'occupation', 'airstrikes',
            'drone strike', 'counterterrorism', 'insurgency', 'militia', 'mercenary',
            'defense budget', 'arms deal', 'military aid', 'joint exercises', 'war games',
            'readiness', 'deterrence', 'surveillance', 'reconnaissance', 'intelligence'
        },

        'security': {
            'security', 'terrorism', 'terrorist', 'attack', 'threat', 'cybersecurity',
            'cyber attack', 'hacking', 'hacker', 'breach', 'surveillance', 'intelligence',
            'spy', 'espionage', 'cia', 'fbi', 'homeland security', 'border security',
            'national security', 'counterterrorism', 'extremist', 'extremism', 'radicalization',
            'isis', 'al qaeda', 'militant', 'insurgent', 'bomb', 'bombing', 'explosion',
            'shooting', 'gunman', 'hostage', 'kidnapping', 'assassination', 'plot',
            'conspiracy', 'investigation', 'raid', 'arrest', 'wanted', 'fugitive',
            'manhunt', 'lockdown', 'evacuation', 'alert', 'warning', 'threat level',
            'vulnerability', 'exploit', 'malware', 'ransomware', 'phishing', 'data breach',
            'encryption', 'firewall', 'antivirus', 'intrusion', 'backdoor', 'zero-day',
            'critical infrastructure', 'scada', 'protection', 'countermeasure',
            # Regional conflicts & groups
            'hamas', 'hezbollah', 'conflict', 'gaza', 'west bank', 'palestinian',
            'war', 'ceasefire', 'hostages', 'casualties', 'humanitarian crisis'
        },

        'energy': {
            'energy', 'oil', 'gas', 'petroleum', 'natural gas', 'coal', 'renewable',
            'solar', 'wind', 'hydroelectric', 'nuclear energy', 'power plant', 'refinery',
            'pipeline', 'fossil fuel', 'electricity', 'grid', 'power grid', 'blackout',
            'opec', 'crude', 'barrel', 'drilling', 'fracking', 'shale', 'offshore',
            'geothermal', 'biomass', 'biofuel', 'ethanol', 'hydrogen', 'fuel cell',
            'battery', 'energy storage', 'solar panel', 'wind turbine', 'dam',
            'reactor', 'uranium', 'enrichment', 'kwh', 'megawatt', 'gigawatt',
            'carbon', 'emissions', 'clean energy', 'green energy', 'sustainability',
            'energy independence', 'energy security', 'gas prices', 'fuel prices',
            'energy crisis', 'power outage', 'brownout', 'transmission', 'distribution',
            'utility', 'electricity market', 'capacity', 'generation', 'consumption'
        },

        'economics': {
            'economy', 'economic', 'economics', 'gdp', 'inflation', 'recession',
            'market', 'stock', 'stocks', 'bond', 'bonds', 'trade', 'trading',
            'finance', 'financial', 'bank', 'banking', 'central bank', 'federal reserve',
            'interest rate', 'monetary', 'fiscal', 'budget', 'deficit', 'surplus',
            'debt', 'credit', 'loan', 'mortgage', 'investment', 'investor', 'currency',
            'dollar', 'euro', 'yuan', 'exchange rate', 'forex', 'commodity', 'futures',
            'derivative', 'hedge fund', 'mutual fund', 'portfolio', 'asset', 'liability',
            'equity', 'dividend', 'earnings', 'revenue', 'profit', 'loss', 'bankruptcy',
            'merger', 'acquisition', 'ipo', 'nasdaq', 'dow jones', 's&p 500', 'ftse',
            'bull market', 'bear market', 'correction', 'crash', 'volatility',
            'unemployment', 'employment', 'jobs', 'labor', 'wage', 'salary', 'income',
            'tariff', 'sanctions', 'embargo', 'subsidy', 'tax', 'taxation', 'regulation',
            'deregulation', 'privatization', 'nationalization', 'stimulus', 'bailout'
        },

        'business': {
            'business', 'company', 'corporation', 'corporate', 'ceo', 'cfo', 'executive',
            'startup', 'entrepreneur', 'venture capital', 'funding', 'valuation',
            'industry', 'retail', 'wholesale', 'manufacturing', 'production', 'supply chain',
            'logistics', 'distribution', 'franchise', 'brand', 'marketing', 'advertising',
            'sales', 'revenue', 'profit margin', 'quarterly', 'annual report', 'earnings',
            'shareholder', 'stakeholder', 'board of directors', 'management', 'strategy',
            'restructuring', 'layoff', 'hiring', 'expansion', 'growth', 'market share',
            'competition', 'competitor', 'monopoly', 'antitrust', 'merger', 'acquisition',
            'partnership', 'joint venture', 'subsidiary', 'conglomerate', 'multinational',
            'small business', 'sme', 'enterprise', 'contract', 'deal', 'negotiation',
            'innovation', 'disrupt', 'disruption', 'efficiency', 'productivity',
            'outsourcing', 'offshoring', 'automation', 'digital transformation'
        },

        'technology': {
            'technology', 'tech', 'digital', 'software', 'hardware', 'computer',
            'internet', 'web', 'online', 'app', 'application', 'mobile', 'smartphone',
            'tablet', 'laptop', 'device', 'gadget', 'ai', 'artificial intelligence',
            'machine learning', 'deep learning', 'neural network', 'algorithm',
            'data', 'big data', 'analytics', 'cloud', 'cloud computing', 'saas',
            'platform', 'database', 'server', 'network', 'bandwidth', 'broadband',
            '5g', '4g', 'wireless', 'wifi', 'bluetooth', 'iot', 'internet of things',
            'smart home', 'wearable', 'virtual reality', 'vr', 'augmented reality', 'ar',
            'blockchain', 'cryptocurrency', 'bitcoin', 'ethereum', 'nft', 'metaverse',
            'quantum', 'quantum computing', 'semiconductor', 'chip', 'processor',
            'silicon valley', 'tech giant', 'startup', 'unicorn', 'innovation',
            'coding', 'programming', 'developer', 'engineer', 'hacker', 'open source',
            'automation', 'robotics', 'robot', 'drone', 'autonomous', 'self-driving'
        },

        'health': {
            'health', 'healthcare', 'medical', 'medicine', 'hospital', 'clinic',
            'doctor', 'physician', 'nurse', 'patient', 'disease', 'illness', 'syndrome',
            'virus', 'bacteria', 'infection', 'epidemic', 'pandemic', 'outbreak',
            'vaccine', 'vaccination', 'immunization', 'treatment', 'therapy', 'cure',
            'drug', 'medication', 'pharmaceutical', 'prescription', 'diagnosis',
            'symptom', 'surgery', 'operation', 'transplant', 'cancer', 'tumor',
            'diabetes', 'heart disease', 'stroke', 'mental health', 'depression',
            'anxiety', 'alzheimer', 'dementia', 'autism', 'chronic', 'acute',
            'emergency', 'trauma', 'injury', 'fracture', 'wound', 'recovery',
            'rehabilitation', 'physical therapy', 'clinical trial', 'research',
            'fda', 'who', 'world health organization', 'cdc', 'public health',
            'hygiene', 'sanitation', 'nutrition', 'diet', 'obesity', 'fitness',
            'wellness', 'preventive', 'screening', 'test', 'lab', 'radiology'
        },

        'environment': {
            'environment', 'environmental', 'climate', 'climate change', 'global warming',
            'greenhouse gas', 'carbon dioxide', 'co2', 'emissions', 'pollution',
            'air quality', 'water quality', 'contamination', 'toxic', 'hazardous',
            'waste', 'recycling', 'landfill', 'conservation', 'preservation',
            'biodiversity', 'ecosystem', 'habitat', 'species', 'endangered',
            'extinction', 'wildlife', 'forest', 'deforestation', 'reforestation',
            'ocean', 'marine', 'coral reef', 'glacier', 'ice cap', 'sea level',
            'drought', 'flood', 'wildfire', 'hurricane', 'typhoon', 'cyclone',
            'natural disaster', 'extreme weather', 'sustainability', 'sustainable',
            'renewable', 'green', 'eco-friendly', 'carbon footprint', 'net zero',
            'paris agreement', 'cop', 'epa', 'environmental protection',
            # Natural disasters & geological events
            'landslide', 'landslip', 'mudslide', 'avalanche', 'rockslide',
            'earthquake', 'tremor', 'aftershock', 'tsunami', 'tidal wave',
            'tornado', 'twister', 'monsoon', 'storm surge', 'flash flood',
            'blizzard', 'heat wave', 'cold snap', 'volcanic eruption'
        },

        'science': {
            'science', 'scientific', 'research', 'study', 'experiment', 'laboratory',
            'scientist', 'researcher', 'discovery', 'breakthrough', 'innovation',
            'physics', 'chemistry', 'biology', 'astronomy', 'astrophysics', 'cosmology',
            'quantum', 'particle', 'atom', 'molecule', 'dna', 'rna', 'gene', 'genetic',
            'genome', 'crispr', 'evolution', 'fossil', 'archaeology', 'paleontology',
            'geology', 'seismic', 'volcano', 'earthquake', 'meteorology', 'weather',
            'nasa', 'space', 'spacecraft', 'satellite', 'rocket', 'launch', 'orbit',
            'mars', 'moon', 'planet', 'star', 'galaxy', 'universe', 'telescope',
            'observatory', 'expedition', 'mission', 'probe', 'rover', 'astronaut',
            'international space station', 'iss', 'theory', 'hypothesis', 'peer review',
            'journal', 'publication', 'nobel prize', 'funding', 'grant'
        },

        'sports': {
            'sports', 'sport', 'athlete', 'player', 'team', 'coach', 'game', 'match',
            'tournament', 'championship', 'league', 'season', 'playoff', 'final',
            'football', 'soccer', 'basketball', 'baseball', 'hockey', 'tennis',
            'golf', 'boxing', 'mma', 'wrestling', 'swimming', 'track', 'athletics',
            'cycling', 'racing', 'formula 1', 'nascar', 'olympics', 'olympic',
            'world cup', 'super bowl', 'nfl', 'nba', 'mlb', 'nhl', 'fifa', 'uefa',
            'premier league', 'champions league', 'stadium', 'arena', 'field',
            'court', 'pitch', 'score', 'goal', 'touchdown', 'home run', 'knockout',
            'win', 'loss', 'victory', 'defeat', 'champion', 'trophy', 'medal',
            'record', 'training', 'fitness', 'injury', 'comeback', 'retirement',
            'draft', 'trade', 'contract', 'signing', 'transfer', 'fan', 'spectator'
        },

        'entertainment': {
            'entertainment', 'movie', 'film', 'cinema', 'actor', 'actress', 'director',
            'producer', 'hollywood', 'box office', 'premiere', 'screening', 'festival',
            'oscar', 'emmy', 'grammy', 'award', 'nomination', 'music', 'song', 'album',
            'singer', 'band', 'concert', 'tour', 'performance', 'stage', 'theater',
            'theatre', 'play', 'musical', 'broadway', 'television', 'tv', 'show',
            'series', 'episode', 'season', 'streaming', 'netflix', 'disney', 'hbo',
            'celebrity', 'star', 'fame', 'red carpet', 'paparazzi', 'gossip',
            'video game', 'gaming', 'gamer', 'console', 'playstation', 'xbox',
            'nintendo', 'esports', 'streaming', 'twitch', 'youtube', 'influencer',
            'social media', 'instagram', 'tiktok', 'viral', 'trending', 'meme'
        },

        'law': {
            'law', 'legal', 'court', 'judge', 'justice', 'lawyer', 'attorney',
            'trial', 'case', 'lawsuit', 'litigation', 'supreme court',
            'federal court', 'district court', 'circuit court', 'jury', 'witness',
            'testimony', 'evidence', 'plaintiff', 'defendant',
            'verdict', 'appeal', 'acquittal',
            'civil', 'contract', 'tort', 'negligence', 'liability', 'damages',
            'settlement', 'arbitration', 'mediation', 'regulation', 'compliance',
            'statute', 'ordinance', 'code', 'precedent', 'ruling', 'injunction',
            'subpoena', 'deposition', 'affidavit', 'motion', 'brief', 'hearing',
            'immigration', 'asylum', 'deportation', 'visa', 'citizenship',
            'intellectual property', 'patent', 'trademark', 'copyright',
            'constitutional', 'civil rights', 'human rights', 'discrimination'
        },

        'crime': {
            'crime', 'criminal', 'felony', 'misdemeanor', 'arrest', 'arrested', 'charge', 'charged',
            'indictment', 'bail', 'parole', 'probation', 'prison', 'jail', 'incarceration',
            'prosecution', 'prosecutor', 'defense attorney', 'accused', 'suspect',
            'sentence', 'sentenced', 'conviction', 'convicted', 'guilty', 'plea deal',
            'murder', 'homicide', 'killing',  # Removed 'killed', 'fatal', 'deadly' (too generic)
            'assault', 'battery', 'stabbing', 'stabbed', 'shooting', 'shot', 'gunshot',
            'robbery', 'burglary', 'theft', 'stolen', 'larceny', 'shoplifting',
            'fraud', 'embezzlement', 'money laundering', 'bribery', 'extortion',
            'drug', 'drugs', 'narcotics', 'trafficking', 'cartel', 'dealer',
            'gang', 'gangster', 'organized crime', 'mafia', 'mob',
            'rape', 'sexual assault', 'abuse', 'domestic violence', 'child abuse',
            'kidnapping', 'abduction', 'missing person', 'amber alert',
            'arson', 'vandalism', 'trespassing', 'breaking and entering',
            'dui', 'dwi', 'drunk driving', 'reckless driving', 'hit and run',
            'warrant', 'wanted', 'fugitive', 'manhunt', 'chase', 'pursuit',
            'police', 'officer', 'detective', 'investigation', 'investigator',
            'sheriff', 'deputy', 'law enforcement', 'cops', 'patrol',
            'crime scene', 'forensic', 'evidence', 'fingerprint',
            'victim', 'perpetrator', 'offender', 'inmate', 'prisoner',
            'pardon', 'commutation', 'death penalty', 'execution', 'life sentence',
            # Criminal intent indicators
            'attack', 'targeted', 'intentional', 'premeditated', 'motive'
        }
    }

    def __init__(self, min_score: float = 0.15, max_topics: int = 3):
        """
        Initialize topic detector.

        Args:
            min_score: Minimum relevance score (0-1) for a topic to be assigned
            max_topics: Maximum number of topics to assign per article
        """
        self.min_score = min_score
        self.max_topics = max_topics

        # Pre-compile regex patterns for efficiency
        self._compiled_patterns = {}
        for topic, keywords in self.TOPIC_KEYWORDS.items():
            # Create word boundary patterns for each keyword
            patterns = [re.compile(r'\b' + re.escape(kw) + r'\b', re.IGNORECASE)
                       for kw in keywords]
            self._compiled_patterns[topic] = patterns

    def detect_topics(
        self,
        title: str = '',
        description: str = '',
        content: str = ''
    ) -> List[str]:
        """
        Detect topics in article based on title, description, and content.

        Args:
            title: Article title
            description: Article description/summary
            content: Full article content

        Returns:
            List of detected topics, ordered by relevance
        """
        # Combine all text, with title weighted more heavily
        # Title gets 3x weight, description 2x weight, content 1x weight
        text_segments = {
            'title': (title or '', 3),
            'description': (description or '', 2),
            'content': (content or '', 1)
        }

        # Score each topic
        topic_scores = defaultdict(float)

        for topic, patterns in self._compiled_patterns.items():
            total_matches = 0
            total_weight = 0

            for segment_name, (text, weight) in text_segments.items():
                if not text:
                    continue

                # Count keyword matches
                matches = sum(1 for pattern in patterns if pattern.search(text))
                total_matches += matches * weight
                total_weight += weight

            # Normalize score by text weight
            if total_weight > 0:
                topic_scores[topic] = total_matches / (total_weight * 3)  # 3 is max possible matches per segment

        # Filter by minimum score and sort by relevance
        relevant_topics = [
            (topic, score) for topic, score in topic_scores.items()
            if score >= self.min_score
        ]
        relevant_topics.sort(key=lambda x: x[1], reverse=True)

        # Apply topic exclusion rules
        # If crime is a primary topic, exclude health (hospital visits in crime stories aren't health news)
        topic_list = [topic for topic, score in relevant_topics[:self.max_topics]]

        if 'crime' in topic_list and 'health' in topic_list:
            # Remove health tag from crime articles
            topic_list = [t for t in topic_list if t != 'health']

        return topic_list

    def get_primary_topic(
        self,
        title: str = '',
        description: str = '',
        content: str = ''
    ) -> str:
        """
        Get the primary (most relevant) topic for an article.

        Args:
            title: Article title
            description: Article description/summary
            content: Full article content

        Returns:
            Primary topic or 'general' if no specific topic detected
        """
        topics = self.detect_topics(title, description, content)
        return topics[0] if topics else 'general'

    @classmethod
    def get_available_topics(cls) -> List[str]:
        """Get list of all available topics."""
        return sorted(cls.TOPIC_KEYWORDS.keys())
