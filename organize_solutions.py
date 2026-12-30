import argparse
import json
import logging
import re
import shutil
import sys
import time
import urllib.error
import urllib.request

from collections import defaultdict
from pathlib import Path


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent
README = ROOT / "README.md"
CACHE = ROOT / "data" / "topic-cache.json"

START = "<!-- TOPIC-INDEX-START -->"
END = "<!-- TOPIC-INDEX-END -->"

STRIP_LEETHUB_BLOCK = True

LEETHUB_BLOCK = re.compile(
    r"<!--+\s*LeetCode Topics Start\s*-->.*?"
    r"<!--+\s*LeetCode Topics End\s*-->\s*",
    re.S,
)

PATTERN = re.compile(r"^(\d+)-(.+)$")

MAX_RETRIES = 3
REQUEST_DELAY = 0.5

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# LEETCODE TAG MAPPING
# --------------------------------------------------

TAG_TO_TOPIC = {
    # Arrays
    "Array": "Arrays",
    "Prefix Sum": "Arrays",
    "Counting": "Arrays",
    "Line Sweep": "Arrays",
    "Enumeration": "Arrays",
    "Simulation": "Arrays",

    # Matrix
    "Matrix": "Matrix",

    # Strings
    "String": "Strings",
    "String Matching": "Strings",
    "Suffix Array": "Strings",

    # Hashing
    "Hash Table": "Hashing",
    "Hash Function": "Hashing",
    "Rolling Hash": "Hashing",

    # Two Pointers / Sliding Window
    "Two Pointers": "Two-Pointers-Sliding-Window",
    "Sliding Window": "Two-Pointers-Sliding-Window",

    # Linked List
    "Linked List": "LinkedList",
    "Doubly-Linked List": "LinkedList",

    # Stack / Queue
    "Stack": "Stack-Queue",
    "Monotonic Stack": "Stack-Queue",
    "Queue": "Stack-Queue",
    "Monotonic Queue": "Stack-Queue",

    # Binary Search
    "Binary Search": "Binary-Search",

    # Sorting
    "Sorting": "Sorting",
    "Merge Sort": "Sorting",
    "Counting Sort": "Sorting",
    "Bucket Sort": "Sorting",
    "Radix Sort": "Sorting",
    "Quickselect": "Sorting",

    # Recursion / Backtracking
    "Recursion": "Recursion-Backtracking",
    "Backtracking": "Recursion-Backtracking",
    "Divide and Conquer": "Recursion-Backtracking",

    # Trees
    "Tree": "Trees",
    "Binary Tree": "Trees",
    "Binary Search Tree": "Trees",

    # Graphs
    "Graph": "Graphs",
    "Depth-First Search": "Graphs",
    "Breadth-First Search": "Graphs",
    "Topological Sort": "Graphs",
    "Union Find": "Graphs",
    "Shortest Path": "Graphs",
    "Minimum Spanning Tree": "Graphs",
    "Strongly Connected Component": "Graphs",
    "Biconnected Component": "Graphs",
    "Eulerian Circuit": "Graphs",

    # Heap
    "Heap (Priority Queue)": "Heap",

    # Greedy
    "Greedy": "Greedy",

    # Dynamic Programming
    "Dynamic Programming": "Dynamic-Programming",
    "Memoization": "Dynamic-Programming",

    # Math
    "Math": "Math",
    "Number Theory": "Math",
    "Combinatorics": "Math",
    "Geometry": "Math",
    "Probability and Statistics": "Math",
    "Game Theory": "Math",
    "Brainteaser": "Math",
    "Randomized": "Math",
    "Reservoir Sampling": "Math",
    "Rejection Sampling": "Math",

    # Bit Manipulation
    "Bit Manipulation": "Bit-Manipulation",
    "Bitmask": "Bit-Manipulation",

    # Trie / Advanced Data Structures
    "Trie": "Trie",
    "Segment Tree": "Advanced-Data-Structures",
    "Binary Indexed Tree": "Advanced-Data-Structures",
    "Ordered Set": "Advanced-Data-Structures",

    # Design
    "Design": "Design",
    "Iterator": "Design",
    "Data Stream": "Design",
    "Concurrency": "Design",

    # Database
    "Database": "Database",
    "Shell": "Database",
}


