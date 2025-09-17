import re
import uuid
from typing import List, Dict, Any, Tuple
from difflib import SequenceMatcher

class ProductMatcher:
    def __init__(self):
        # Mock product database for POC
        # In production, this would connect to a real product database/API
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