import requests, os
from dotenv import load_dotenv

load_dotenv()
headers = {"X-API-Key": os.getenv("OPENAQ_API_KEY")}
r = requests.get("https://api.openaq.org/v3/locations",
                 params={"coordinates": "23.02,72.57", "radius": 25000, "limit": 5},
                 headers=headers)
print(r.json())
