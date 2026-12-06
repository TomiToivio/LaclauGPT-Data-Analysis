"""Step 3 — video analysis: describe the clip when the source has one (#675).

Input: the source item and the preprocess output. Output: a description of what the video shows.

This step skips itself for every source without a video file, which is most of AI26. It is separate from
step 2 because the two have different costs and different hardware: an image can be described anywhere, a
video model needs Roihu. Keeping them apart is what lets phase 1 run on Laskin without GPU dependencies
while the same package runs the video step on the cluster.

Approved methodological basis: Kress (2010), chapters 5–8; van Leeuwen (2005), chapters 5–12;
Moreno Barreneche (2023), chapters 3–6.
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

    Analyze = Callable[[str, str], str]

    PROMPT = """Describe this video for a social-semiotic analysis.

Say what happens: who appears and how they are shown, the setting, any spoken or written words you can
identify, and the sequence of events. Describe only what is observable. Do not infer political positions,
ideologies or intentions."""


    def run(item: SourceItem, previous: dict, *, analyze: Analyze) -> StepResult:
        """Describe the video, or record why it was skipped."""
        if not item.has_video:
            return StepResult(step="video_analysis", status=StepStatus.SKIPPED, reason="no_video")

        description = analyze(PROMPT, item.video_path).strip()
        if not description:
            return StepResult(
                step="video_analysis",
                status=StepStatus.FAILED,
                error="the model returned no description for a video that exists",
            )
        return StepResult(
            step="video_analysis",
            status=StepStatus.DONE,
            output={"description": description, "video_path": item.video_path},
        )
