import re
import uuid
import os
import json
from typing import List, Dict, Any, Tuple, Optional
from difflib import SequenceMatcher

import requests
import boto3
from aws_lambda_powertools import Logger

logger = Logger()

class MatchedCandidate:
    """Data structure for product matching candidates"""
    def __init__(self, product_id: str, name: str, brand: str, category: str, 
                 size: Optional[str], confidence: float, source: str = "usda"):
        self.product_id = product_id
        self.name = name
        self.brand = brand
        self.category = category
        self.size = size
        self.confidence = confidence
        self.source = source
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "brand": self.brand,
            "category": self.category,
            "size": self.size,
            "confidence": self.confidence,
            "source": self.source
        }

class ProductMatcher:
    def __init__(self):
        # USDA FoodData Central API configuration
        self.usda_api_key = self._get_usda_api_key()
        self.usda_base_url = "https://api.nal.usda.gov/fdc/v1"
        
        # Mock product database for fallback
        self.mock_products = self._initialize_mock_products()
        
    def _initialize_mock_products(self) -> List[Dict[str, Any]]:
        """Initialize mock product database for POC"""
        return [
            {
                "product_id": "lacroix-lime-12pk",
                "name": "La Croix Lime Sparkling Water",
                "brand": "La Croix",
                "category": "beverages",
                "subcategory": "sparkling_water",
                "size": "12 pack",
                "keywords": ["lacroix", "la croix", "lime", "sparkling", "water", "seltzer"],
                "barcode": "012000638046"
            },
            {
                "product_id": "lacroix-lime-single",
                "name": "La Croix Lime Sparkling Water Can",
                "brand": "La Croix",
                "category": "beverages",
                "subcategory": "sparkling_water", 
                "size": "12 fl oz",
                "keywords": ["lacroix", "la croix", "lime", "sparkling", "water", "can"],
                "barcode": "012000638047"
            },
            {
                "product_id": "organic-milk-1gal",
                "name": "Organic Whole Milk",
                "brand": "Horizon Organic",
                "category": "dairy",
                "subcategory": "milk",
                "size": "1 gallon",
                "keywords": ["organic", "milk", "whole", "gallon", "horizon"],
                "barcode": "074270010842"
            },
            {
                "product_id": "sourdough-bread",
                "name": "Artisan Sourdough Bread",
                "brand": "Boudin",
                "category": "bakery",
                "subcategory": "bread",
                "size": "1 loaf",
                "keywords": ["sourdough", "bread", "artisan", "boudin", "loaf"],
                "barcode": "041224717251"
            },
            {
                "product_id": "free-range-eggs",
                "name": "Free Range Large Eggs",
                "brand": "Pete and Gerry's",
                "category": "dairy",
                "subcategory": "eggs",
                "size": "dozen",
                "keywords": ["eggs", "free range", "large", "dozen", "pete", "gerry"],
                "barcode": "856262002008"
            },
            {
                "product_id": "honeycrisp-apples",
                "name": "Honeycrisp Apples",
                "brand": "Organic",
                "category": "produce",
                "subcategory": "fruit",
                "size": "3 lb bag",
                "keywords": ["apple", "honeycrisp", "honey crisp", "organic", "fruit"],
                "barcode": "4135"  # PLU code
            }
        ]
    
    def find_product_candidates(self, detected_text: str, max_candidates: int = 3) -> List[MatchedCandidate]:
        """
        Find product candidates using USDA FoodData Central API
        
        Args:
            detected_text: Raw text from vision service
            max_candidates: Maximum number of candidates to return
            
        Returns:
            List of MatchedCandidate objects
        """
        try:
            logger.info(f"Searching USDA API for: {detected_text}")
            
            # First try USDA API
            if self.usda_api_key:
                candidates = self._search_usda_api(detected_text, max_candidates)
                if candidates:
                    logger.info(f"Found {len(candidates)} candidates from USDA API")
                    return candidates
            
            # Fallback to mock data
            logger.info("Falling back to mock product data")
            return self._search_mock_products(detected_text, max_candidates)
            
        except Exception as e:
            logger.error(f"Error in find_product_candidates: {str(e)}")
            # Always return something, even if it's empty
            return []

    def find_candidates(self, detected_text: str, max_candidates: int = 3) -> List[Dict[str, Any]]:
        """
        Find product candidates that match the detected text
        
        Args:
            detected_text: Raw text from vision service
            max_candidates: Maximum number of candidates to return
            
        Returns:
            List of product candidates with confidence scores
        """
        candidates = []
        
        # Clean and normalize the detected text
        normalized_text = self._normalize_text(detected_text)
        
        # Score each product against the detected text
        for product in self.mock_products:
            score = self._calculate_match_score(normalized_text, product)
            
            if score > 0.3:  # Minimum threshold for consideration
                candidate = {
                    "product_id": product["product_id"],
                    "name": product["name"],
                    "brand": product["brand"],
                    "category": product["category"],
                    "size": product["size"],
                    "confidence": round(score, 3),
                    "match_reasons": self._get_match_reasons(normalized_text, product)
                }
                candidates.append(candidate)
        
        # Sort by confidence and return top candidates
        candidates.sort(key=lambda x: x["confidence"], reverse=True)
        return candidates[:max_candidates]
    
    def _normalize_text(self, text: str) -> str:
        """Normalize text for better matching"""
        # Convert to lowercase
        text = text.lower()
        
        # Remove common punctuation
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Handle common abbreviations and variations
        replacements = {
            'lacroix': 'la croix',
            'gal': 'gallon',
            'lb': 'pound',
            'oz': 'ounce',
            'pk': 'pack',
            'doz': 'dozen'
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Remove extra whitespace
        text = ' '.join(text.split())
        
        return text
    
    def _calculate_match_score(self, normalized_text: str, product: Dict[str, Any]) -> float:
        """
        Calculate how well a product matches the detected text
        """
        scores = []
        
        # Direct text similarity with product name
        name_similarity = SequenceMatcher(None, normalized_text, product["name"].lower()).ratio()
        scores.append(name_similarity * 0.4)
        
        # Keyword matching
        keyword_score = self._calculate_keyword_score(normalized_text, product["keywords"])
        scores.append(keyword_score * 0.3)
        
        # Brand matching
        if product["brand"].lower() in normalized_text:
            scores.append(0.2)
        
        # Category/subcategory matching
        if product["category"].lower() in normalized_text or product["subcategory"].lower() in normalized_text:
            scores.append(0.1)
        
        return sum(scores)
    
    def _calculate_keyword_score(self, text: str, keywords: List[str]) -> float:
        """Calculate score based on keyword matches"""
        if not keywords:
            return 0.0
        
        matches = 0
        for keyword in keywords:
            if keyword.lower() in text:
                matches += 1
        
        return matches / len(keywords)
    
    def _get_match_reasons(self, normalized_text: str, product: Dict[str, Any]) -> List[str]:
        """Get human-readable reasons why this product matched"""
        reasons = []
        
        # Check for brand match
        if product["brand"].lower() in normalized_text:
            reasons.append(f"Brand match: {product['brand']}")
        
        # Check for keyword matches
        matched_keywords = [kw for kw in product["keywords"] if kw.lower() in normalized_text]
        if matched_keywords:
            reasons.append(f"Keywords: {', '.join(matched_keywords[:3])}")
        
        # Check for category match
        if product["category"].lower() in normalized_text:
            reasons.append(f"Category: {product['category']}")
        
        return reasons
    
    def get_product_by_id(self, product_id: str) -> Dict[str, Any]:
        """Get a specific product by ID"""
        for product in self.mock_products:
            if product["product_id"] == product_id:
                return product
        return None
    
    def search_products(self, query: str, category: str = None) -> List[Dict[str, Any]]:
        """Search products by query and optional category filter"""
        results = []
        normalized_query = self._normalize_text(query)
        
        for product in self.mock_products:
            if category and product["category"] != category:
                continue
            
            score = self._calculate_match_score(normalized_query, product)
            if score > 0.1:
                product_copy = product.copy()
                product_copy["relevance_score"] = score
                results.append(product_copy)
        
        results.sort(key=lambda x: x["relevance_score"], reverse=True)
        return results
    
    def _get_usda_api_key(self) -> Optional[str]:
        """
        Get USDA API key from environment variable or AWS Secrets Manager.
        
        Returns:
            USDA API key string or None if not found
        """
        # First, try environment variable (for local development)
        api_key = os.getenv('USDA_API_KEY')
        if api_key:
            logger.info("Using USDA API key from environment variable")
            return api_key
        
        # Next, try AWS Secrets Manager (for production)
        secret_name = os.getenv('USDA_SECRET_NAME', 'pantrypal/fdc_secret')
        try:
            secrets_client = boto3.client('secretsmanager')
            response = secrets_client.get_secret_value(SecretId=secret_name)
            secret_data = json.loads(response['SecretString'])
            
            # Support multiple formats: {"fdc_api_key": "xxx"} or {"api_key": "xxx"} or {"USDA_API_KEY": "xxx"}
            api_key = secret_data.get('fdc_api_key') or secret_data.get('api_key') or secret_data.get('USDA_API_KEY')
            if api_key:
                logger.info(f"Using USDA API key from AWS Secrets Manager: {secret_name}")
                return api_key
            else:
                logger.warning(f"USDA API key not found in secret {secret_name}")
                
        except Exception as e:
            logger.info(f"Could not retrieve USDA API key from Secrets Manager: {str(e)}")
        
        logger.info("No USDA API key found, using mock mode")
        return None
    
    def _search_usda_api(self, query: str, max_results: int = 3) -> List[MatchedCandidate]:
        """
        Search USDA FoodData Central API for food products
        
        Args:
            query: Search query text
            max_results: Maximum number of results to return
            
        Returns:
            List of MatchedCandidate objects
            
        Raises:
            Exception: If API call fails
        """
        try:
            # Prepare API request
            url = f"{self.usda_base_url}/foods/search"
            params = {
                'api_key': self.usda_api_key,
                'query': query,
                'pageSize': max_results,
                'dataType': ['Branded', 'Survey (FNDDS)'],  # Focus on branded and survey foods
                'sortBy': 'dataType.keyword',
                'sortOrder': 'asc'
            }
            
            logger.info(f"Making USDA API request: {url}")
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if 'foods' not in data:
                logger.warning("No foods found in USDA API response")
                return []
            
            candidates = []
            for food_item in data['foods'][:max_results]:
                candidate = self._parse_usda_food_item(food_item, query)
                if candidate:
                    candidates.append(candidate)
            
            logger.info(f"Successfully parsed {len(candidates)} USDA candidates")
            return candidates
            
        except requests.RequestException as e:
            logger.error(f"USDA API request failed: {str(e)}")
            raise Exception(f"USDA API call failed: {str(e)}")
        except Exception as e:
            logger.error(f"Error processing USDA API response: {str(e)}")
            raise Exception(f"USDA API processing failed: {str(e)}")
    
    def _parse_usda_food_item(self, food_item: Dict[str, Any], original_query: str) -> Optional[MatchedCandidate]:
        """
        Parse a USDA food item into a MatchedCandidate
        
        Args:
            food_item: Raw food item from USDA API
            original_query: Original search query for confidence calculation
            
        Returns:
            MatchedCandidate object or None if parsing fails
        """
        try:
            # Extract basic information
            fdc_id = str(food_item.get('fdcId', ''))
            description = food_item.get('description', '')
            
            # Parse brand name (usually at the beginning of description for branded foods)
            brand = self._extract_brand_name(description, food_item.get('brandOwner', ''))
            
            # Parse product name (remove brand from description)
            product_name = self._clean_product_name(description, brand)
            
            # Determine category
            category = self._categorize_food_item(food_item)
            
            # Extract size/serving information
            size = self._extract_size_info(food_item)
            
            # Calculate confidence based on query match
            confidence = self._calculate_usda_confidence(original_query, description, brand)
            
            candidate = MatchedCandidate(
                product_id=f"usda_{fdc_id}",
                name=product_name,
                brand=brand,
                category=category,
                size=size,
                confidence=confidence,
                source="usda"
            )
            
            return candidate
            
        except Exception as e:
            logger.warning(f"Failed to parse USDA food item: {str(e)}")
            return None
    
    def _extract_brand_name(self, description: str, brand_owner: str) -> str:
        """Extract brand name from food description or brand owner field"""
        # Use brand owner if available
        if brand_owner and brand_owner.strip():
            return brand_owner.strip()
        
        # Try to extract brand from description (usually first word or phrase)
        description_parts = description.split(',')
        if description_parts:
            potential_brand = description_parts[0].split()[0] if description_parts[0].split() else ""
            # Common brand name patterns
            if len(potential_brand) > 1 and potential_brand.isupper():
                return potential_brand
        
        return "Generic"
    
    def _clean_product_name(self, description: str, brand: str) -> str:
        """Clean product name by removing brand and extra info"""
        name = description
        
        # Remove brand from beginning if present
        if brand and brand != "Generic":
            name = name.replace(brand, "", 1).strip()
        
        # Remove common prefixes and clean up
        name = re.sub(r'^[,\s]*', '', name)  # Remove leading commas/spaces
        name = re.sub(r'\s+', ' ', name)     # Normalize whitespace
        
        return name.strip() if name.strip() else description
    
    def _categorize_food_item(self, food_item: Dict[str, Any]) -> str:
        """Categorize food item based on USDA data"""
        # Try to use foodCategory if available
        if 'foodCategory' in food_item:
            return food_item['foodCategory'].lower()
        
        # Fallback categorization based on description
        description = food_item.get('description', '').lower()
        
        if any(word in description for word in ['milk', 'cheese', 'yogurt', 'butter']):
            return 'dairy'
        elif any(word in description for word in ['bread', 'bagel', 'muffin', 'cake']):
            return 'bakery'
        elif any(word in description for word in ['apple', 'banana', 'orange', 'fruit']):
            return 'produce'
        elif any(word in description for word in ['water', 'juice', 'soda', 'coffee']):
            return 'beverages'
        elif any(word in description for word in ['chicken', 'beef', 'pork', 'fish']):
            return 'meat'
        else:
            return 'other'
    
    def _extract_size_info(self, food_item: Dict[str, Any]) -> Optional[str]:
        """Extract size/serving information from USDA food item"""
        # Try to get household serving info
        if 'householdServingFullText' in food_item:
            return food_item['householdServingFullText']
        
        # Try to get serving size
        if 'servingSize' in food_item and 'servingSizeUnit' in food_item:
            size = food_item['servingSize']
            unit = food_item['servingSizeUnit']
            return f"{size} {unit}"
        
        return None
    
    def _calculate_usda_confidence(self, query: str, description: str, brand: str) -> float:
        """Calculate confidence score for USDA match"""
        query_lower = query.lower()
        description_lower = description.lower()
        brand_lower = brand.lower()
        
        score = 0.0
        
        # Exact phrase match in description (high weight)
        if query_lower in description_lower:
            score += 0.4
        
        # Brand match
        if brand_lower != "generic" and brand_lower in query_lower:
            score += 0.3
        
        # Word overlap
        query_words = set(query_lower.split())
        desc_words = set(description_lower.split())
        word_overlap = len(query_words.intersection(desc_words)) / len(query_words)
        score += word_overlap * 0.3
        
        return min(score, 1.0)  # Cap at 1.0
    
    def _search_mock_products(self, detected_text: str, max_candidates: int = 3) -> List[MatchedCandidate]:
        """
        Search mock products and return as MatchedCandidate objects
        
        Args:
            detected_text: Search query
            max_candidates: Maximum results to return
            
        Returns:
            List of MatchedCandidate objects
        """
        # Use existing mock product search logic
        mock_results = self.find_candidates(detected_text, max_candidates)
        
        candidates = []
        for result in mock_results:
            candidate = MatchedCandidate(
                product_id=result.get('product_id', ''),
                name=result.get('name', ''),
                brand=result.get('brand', ''),
                category=result.get('category', ''),
                size=result.get('size'),
                confidence=result.get('confidence', 0.0),
                source="mock"
            )
            candidates.append(candidate)
        
        return candidates