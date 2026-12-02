# 1. Imports
import os
import requests
import base64

from dotenv import load_dotenv
from pathlib import Path

# 2. Load API credentials
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

account_id = os.environ["CLOUDFLARE_ACCOUNT_ID"]
token = os.environ["CLOUDFLARE_API_TOKEN"]

# 3. Select the AI model
model = "@cf/black-forest-labs/flux-1-schnell"

url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"

# 4. Generate the image
response = requests.post(
    url,
    headers={"Authorization": f"Bearer {token}"},
    json={
        "prompt": "A futuristic robot reading a newspaper",
        "steps": 4
    },
    timeout=120
)

# 5. Validate the response
response.raise_for_status()

# 6. Save the image
image = response.json()["result"]["image"]

Path("test_image.jpg").write_bytes(
    base64.b64decode(image)
)

print("Image generated successfully!")