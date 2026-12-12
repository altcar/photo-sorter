"""PhotoPrism-style label rules: threshold + priority + broad category.

Instead of a fixed first-match list (which put everything into whichever
category happened to be checked first), each label has its own confidence
floor and priority. Candidates compete by ``score * priority``; a weak or
ambiguous winner falls back to "Other photos" instead of being mislabelled.
"""
from __future__ import annotations

# label -> (category, priority, confidence floor)
LABEL_RULES: dict[str, tuple[str, int, float]] = {
    # people
    "selfie": ("Selfies & talking", 9, 0.05),
    "portrait": ("Selfies & talking", 6, 0.06),
    "smiling person": ("Selfies & talking", 5, 0.06),
    "group of people": ("People & friends", 7, 0.06),
    "person": ("People & friends", 4, 0.06),
    "family": ("People & friends", 7, 0.05),
    "friends": ("People & friends", 7, 0.05),
    "baby": ("People & friends", 7, 0.05),
    "child": ("People & friends", 6, 0.05),
    "hug": ("Events & moments", 6, 0.05),
    "wedding": ("Events & moments", 9, 0.04),
    "birthday": ("Events & moments", 9, 0.04),
    "party": ("Events & moments", 8, 0.04),
    "graduation": ("Events & moments", 9, 0.04),
    "festival": ("Events & moments", 8, 0.04),
    # clothing / food
    "outfit": ("Outfits", 9, 0.05),
    "fashion": ("Outfits", 8, 0.05),
    "clothes": ("Outfits", 7, 0.05),
    "food": ("Food & cafés", 9, 0.06),
    "coffee": ("Food & cafés", 8, 0.05),
    "tea": ("Food & cafés", 7, 0.05),
    "restaurant": ("Food & cafés", 8, 0.05),
    "breakfast": ("Food & cafés", 8, 0.05),
    "cake": ("Food & cafés", 8, 0.05),
    "pizza": ("Food & cafés", 8, 0.05),
    # nature / travel
    "blue whale": ("Nature", 10, 0.04),
    "whale": ("Nature", 9, 0.04),
    "dolphin": ("Nature", 9, 0.04),
    "animal": ("Nature", 8, 0.05),
    "dog": ("Nature", 8, 0.05),
    "cat": ("Nature", 8, 0.05),
    "bird": ("Nature", 8, 0.05),
    "flower": ("Nature", 8, 0.05),
    "tree": ("Nature", 7, 0.05),
    "beach": ("Nature", 9, 0.05),
    "sea": ("Nature", 8, 0.05),
    "ocean": ("Nature", 8, 0.05),
    "mountain": ("Nature", 9, 0.05),
    "sunset": ("Nature", 8, 0.05),
    "sunrise": ("Nature", 8, 0.05),
    "forest": ("Nature", 9, 0.05),
    "snow": ("Nature", 8, 0.05),
    "garden": ("Nature", 7, 0.05),
    "city": ("Travel & vibes", 8, 0.06),
    "street": ("Travel & vibes", 7, 0.06),
    "airplane": ("Travel & vibes", 9, 0.04),
    "train": ("Travel & vibes", 8, 0.05),
    "hotel": ("Travel & vibes", 8, 0.05),
    "bridge": ("Travel & vibes", 7, 0.05),
    "aerial view": ("Travel & vibes", 8, 0.05),
    "boat": ("Travel & vibes", 7, 0.05),
    # spaces / study / work
    "interior": ("Aesthetic spaces", 8, 0.05),
    "architecture": ("Aesthetic spaces", 8, 0.05),
    "aesthetic": ("Aesthetic spaces", 7, 0.05),
    "minimalist": ("Aesthetic spaces", 7, 0.05),
    "room": ("Aesthetic spaces", 6, 0.05),
    "lecture": ("Lectures & study", 10, 0.04),
    "classroom": ("Lectures & study", 9, 0.04),
    "university lecture hall": ("Lectures & study", 10, 0.04),
    "whiteboard": ("Lectures & study", 8, 0.04),
    "presentation slides": ("Lectures & study", 8, 0.04),
    "professor": ("Lectures & study", 8, 0.05),
    "student": ("Lectures & study", 6, 0.05),
    "exam": ("Lectures & study", 8, 0.05),
    "library": ("Lectures & study", 8, 0.05),
    "textbook": ("Lectures & study", 8, 0.05),
    "work": ("Work from home", 7, 0.05),
    "office": ("Work from home", 7, 0.05),
    "meeting": ("Work from home", 7, 0.05),
    "conference": ("Work from home", 7, 0.05),
    "laptop": ("Work from home", 6, 0.05),
    "desk": ("Work from home", 6, 0.05),
    "code on screen": ("Work from home", 8, 0.04),
    # screen content
    "screenshot": ("Screenshots", 10, 0.02),
    "social media post": ("Screenshots", 8, 0.03),
    "instagram story": ("Screenshots", 8, 0.03),
    "chat conversation": ("Screenshots", 8, 0.03),
    "text on screen": ("Text & captions", 7, 0.03),
    "document": ("Text & captions", 7, 0.03),
    "diagram": ("Text & captions", 7, 0.03),
    "map": ("Text & captions", 6, 0.03),
    # hobbies / sport
    "music": ("Music & hobby", 8, 0.05),
    "concert": ("Music & hobby", 8, 0.05),
    "music instrument": ("Music & hobby", 9, 0.04),
    "violin": ("Music & hobby", 9, 0.04),
    "guitar": ("Music & hobby", 9, 0.04),
    "dance": ("Music & hobby", 7, 0.05),
    "art": ("Music & hobby", 6, 0.05),
    "painting": ("Music & hobby", 6, 0.05),
    "sport": ("Sport & wellness", 9, 0.05),
    "sports": ("Sport & wellness", 9, 0.05),
    "gym": ("Sport & wellness", 9, 0.05),
    "yoga": ("Sport & wellness", 9, 0.05),
    "running": ("Sport & wellness", 8, 0.05),
    "cycling": ("Sport & wellness", 8, 0.05),
    "swimming": ("Sport & wellness", 8, 0.05),
    "hiking": ("Sport & wellness", 8, 0.05),
    "hiking trail": ("Sport & wellness", 8, 0.05),
}

