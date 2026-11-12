import json
import math
import boto3

client = boto3.client("bedrock-runtime", region_name="us-east-1")


def embed(text: str) -> list[float]:
    """Send text to Bedrock's Titan embedding model, get back a list of numbers."""
    response = client.invoke_model(
        modelId="amazon.titan-embed-text-v2:0",
        body=json.dumps({"inputText": text}),
    )
    return json.loads(response["body"].read())["embedding"]


def cosine(a: list[float], b: list[float]) -> float:
    """How similar two vectors are: 1.0 = same meaning, near 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


if __name__ == "__main__":
    v = embed("plant-based")
    print("Vector length:", len(v))
    print("First 5 numbers:", v[:5])

    question = embed("plant-based snacks")
    for text in ["vegan samosa", "opening hours on Sunday", "masala chai with milk"]:
        print(f"{cosine(question, embed(text)):.3f}  {text}")