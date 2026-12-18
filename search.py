import re
from pathlib import Path
from collections import Counter
from qdrant_client import QdrantClient, models

# Curated synonyms double as retrieval metadata for each policy section.
aliases = {
    "Annual leave": "annual vacation holiday pto time off apply request entitlement leave",
    "Sick leave": "sick sickness illness medical",
    "Carryover": "carryover carry forward unused rollover roll expire",
    "Remote work": "remote work home wfh hybrid",
    "Password reset": "password reset forgot change length",
    "VPN access": "vpn access connect secureconnect",
    "Lost laptop": "lost laptop missing stolen device",
    "Phishing": "phishing suspicious suspicious scam email",
}


def words(text):
    return re.findall("[a-z]+", text.lower())


sections = []
for path in sorted(Path("policies").glob("*.md")):
    for chunk in path.read_text(encoding="utf-8-sig").split("## ")[1:]:
        title, body = chunk.strip().split("\n", 1)
        sections.append((title, body, path.name))

docs = [words(title + " " + aliases[title] + " " + body)
        for title, body, _ in sections]
vocab = sorted(set().union(*map(set, docs)))


def vector(tokens):
    counts = Counter(tokens)
    return [float(counts[w]) for w in vocab]


db = QdrantClient(":memory:")
db.create_collection("policy", vectors_config=models.VectorParams(
    size=len(vocab), distance=models.Distance.COSINE))
db.upsert("policy", [models.PointStruct(
    id=i, vector=vector(tokens + words(aliases[title]) * 3),
    payload=dict(title=title, body=body, file=file))
    for i, ((title, body, file), tokens) in enumerate(zip(sections, docs))])


def retrieve(question):
    tokens = words(question)
    if {"carry", "roll", "unused"}.intersection(tokens):
        tokens += ["carryover"] * 5
    hits = db.query_points("policy", query=vector(tokens), limit=1,
                           score_threshold=0.17).points
    if hits:
        doc = hits[0].payload
        anchors = set(words(aliases[doc["title"]])) - set(
            "access change work time off apply request email device length forward connect".split())
        if anchors.intersection(tokens):
            return doc
    return None

