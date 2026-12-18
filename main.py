import os
import time
import requests

DOMAIN = "Toyizer.com"
MIN_PRICE = 350

print("Toyizer Sales Agent Started")

def search_buyers():
    print("Searching for potential domain buyers...")

    queries = [
        "companies looking for brandable domains",
        "startups looking for business names",
        "domain name buyers"
    ]

    for query in queries:
        print("Searching:", query)

def main():
    while True:
        search_buyers()
        print("Search completed. Waiting 6 hours...")
        time.sleep(21600)

if __name__ == "__main__":
    main()
