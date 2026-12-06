"""Step 2 — multimodal analysis: describe one keyframe or source image (#675).

Input: the preprocess output. Output: a description of what is visible.

The step skips itself when there is no image to look at. That is a result, not an error: a text-only post
is the normal case for AI26, and the record says `skipped / no_image` so nobody can later mistake "nothing
to see" for "the description was dropped".

The model call is injected (`analyze(prompt, image_path) -> str`), which keeps this module free of any
provider, endpoint or credential — the same function is called with a fake in the tests and with a real
model on Roihu or Laskin.

Approved methodological basis: Kress (2010), chapters 4–5 and 7–8; van Leeuwen (2005), chapters 1, 4–5, 7–8, 10–11;
Moreno Barreneche (2023), chapters 4–6.
See METHODOLOGY.md for full citations and proposed prompt revisions (not active yet).
"""

if __name__ == "__main__":
    # We probably want to keep this step quite descriptive? Maybe leave detailed visual to frame step and speech to transcript?
    import os
    import base64
    from pathlib import Path
    from openai import OpenAI

    client = OpenAI(
        api_key=os.environ["DASHSCOPE_API_KEY"],
        base_url=os.environ["DASHSCOPE_BASE_URL"],
    )

    video = base64.b64encode(
        Path("test.mp4").read_bytes()
    ).decode("ascii")

    system_prompt = {
        "role": "system",
        "content": f'''
### System Prompt
You are a political scientist analyzing political social media videos.
Describe the video chronologically. Present timestamps for each significant event.
Transcribe the spoken content accurately. Include any relevant non-verbal cues. Note presence of significant visual elements, text and symbols.
Describe the actions, interactions, and behaviors of the subjects in the video. Describe the persons in detail, including their appearance, expressions, and any notable characteristics.
Pay special attention to political or ideological symbols, messages, and cues present in the video.
'''
    }

    response = client.chat.completions.create(
        model="qwen3.8-flash",
        messages=[
            system_prompt,
            {
                "role": "user",
                "content": [
                    {
                        "type": "video_url",
                        "video_url": {
                            "url": f"data:video/mp4;base64,{video}"
                        },
                    },
                    {
                        "type": "text",
                        "text": "Describe this video chronologically."
                    }
                ],
            }
        ],
        max_tokens=2048,
    )
    result = response.choices[0].message.content
    print(result)
    # Save the result to a file
    with open("result.txt", "w", encoding="utf-8") as f:
        f.write(result)
    print(response.usage)
else:
    from typing import Callable

    from .models import SourceItem, StepResult, StepStatus

    #: `analyze(prompt, image_path)` returns the model's text. Injected, never imported.
    Analyze = Callable[[str, str], str]

    PROMPT = """Describe this image for a social-semiotic analysis.

Say what it represents: the people or groups visible and how they are shown, the setting, any text in the
image, and the actions or events depicted. Describe only what is visible. Do not infer political positions,
ideologies or the intentions of anyone shown."""


    def run(item: SourceItem, previous: dict, *, analyze: Analyze) -> StepResult:
        """Describe the image or keyframe, if the source has one."""
        image_path = str(previous.get("keyframe_path") or "")
        if not image_path:
            return StepResult(step="multimodal_analysis", status=StepStatus.SKIPPED, reason="no_image")

        description = analyze(PROMPT, image_path).strip()
        if not description:
            return StepResult(
                step="multimodal_analysis",
                status=StepStatus.FAILED,
                error="the model returned no description for an image that exists",
            )
        return StepResult(
            step="multimodal_analysis",
            status=StepStatus.DONE,
            output={"description": description, "image_path": image_path},
        )