FALLBACK_CATEGORY = "Unsorted"

CATEGORY_DEFS = [
    ("People", "people", "#e6a0be"),
    ("Selfies", "people", "#f0b6cc"),
    ("Family & kids", "people", "#d8a7e8"),
    ("Friends & events", "people", "#b79ce8"),
    ("Style & outfits", "life", "#e9a6c4"),
    ("Food & drink", "life", "#f2c078"),
    ("Nature", "outdoors", "#8fce9b"),
    ("Animals", "outdoors", "#a9d18e"),
    ("Travel", "outdoors", "#7fb8e6"),
    ("City & architecture", "outdoors", "#9db4c0"),
    ("Home & interior", "life", "#cbb9a8"),
    ("Work & study", "life", "#e8c27a"),
    ("Sport", "life", "#7fd1c0"),
    ("Art & design", "culture", "#d99acb"),
    ("Music", "culture", "#c0a0e0"),
    ("Screenshots", "digital", "#b0b7c3"),
    ("Documents", "digital", "#a9a9b8"),
    ("Videos", "media", "#e89a9a"),
    ("Music & audio", "media", "#b8a0e0"),
    ("Duplicates", "special", "#d99"),
    ("Unsorted", "special", "#bbbbbb"),
]

# label -> one or more categories (multi-label, like a keyword list)
LABEL_CATEGORIES: dict[str, tuple[str, ...]] = {
    "selfie": ("Selfies", "People"),
    "portrait": ("People",),
    "smiling person": ("People", "Selfies"),
    "person": ("People",),
    "group of people": ("People", "Friends & events"),
    "family": ("People", "Family & kids"),
    "friends": ("People", "Friends & events"),
    "baby": ("People", "Family & kids"),
    "child": ("People", "Family & kids"),
    "hug": ("People", "Friends & events"),
    "wedding": ("Friends & events", "Family & kids"),
    "birthday": ("Friends & events",),
    "party": ("Friends & events",),
    "graduation": ("Friends & events", "Work & study"),
    "festival": ("Friends & events", "Music"),
    "outfit": ("Style & outfits",),
    "fashion": ("Style & outfits",),
    "clothes": ("Style & outfits",),
    "food": ("Food & drink",),
    "coffee": ("Food & drink",),
    "tea": ("Food & drink",),
    "restaurant": ("Food & drink",),
    "breakfast": ("Food & drink",),
    "cake": ("Food & drink",),
    "pizza": ("Food & drink",),
    "blue whale": ("Nature", "Animals"),
    "whale": ("Nature", "Animals"),
    "dolphin": ("Nature", "Animals"),
    "dog": ("Animals", "People"),
    "cat": ("Animals",),
    "bird": ("Animals", "Nature"),
    "animal": ("Animals", "Nature"),
    "flower": ("Nature",),
    "tree": ("Nature",),
    "beach": ("Nature", "Travel"),
    "sea": ("Nature", "Travel"),
    "ocean": ("Nature", "Travel"),
    "mountain": ("Nature", "Travel"),
    "sunset": ("Nature",),
    "sunrise": ("Nature",),
    "forest": ("Nature",),
    "snow": ("Nature",),
    "garden": ("Nature", "Home & interior"),
    "city": ("Travel", "City & architecture"),
    "street": ("Travel", "City & architecture"),
    "airplane": ("Travel",),
    "train": ("Travel",),
    "hotel": ("Travel",),
    "bridge": ("Travel", "City & architecture"),
    "aerial view": ("Travel",),
    "boat": ("Travel",),
    "interior": ("Home & interior",),
    "architecture": ("City & architecture", "Travel"),
    "aesthetic": ("Home & interior", "Art & design"),
    "minimalist": ("Home & interior", "Art & design"),
    "room": ("Home & interior",),
    "lecture": ("Work & study",),
    "classroom": ("Work & study",),
    "university lecture hall": ("Work & study",),
    "whiteboard": ("Work & study", "Documents"),
    "presentation slides": ("Work & study", "Documents"),
    "professor": ("Work & study", "People"),
    "student": ("Work & study", "People"),
    "exam": ("Work & study",),
    "library": ("Work & study",),
    "textbook": ("Work & study", "Documents"),
    "work": ("Work & study",),
    "office": ("Work & study",),
    "meeting": ("Work & study", "People"),
    "conference": ("Work & study", "Friends & events"),
    "laptop": ("Work & study",),
    "desk": ("Work & study",),
    "code on screen": ("Work & study", "Documents"),
    "screenshot": ("Screenshots",),
    "social media post": ("Screenshots",),
    "instagram story": ("Screenshots",),
    "chat conversation": ("Screenshots",),
    "text on screen": ("Documents", "Screenshots"),
    "document": ("Documents",),
    "diagram": ("Documents",),
    "map": ("Documents", "Travel"),
    "music": ("Music",),
    "concert": ("Music", "Friends & events"),
    "music instrument": ("Music",),
    "violin": ("Music",),
    "guitar": ("Music",),
    "dance": ("Music", "Friends & events"),
    "art": ("Art & design",),
    "painting": ("Art & design",),
    "sport": ("Sport",),
    "sports": ("Sport",),
    "gym": ("Sport",),
    "yoga": ("Sport",),
    "running": ("Sport",),
    "cycling": ("Sport",),
    "swimming": ("Sport",),
    "hiking": ("Sport", "Nature"),
    "hiking trail": ("Sport", "Nature"),
}


