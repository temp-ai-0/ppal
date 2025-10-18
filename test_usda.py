#!/usr/bin/env python3

import os
import sys
sys.path.insert(0, 'src')

# Set environment to test USDA API
os.environ['USDA_SECRET_NAME'] = 'pantrypal/fdc_secret'
os.environ['AWS_REGION'] = 'us-east-2'

from services.product_matcher import ProductMatcher

def test_usda_integration():
    """Test USDA API integration"""
    print("Testing ProductMatcher with USDA API integration...")
    
    # Initialize matcher
    matcher = ProductMatcher()
    print(f"USDA API Key Available: {matcher.usda_api_key is not None}")
    
    # Test queries
    test_queries = [
        "La Croix lime sparkling water",
        "organic whole milk",
        "sourdough bread",
        "honeycrisp apples"
    ]
    
    for query in test_queries:
        print(f"\n--- Testing query: '{query}' ---")
        
        # Test new find_product_candidates method
        try:
            candidates = matcher.find_product_candidates(query, max_candidates=2)
            print(f"Found {len(candidates)} candidates:")
            
            for i, candidate in enumerate(candidates, 1):
                print(f"  {i}. {candidate.name}")
                print(f"     Brand: {candidate.brand}")
                print(f"     Category: {candidate.category}")
                print(f"     Size: {candidate.size}")
                print(f"     Confidence: {candidate.confidence:.3f}")
                print(f"     Source: {candidate.source}")
                print()
                
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    test_usda_integration()