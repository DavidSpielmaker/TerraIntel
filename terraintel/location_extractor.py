"""Location extraction and geocoding for regional drill-down."""

import re
from typing import Optional, Dict, Tuple
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
import time


class LocationExtractor:
    """Extracts and geocodes location information from articles."""

    # Major cities by country for faster matching
    CITY_PATTERNS = {
        'us': [
            'New York', 'Los Angeles', 'Chicago', 'Houston', 'Phoenix', 'Philadelphia',
            'San Antonio', 'San Diego', 'Dallas', 'San Jose', 'Austin', 'Jacksonville',
            'Fort Worth', 'Columbus', 'San Francisco', 'Charlotte', 'Indianapolis',
            'Seattle', 'Denver', 'Washington', 'Boston', 'Nashville', 'Detroit',
            'Portland', 'Las Vegas', 'Memphis', 'Louisville', 'Baltimore', 'Milwaukee',
            'Albuquerque', 'Tucson', 'Fresno', 'Sacramento', 'Kansas City', 'Atlanta',
            'Miami', 'Oakland', 'Tulsa', 'Minneapolis', 'Colorado Springs', 'Arlington',
            'Wichita', 'Raleigh', 'Omaha', 'Tampa', 'Orlando', 'Salt Lake City',
            'Pittsburgh', 'Cincinnati', 'Cleveland', 'St. Louis', 'New Orleans',
            'Honolulu', 'Anchorage', 'Richmond', 'Boise', 'Des Moines'
        ],
        'gb': [
            'London', 'Birmingham', 'Manchester', 'Glasgow', 'Liverpool', 'Edinburgh',
            'Leeds', 'Sheffield', 'Bristol', 'Newcastle', 'Belfast', 'Cardiff',
            'Nottingham', 'Leicester', 'Bradford', 'Southampton', 'Brighton'
        ],
        'de': [
            'Berlin', 'Hamburg', 'Munich', 'Cologne', 'Frankfurt', 'Stuttgart',
            'Düsseldorf', 'Dortmund', 'Essen', 'Leipzig', 'Bremen', 'Dresden',
            'Hanover', 'Nuremberg', 'Duisburg', 'Bochum', 'Wuppertal', 'Bonn'
        ],
        'fr': [
            'Paris', 'Marseille', 'Lyon', 'Toulouse', 'Nice', 'Nantes', 'Strasbourg',
            'Montpellier', 'Bordeaux', 'Lille', 'Rennes', 'Reims', 'Le Havre',
            'Saint-Étienne', 'Toulon', 'Grenoble', 'Dijon', 'Angers'
        ],
        'jp': [
            'Tokyo', 'Yokohama', 'Osaka', 'Nagoya', 'Sapporo', 'Fukuoka', 'Kobe',
            'Kyoto', 'Kawasaki', 'Saitama', 'Hiroshima', 'Sendai', 'Chiba',
            'Kitakyushu', 'Sakai', 'Niigata', 'Hamamatsu', 'Shizuoka'
        ],
        'cn': [
            'Beijing', 'Shanghai', 'Guangzhou', 'Shenzhen', 'Chengdu', 'Chongqing',
            'Tianjin', 'Wuhan', 'Hangzhou', 'Nanjing', "Xi'an", 'Shenyang',
            'Harbin', 'Changchun', 'Dalian', 'Qingdao', 'Jinan', 'Zhengzhou'
        ],
        'in': [
            'Mumbai', 'Delhi', 'Bangalore', 'Hyderabad', 'Ahmedabad', 'Chennai',
            'Kolkata', 'Pune', 'Jaipur', 'Surat', 'Lucknow', 'Kanpur', 'Nagpur',
            'Indore', 'Thane', 'Bhopal', 'Visakhapatnam', 'Patna'
        ],
        'ca': [
            'Toronto', 'Montreal', 'Vancouver', 'Calgary', 'Edmonton', 'Ottawa',
            'Winnipeg', 'Quebec City', 'Hamilton', 'Kitchener', 'London', 'Victoria',
            'Halifax', 'Oshawa', 'Windsor', 'Saskatoon', 'Regina'
        ],
        'au': [
            'Sydney', 'Melbourne', 'Brisbane', 'Perth', 'Adelaide', 'Gold Coast',
            'Newcastle', 'Canberra', 'Sunshine Coast', 'Wollongong', 'Hobart',
            'Geelong', 'Townsville', 'Cairns', 'Darwin', 'Toowoomba'
        ],
        'br': [
            'São Paulo', 'Rio de Janeiro', 'Brasília', 'Salvador', 'Fortaleza',
            'Belo Horizonte', 'Manaus', 'Curitiba', 'Recife', 'Goiânia',
            'Porto Alegre', 'Belém', 'Guarulhos', 'Campinas', 'São Luís'
        ],
        'mx': [
            'Mexico City', 'Guadalajara', 'Monterrey', 'Puebla', 'Tijuana',
            'León', 'Juárez', 'Zapopan', 'Mérida', 'San Luis Potosí',
            'Aguascalientes', 'Hermosillo', 'Saltillo', 'Mexicali', 'Culiacán'
        ]
    }

    # US State abbreviations and full names
    US_STATES = {
        'Alabama': 'AL', 'Alaska': 'AK', 'Arizona': 'AZ', 'Arkansas': 'AR',
        'California': 'CA', 'Colorado': 'CO', 'Connecticut': 'CT', 'Delaware': 'DE',
        'Florida': 'FL', 'Georgia': 'GA', 'Hawaii': 'HI', 'Idaho': 'ID',
        'Illinois': 'IL', 'Indiana': 'IN', 'Iowa': 'IA', 'Kansas': 'KS',
        'Kentucky': 'KY', 'Louisiana': 'LA', 'Maine': 'ME', 'Maryland': 'MD',
        'Massachusetts': 'MA', 'Michigan': 'MI', 'Minnesota': 'MN', 'Mississippi': 'MS',
        'Missouri': 'MO', 'Montana': 'MT', 'Nebraska': 'NE', 'Nevada': 'NV',
        'New Hampshire': 'NH', 'New Jersey': 'NJ', 'New Mexico': 'NM', 'New York': 'NY',
        'North Carolina': 'NC', 'North Dakota': 'ND', 'Ohio': 'OH', 'Oklahoma': 'OK',
        'Oregon': 'OR', 'Pennsylvania': 'PA', 'Rhode Island': 'RI', 'South Carolina': 'SC',
        'South Dakota': 'SD', 'Tennessee': 'TN', 'Texas': 'TX', 'Utah': 'UT',
        'Vermont': 'VT', 'Virginia': 'VA', 'Washington': 'WA', 'West Virginia': 'WV',
        'Wisconsin': 'WI', 'Wyoming': 'WY'
    }

    def __init__(self):
        """Initialize location extractor."""
        self.geolocator = Nominatim(user_agent="terraintel/1.0")
        self._cache = {}

    def extract_location(
        self,
        title: str = '',
        description: str = '',
        content: str = '',
        country: Optional[str] = None
    ) -> Dict[str, Optional[str]]:
        """
        Extract city and state/region from article text.

        Args:
            title: Article title
            description: Article description
            content: Article content
            country: Known country code

        Returns:
            Dictionary with 'city' and 'state' keys
        """
        # Combine text with title weighted higher
        title_text = title or ''
        desc_text = description or ''
        content_text = (content or '')[:1000]
        combined_text = f"{title_text} {title_text} {desc_text} {content_text}"

        city = None
        state = None

        # Try to find city from known patterns first
        if country and country.lower() in self.CITY_PATTERNS:
            city = self._find_city_in_text(combined_text, country.lower())

        # For US, try to find state
        if country and country.lower() == 'us':
            state = self._find_us_state_in_text(combined_text)

        # If we found a city but no state (US), try to geocode
        if city and country and country.lower() == 'us' and not state:
            geocoded_state = self._geocode_city_to_state(city, 'us')
            if geocoded_state:
                state = geocoded_state

        return {
            'city': city,
            'state': state
        }

    def _find_city_in_text(self, text: str, country: str) -> Optional[str]:
        """
        Find city name in text using pattern matching.

        Args:
            text: Text to search
            country: Country code

        Returns:
            City name if found
        """
        cities = self.CITY_PATTERNS.get(country, [])

        # Sort by length (descending) to match longer names first
        cities_sorted = sorted(cities, key=len, reverse=True)

        for city in cities_sorted:
            # Use word boundaries to avoid partial matches
            pattern = r'\b' + re.escape(city) + r'\b'
            if re.search(pattern, text, re.IGNORECASE):
                return city

        return None

    def _find_us_state_in_text(self, text: str) -> Optional[str]:
        """
        Find US state in text.

        Args:
            text: Text to search

        Returns:
            State abbreviation if found
        """
        # Try full state names first
        for state_name, abbrev in self.US_STATES.items():
            pattern = r'\b' + re.escape(state_name) + r'\b'
            if re.search(pattern, text, re.IGNORECASE):
                return abbrev

        # Try state abbreviations
        for state_name, abbrev in self.US_STATES.items():
            # Match abbreviation with word boundaries or comma
            pattern = r'\b' + re.escape(abbrev) + r'\b'
            if re.search(pattern, text):
                return abbrev

        return None

    def _geocode_city_to_state(self, city: str, country: str) -> Optional[str]:
        """
        Use geocoding to get state from city name.

        Args:
            city: City name
            country: Country code

        Returns:
            State abbreviation (for US) or region name
        """
        cache_key = f"{city}_{country}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        try:
            # Build location query
            if country == 'us':
                location_query = f"{city}, United States"
            else:
                location_query = f"{city}, {country.upper()}"

            # Reduced delay - use 0.2 seconds instead of 1 second
            # Nominatim allows max 1 req/sec, but with caching we hit it less often
            time.sleep(0.2)

            location = self.geolocator.geocode(location_query, timeout=5)

            if location:
                address = location.raw.get('address', {})

                # For US, try to get state
                if country == 'us':
                    state = address.get('state')
                    if state:
                        # Convert to abbreviation
                        state_abbrev = self.US_STATES.get(state, state)
                        self._cache[cache_key] = state_abbrev
                        return state_abbrev
                else:
                    # For other countries, return region/state
                    region = address.get('state') or address.get('region')
                    if region:
                        self._cache[cache_key] = region
                        return region

        except (GeocoderTimedOut, GeocoderServiceError):
            pass
        except Exception as e:
            # Silently cache failures to avoid repeated attempts
            self._cache[cache_key] = None

        return None

    def reverse_geocode(
        self,
        latitude: float,
        longitude: float
    ) -> Dict[str, Optional[str]]:
        """
        Get city and state from coordinates.

        Args:
            latitude: Latitude
            longitude: Longitude

        Returns:
            Dictionary with 'city', 'state', and 'country' keys
        """
        cache_key = f"{latitude:.4f}_{longitude:.4f}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        try:
            # Rate limiting
            time.sleep(1)

            location = self.geolocator.reverse(
                f"{latitude}, {longitude}",
                timeout=5,
                language='en'
            )

            if location:
                address = location.raw.get('address', {})

                result = {
                    'city': (
                        address.get('city') or
                        address.get('town') or
                        address.get('village') or
                        address.get('municipality')
                    ),
                    'state': address.get('state') or address.get('region'),
                    'country': address.get('country_code', '').lower()
                }

                # Convert US state to abbreviation
                if result['country'] == 'us' and result['state']:
                    result['state'] = self.US_STATES.get(result['state'], result['state'])

                self._cache[cache_key] = result
                return result

        except (GeocoderTimedOut, GeocoderServiceError):
            pass
        except Exception as e:
            print(f"Reverse geocoding error: {e}")

        return {'city': None, 'state': None, 'country': None}
