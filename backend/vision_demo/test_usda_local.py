#!/usr/bin/env python3

import os
import sys
sys.path.insert(0, 'src')

# Test with AWS Secrets Manager
os.environ['USDA_SECRET_NAME'] = 'pantrypal/fdc_secret'
os.environ['AWS_REGION'] = 'us-east-2'

from services.product_matcher import ProductMatcher

def test_usda_local():
    """Test USDA API integration locally with environment variable"""
    print("Testing ProductMatcher with USDA API (local mode)...")
    
    # Initialize matcher
    matcher = ProductMatcher()
    
    has_key = matcher.usda_api_key is not None
    print(f"USDA API Key Available: {has_key}")
    
    if has_key:
        print(f"API Key (first 10 chars): {matcher.usda_api_key[:10]}...")
    else:
        print("Set USDA_API_KEY environment variable to test real API")
        print("Example: export USDA_API_KEY='your-key-here'")
    
    # Test queries (include some that match mock data)
    test_queries = [
        "La Croix lime sparkling water",  # This should match mock data
        "organic milk",  # This should match mock data
        "apple juice"  # This will test USDA API or show empty fallback
    ]
    
    for query in test_queries:
        print(f"\n--- Testing query: '{query}' ---")
        
        try:
            candidates = matcher.find_product_candidates(query, max_candidates=3)
            print(f"Found {len(candidates)} candidates:")
            
            for i, candidate in enumerate(candidates, 1):
                print(f"  {i}. {candidate.name}")
                print(f"     Brand: {candidate.brand}")
                print(f"     Category: {candidate.category}")
                print(f"     Size: {candidate.size}")
                print(f"     Confidence: {candidate.confidence:.3f}")
                print(f"     Source: {candidate.source}")
                print(f"     Product ID: {candidate.product_id}")
                print()
                
        except Exception as e:
            print(f"Error: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    test_usda_local()