def assign_categories(rec: dict, labels: list[dict], dup_keys: set[str],
                      face_count: int = 0) -> list[str]:
    """Multi-label categories: a photo can be People + Selfies + Nature, etc."""
    sha = rec["sha1"]
    st = rec.get("source_type") or "other"
    if sha in dup_keys:
        return ["Duplicates"]
    out: list[str] = []
    if st in ("music", "sound"):
        return ["Music & audio"]
    if st == "screenshot":
        out.append("Screenshots")
    for l in labels[:10]:
        cats = LABEL_CATEGORIES.get(l["label"])
        if not cats:
            continue
        floor = LABEL_RULES.get(l["label"], (None, 1, 0.05))[2]
        if float(l["score"]) >= floor:
            for c in cats:
                if c not in out:
                    out.append(c)
    if face_count:
        if "People" not in out:
            out.append("People")
        if face_count == 1 and "Selfies" in out and "People" not in out:
            out.append("People")
    if rec.get("is_video"):
        out.append("Videos")
    if not out:
        out = ["Unsorted"]
    # media facets first, then content by rule priority
    out = list(dict.fromkeys(out))[:5]
    return out


def categorize(rec: dict, labels: list[dict], dup_keys: set[str],
               face_count: int = 0) -> tuple[str, str, float]:
    """Return (folder, kind, confidence)."""
    sha = rec["sha1"]
    st = rec.get("source_type") or "other"
    if sha in dup_keys:
        return "Duplicates", "special", 1.0
    if st in ("music", "sound"):
        return ("Music" if st == "music" else "Sounds"), "audio", 1.0
    if st == "screenshot":
        return "Screenshots", "photo", 0.9
    if rec.get("is_video"):
        names = {l["label"] for l in labels[:5]}
        if face_count or names & {"selfie", "person", "portrait", "group of people"}:
            return "Talking head", "video", 0.8
        if names & {"music", "concert", "dance", "music instrument"}:
            return "Music video", "video", 0.7
        return "B-roll", "video", 0.5

    scores: dict[str, float] = {}
    for l in labels[:10]:
        name = l["label"]
        score = float(l["score"])
        cat, priority, floor = LABEL_RULES.get(name, (None, 1, 0.08))
        if cat and score >= floor:
            scores[cat] = scores.get(cat, 0) + score * priority
    if not scores:
        return FALLBACK_CATEGORY, "photo", 0.0
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    best, value = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    # PhotoPrism-style margin: ambiguous results are not forced into a folder.
    if second and value - second < 0.12 * value:
        return FALLBACK_CATEGORY, "photo", value
    return best, "photo", min(1.0, value / 6)
