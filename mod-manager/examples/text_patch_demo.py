"""Exercise the Workshop text patcher in memory. No game directory required."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from scriptmod_core import ScriptModError, _apply_text_patch


def main():
    # A fictional menu. The first anchor belongs to an older menu layout.
    original = "title: workshop\r\nend menu\r\n"
    patch = {
        "target": "example/menu.txt",
        "mode": "insert_before",
        "anchors": ["close menu\n", "end menu\n"],
        "content": "item: tutorial\n",
        "skipIfPresent": "item: tutorial\n",
    }

    def apply(text):
        return _apply_text_patch(text, patch, "tutorial", return_info=True)

    result, info = apply(original)
    expected = "title: workshop\r\nitem: tutorial\r\nend menu\r\n"
    if result != expected or info != {"status": "applied", "matchedAnchorIndex": 1}:
        raise RuntimeError(f"Unexpected result: {result!r}, {info}")
    print("1.", info["status"], "anchor index =", info["matchedAnchorIndex"])
    print(result, end="")

    again, info = apply(result)
    if again != result or info["status"] != "skipped_if_present":
        raise RuntimeError("The second pass should leave the menu untouched")
    print("2.", info["status"])

    for number, menu, count in [(3, "title: workshop\n", 0), (4, original * 2, 2)]:
        try:
            apply(menu)
        except ScriptModError as error:
            if f"[0, {count}]" not in str(error):
                raise
            print(f"{number}. expected rejection:", error)
        else:
            raise RuntimeError(f"Accepted an anchor with {count} matches")


if __name__ == "__main__":
    main()