TOPIC_ORDER = [
    "Arrays",
    "Strings",
    "Hashing",
    "Two-Pointers-Sliding-Window",
    "LinkedList",
    "Stack-Queue",
    "Binary-Search",
    "Sorting",
    "Recursion-Backtracking",
    "Trees",
    "Graphs",
    "Heap",
    "Greedy",
    "Dynamic-Programming",
    "Matrix",
    "Math",
    "Bit-Manipulation",
    "Trie",
    "Advanced-Data-Structures",
    "Design",
    "Database",
    "Other",
]


PRIMARY_PRIORITY = [
    "Database",
    "Design",
    "Trie",
    "Advanced-Data-Structures",
    "Dynamic-Programming",
    "LinkedList",
    "Trees",
    "Graphs",
    "Heap",
    "Stack-Queue",
    "Binary-Search",
    "Two-Pointers-Sliding-Window",
    "Recursion-Backtracking",
    "Greedy",
    "Bit-Manipulation",
    "Matrix",
    "Math",
    "Hashing",
    "Strings",
    "Arrays",
    "Sorting",
]


# --------------------------------------------------
# LEETCODE GRAPHQL QUERY
# --------------------------------------------------

QUERY = """
query q($slug: String!) {
    question(titleSlug: $slug) {
        questionFrontendId
        title
        difficulty
        topicTags {
            name
        }
    }
}
"""


# --------------------------------------------------
# FETCH PROBLEM DETAILS
# --------------------------------------------------

def fetch_problem(slug):
    """Fetch problem details from LeetCode with retries."""

    body = json.dumps({
        "query": QUERY,
        "variables": {"slug": slug},
    }).encode("utf-8")

    request = urllib.request.Request(
        "https://leetcode.com/graphql",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://leetcode.com",
        },
    )

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.load(response)

            question = data.get("data", {}).get("question")

            if not question:
                raise ValueError(f"Problem not found: {slug}")

            return {
                "id": str(question["questionFrontendId"]),
                "title": question["title"],
                "difficulty": question["difficulty"],
                "tags": [
                    tag["name"]
                    for tag in question.get("topicTags", [])
                ],
            }

        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            KeyError,
            ValueError,
        ) as error:

            logger.warning(
                "Attempt %s/%s failed for %s: %s",
                attempt,
                MAX_RETRIES,
                slug,
                error,
            )

            if attempt < MAX_RETRIES:
                time.sleep(2 ** attempt)

    raise RuntimeError(f"Could not fetch problem: {slug}")


# --------------------------------------------------
# CACHE MANAGEMENT
# --------------------------------------------------

def load_cache():
    """Load and validate cached problem data."""

    if not CACHE.exists():
        return {}

    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))

        if not isinstance(data, dict):
            raise ValueError("Cache must contain a JSON object.")

        valid_cache = {}

        for slug, info in data.items():
            if (
                isinstance(slug, str)
                and isinstance(info, dict)
                and all(
                    key in info
                    for key in ("id", "title", "difficulty", "tags")
                )
                and isinstance(info["tags"], list)
            ):
                valid_cache[slug] = info

        return valid_cache

    except (json.JSONDecodeError, OSError, ValueError) as error:
        logger.warning("Cache could not be loaded: %s", error)
        return {}


