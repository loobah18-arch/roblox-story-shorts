---
description: Generate a 3D Roblox story short via GitHub Actions
---

Load the `roblox-story` skill and follow it exactly.

Argument: $ARGUMENTS

If the argument is empty, use topic `random`, mode `preview`, duration `30`. If it is `random`, use topic `random`. Otherwise treat the whole argument as the story topic. When the user asks for a final/full video, use mode `final` and duration `50` or `60`. Never claim success without verifying the GitHub Actions run and the downloaded artifact.