def save_cache(cache):
    """Save cache atomically to avoid partial writes."""

    CACHE.parent.mkdir(parents=True, exist_ok=True)

    temporary_file = CACHE.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(cache, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    temporary_file.replace(CACHE)

    logger.info("Cache saved: %s", CACHE.relative_to(ROOT))


# --------------------------------------------------
# FOLDER DISCOVERY
# --------------------------------------------------

def slug_of(path):
    match = PATTERN.match(path.name)

    if not match:
        raise ValueError(f"Invalid problem folder name: {path.name}")

    return match.group(2)


def find_problem_folders():
    """Find problem folders in the repository root and topic folders."""

    skip = {"data", "node_modules"}

    topic_dirs = [
        directory
        for directory in ROOT.iterdir()
        if (
            directory.is_dir()
            and not directory.name.startswith(".")
            and directory.name not in skip
            and not PATTERN.match(directory.name)
        )
    ]

    search_dirs = [ROOT] + topic_dirs
    found = []

    for directory in search_dirs:
        for path in directory.iterdir():
            if path.is_dir() and PATTERN.match(path.name):
                found.append(path)

    return sorted(
        found,
        key=lambda path: (path.name, str(path)),
    )


# --------------------------------------------------
# TOPIC CLASSIFICATION
# --------------------------------------------------

def topics_of(info):
    return {
        TAG_TO_TOPIC[tag]
        for tag in info.get("tags", [])
        if tag in TAG_TO_TOPIC
    }


def primary_topic(info):
    topics = topics_of(info)

    for topic in PRIMARY_PRIORITY:
        if topic in topics:
            return topic

    return "Other"


# --------------------------------------------------
# SAFE FOLDER MERGING
# --------------------------------------------------

def check_merge_conflicts(source, target):
    """Check all conflicts before merging. Never overwrite different files."""

    for source_file in source.rglob("*"):
        if not source_file.is_file():
            continue

        relative_path = source_file.relative_to(source)
        target_file = target / relative_path

        if target_file.exists():
            if not target_file.is_file():
                raise FileExistsError(
                    f"File/folder conflict: {target_file}"
                )

            if source_file.read_bytes() != target_file.read_bytes():
                raise FileExistsError(
                    f"Different files already exist: {target_file}"
                )


def merge_directories(source, target):
    """Merge folders without overwriting different existing files."""

    check_merge_conflicts(source, target)

    for source_file in source.rglob("*"):
        if not source_file.is_file():
            continue

        relative_path = source_file.relative_to(source)
        target_file = target / relative_path

        target_file.parent.mkdir(parents=True, exist_ok=True)

        if not target_file.exists():
            shutil.copy2(source_file, target_file)

    # Remove source only after every file has been copied successfully.
    shutil.rmtree(source)


def organize_folders(folders, cache, dry_run=False):
    """Move problem folders into their primary topic folders."""

    for source in folders:
        if not source.exists():
            continue

        info = cache.get(slug_of(source))

        if not info:
            logger.warning("No metadata found: %s", source.name)
            continue

        topic = primary_topic(info)
        target = ROOT / topic / source.name

        if source.resolve() == target.resolve():
            continue

        if dry_run:
            logger.info(
                "[DRY RUN] Would move: %s -> %s",
                source.relative_to(ROOT),
                target.relative_to(ROOT),
            )
            continue

        target.parent.mkdir(parents=True, exist_ok=True)

        if target.exists():
            merge_directories(source, target)

            logger.info(
                "Merged: %s -> %s",
                source.relative_to(ROOT),
                target.relative_to(ROOT),
            )

        else:
            shutil.move(str(source), str(target))

            logger.info(
                "Moved: %s -> %s",
                source.relative_to(ROOT),
                target.relative_to(ROOT),
            )


# --------------------------------------------------
# README INDEX
# --------------------------------------------------

def build_index(folders, cache):
    groups = defaultdict(list)

    for path in folders:
        link = "./" + path.relative_to(ROOT).as_posix()
        info = cache.get(slug_of(path))

        if info:
            topics = topics_of(info)

            title = (
                f'{str(info["id"]).zfill(4)} '
                f'{info["title"]}'
            )

            difficulty = f' ({info["difficulty"]})'

        else:
            topics = set()
            title = path.name
            difficulty = ""

        for topic in topics or {"Other"}:
            groups[topic].append(
                f"- [{title}]({link}){difficulty}"
            )

    lines = []

    ordered_topics = (
        TOPIC_ORDER
        + sorted(set(groups) - set(TOPIC_ORDER))
    )

    for topic in ordered_topics:
        if topic in groups:
            lines.append(
                f"### {topic} ({len(groups[topic])})"
            )

            lines.extend(sorted(groups[topic]))
            lines.append("")

    return "\n".join(lines).strip()


def update_readme(index_text):
    """Update only the README section between unique markers."""

    if not README.exists():
        raise FileNotFoundError("README.md not found.")

    text = README.read_text(encoding="utf-8")

    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError(
            "README must contain exactly one START and one END marker."
        )

    start_position = text.index(START)
    end_position = text.index(END)

    if start_position >= end_position:
        raise ValueError("README markers are in the wrong order.")

    before = text[:start_position + len(START)]
    after = text[end_position:]

    new_text = (
        f"{before}\n\n{index_text}\n\n{after}"
    )

    if STRIP_LEETHUB_BLOCK:
        new_text = LEETHUB_BLOCK.sub("", new_text)

    if new_text != text:
        README.write_text(new_text, encoding="utf-8")
        logger.info("README updated.")
    else:
        logger.info("README is already up to date.")


# --------------------------------------------------
# CREATE TOPIC FOLDERS
# --------------------------------------------------

def ensure_topic_folders(dry_run=False):
    """Create missing topic folders and their README files."""

    for topic in TOPIC_ORDER:
        if topic == "Other":
            continue

        folder = ROOT / topic
        readme = folder / "README.md"

        if not folder.exists():
            if dry_run:
                logger.info("[DRY RUN] Would create folder: %s", topic)
                continue

            folder.mkdir(parents=True, exist_ok=True)
            logger.info("Created folder: %s", topic)

        if not readme.exists():
            if dry_run:
                logger.info(
                    "[DRY RUN] Would create: %s/README.md",
                    topic,
                )
                continue

            readme.write_text(
                f"# {topic}\n\n"
                f"This folder contains LeetCode problems "
                f"related to {topic}.\n",
                encoding="utf-8",
            )

            logger.info("Created: %s/README.md", topic)


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Organize LeetCode solutions automatically."
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without modifying files.",
    )

    parser.add_argument(
        "--no-fetch",
        action="store_true",
        help="Do not fetch missing problem data from LeetCode.",
    )

    parser.add_argument(
        "--no-move",
        action="store_true",
        help="Do not move or merge problem folders.",
    )

    args = parser.parse_args()

    logger.info("Starting LeetCode organizer...")

    if args.dry_run:
        logger.info("DRY RUN MODE: No repository files will be changed.")

    cache = load_cache()

    ensure_topic_folders(dry_run=args.dry_run)

    folders = find_problem_folders()

    # Fetch missing metadata.
    if not args.no_fetch:
        for path in folders:
            slug = slug_of(path)

            if slug in cache:
                continue

            try:
                cache[slug] = fetch_problem(slug)

                logger.info("Fetched: %s", slug)

                time.sleep(REQUEST_DELAY)

            except Exception as error:
                logger.error("Skipping %s: %s", slug, error)

    # Save cache only outside dry-run mode.
    if not args.dry_run:
        save_cache(cache)

    # Organize problem folders.
    if not args.no_move:
        organize_folders(
            folders,
            cache,
            dry_run=args.dry_run,
        )

    # Dry run stops before README/cache changes.
    if args.dry_run:
        logger.info("Dry run completed. No files were modified.")
        return

    # Find folders again because some may have moved.
    folders = find_problem_folders()

    index_text = build_index(folders, cache)
    update_readme(index_text)

    logger.info("LeetCode organizer completed successfully.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Automation failed.")
        sys.exit(1)
